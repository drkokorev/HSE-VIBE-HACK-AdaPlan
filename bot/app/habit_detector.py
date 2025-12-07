"""Детектор привычек пользователя на основе анализа событий."""
from datetime import datetime, timedelta, timezone, time
from typing import List, Dict, Optional
from sqlalchemy.orm import Session
from sqlalchemy import and_, func
from collections import Counter, defaultdict
import pytz

from .models import User, Event, HabitStats
from .config import settings


def get_user_timezone_internal(user: User) -> pytz.timezone:
    """Получить часовой пояс пользователя."""
    tz_str = user.timezone or settings.default_timezone
    return pytz.timezone(tz_str)


def normalize_title(title: str) -> str:
    """Нормализует название события для сравнения."""
    # Приводим к нижнему регистру и убираем лишние пробелы
    return title.lower().strip()


def detect_habits(db: Session, user: User, days_back: int = 30) -> List[Dict]:
    """
    Анализирует события пользователя и определяет привычки.
    
    Returns:
        Список словарей с информацией о привычках
    """
    user_tz = get_user_timezone_internal(user)
    now_utc = datetime.now(timezone.utc)
    start_date = now_utc - timedelta(days=days_back)
    
    # Получаем все события пользователя за период
    events = db.query(Event).filter(
        and_(
            Event.user_id == user.id,
            Event.start_utc >= start_date,
            Event.cancelled == False
        )
    ).order_by(Event.start_utc).all()
    
    print(f"[HABITS] Пользователь user_id={user.id}, telegram_id={user.telegram_id}, найдено событий: {len(events)}")
    
    if len(events) < 3:
        return []  # Недостаточно данных для анализа
    
    # Группируем события по нормализованному названию
    events_by_title = defaultdict(list)
    for event in events:
        normalized = normalize_title(event.title)
        events_by_title[normalized].append(event)
    
    habits = []
    
    # Анализируем каждую группу событий
    for normalized_title, event_list in events_by_title.items():
        if len(event_list) < 3:  # Минимум 3 события для привычки
            continue
        
        # Определяем частоту
        frequency = _detect_frequency(event_list, days_back)
        
        # Анализируем дни недели
        days_of_week = [e.start_utc.replace(tzinfo=timezone.utc).astimezone(user_tz).weekday() 
                       for e in event_list]
        typical_days = _get_typical_days(days_of_week)
        
        # Среднее время начала
        start_times = [e.start_utc.replace(tzinfo=timezone.utc).astimezone(user_tz).time() 
                      for e in event_list]
        avg_start_time = _average_time(start_times)
        
        # Средняя длительность
        durations = [(e.end_utc - e.start_utc).total_seconds() / 60 for e in event_list]
        avg_duration = sum(durations) / len(durations) if durations else None
        
        # Уверенность в привычке (на основе частоты и регулярности)
        confidence = _calculate_confidence(len(event_list), days_back, typical_days, frequency)
        
        if confidence >= 30:  # Минимальный порог уверенности
            habit = {
                'normalized_title': normalized_title,
                'title': event_list[0].title,  # Оригинальное название
                'frequency': frequency,
                'typical_days': typical_days,
                'average_start_time': avg_start_time.strftime('%H:%M') if avg_start_time else None,
                'average_duration_minutes': int(avg_duration) if avg_duration else None,
                'count_occurrences': len(event_list),
                'last_occurrence_at': max(e.start_utc for e in event_list),
                'confidence_score': confidence
            }
            habits.append(habit)
    
    return habits


def _detect_frequency(event_list: List[Event], days_back: int) -> str:
    """Определяет частоту повторения событий."""
    if len(event_list) < 2:
        return "custom"
    
    # Сортируем по дате
    sorted_events = sorted(event_list, key=lambda e: e.start_utc)
    
    # Вычисляем средний интервал между событиями
    intervals = []
    for i in range(1, len(sorted_events)):
        interval = (sorted_events[i].start_utc - sorted_events[i-1].start_utc).days
        if interval > 0:
            intervals.append(interval)
    
    if not intervals:
        return "custom"
    
    avg_interval = sum(intervals) / len(intervals)
    total_events = len(event_list)
    events_per_week = (total_events / days_back) * 7
    
    if avg_interval <= 1.5 and events_per_week >= 5:
        return "daily"
    elif avg_interval <= 3.5 and events_per_week >= 2:
        return "weekly"
    else:
        return "custom"


def _get_typical_days(days_of_week: List[int]) -> Optional[str]:
    """Определяет типичные дни недели (0=понедельник, 6=воскресенье)."""
    if not days_of_week:
        return None
    
    day_counts = Counter(days_of_week)
    # Берем дни, которые встречаются минимум в 30% случаев
    threshold = len(days_of_week) * 0.3
    typical = [day for day, count in day_counts.items() if count >= threshold]
    
    if not typical:
        return None
    
    day_names = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']
    typical_names = [day_names[d] for d in sorted(typical)]
    return ','.join(typical_names)


def _average_time(times: List[time]) -> Optional[time]:
    """Вычисляет среднее время из списка."""
    if not times:
        return None
    
    # Конвертируем время в секунды с начала дня
    seconds = [t.hour * 3600 + t.minute * 60 + t.second for t in times]
    avg_seconds = sum(seconds) / len(seconds)
    
    hours = int(avg_seconds // 3600)
    minutes = int((avg_seconds % 3600) // 60)
    
    return time(hours, minutes)


def _calculate_confidence(count: int, days_back: int, typical_days: Optional[str], frequency: str) -> int:
    """Вычисляет уверенность в привычке (0-100)."""
    confidence = 0
    
    # Бонус за количество событий
    if count >= 10:
        confidence += 30
    elif count >= 5:
        confidence += 20
    elif count >= 3:
        confidence += 10
    
    # Бонус за регулярность дней
    if typical_days:
        confidence += 25
    
    # Бонус за частоту
    if frequency == "daily":
        confidence += 20
    elif frequency == "weekly":
        confidence += 15
    
    # Бонус за недавность (если события были недавно)
    confidence += 10
    
    return min(confidence, 100)


def save_habits_to_db(db: Session, user: User, habits: List[Dict]):
    """Сохраняет или обновляет привычки в базе данных."""
    for habit in habits:
        # Ищем существующую запись
        existing = db.query(HabitStats).filter(
            and_(
                HabitStats.user_id == user.id,
                HabitStats.habit_name == habit['normalized_title']
            )
        ).first()
        
        if existing:
            # Обновляем существующую запись
            existing.habit_title = habit['title']
            existing.frequency = habit['frequency']
            existing.average_start_time = habit['average_start_time']
            existing.average_duration_minutes = habit['average_duration_minutes']
            existing.count_occurrences = habit['count_occurrences']
            existing.last_occurrence_at = habit['last_occurrence_at']
            existing.typical_days = habit['typical_days']
            existing.confidence_score = habit['confidence_score']
            existing.updated_at = datetime.now(timezone.utc)
        else:
            # Создаём новую запись
            new_habit = HabitStats(
                user_id=user.id,
                habit_name=habit['normalized_title'],
                habit_title=habit['title'],
                frequency=habit['frequency'],
                average_start_time=habit['average_start_time'],
                average_duration_minutes=habit['average_duration_minutes'],
                count_occurrences=habit['count_occurrences'],
                last_occurrence_at=habit['last_occurrence_at'],
                typical_days=habit['typical_days'],
                confidence_score=habit['confidence_score']
            )
            db.add(new_habit)
    
    db.commit()


def analyze_user_habits(db: Session, user: User) -> List[Dict]:
    """
    Основная функция анализа привычек пользователя.
    Вызывается из планировщика или по команде /habits.
    """
    habits = detect_habits(db, user)
    if habits:
        save_habits_to_db(db, user, habits)
    return habits


def format_habits_report(habits: List[Dict], user_tz: pytz.timezone) -> str:
    """Форматирует отчёт о привычках для пользователя."""
    if not habits:
        return "📊 Пока недостаточно данных для анализа привычек. Создайте больше событий!"
    
    report = "📊 *Твои привычки:*\n\n"
    
    for i, habit in enumerate(habits, 1):
        report += f"*{i}. {habit['title']}*\n"
        
        if habit['frequency'] == "daily":
            freq_text = "каждый день"
        elif habit['frequency'] == "weekly":
            if habit['typical_days']:
                days_ru = {
                    'monday': 'понедельник',
                    'tuesday': 'вторник',
                    'wednesday': 'среда',
                    'thursday': 'четверг',
                    'friday': 'пятница',
                    'saturday': 'суббота',
                    'sunday': 'воскресенье'
                }
                day_list = [days_ru.get(d, d) for d in habit['typical_days'].split(',')]
                freq_text = f"по {' и '.join(day_list)}"
            else:
                freq_text = "раз в неделю"
        else:
            freq_text = f"{habit['count_occurrences']} раз за период"
        
        report += f"   🔄 {freq_text}\n"
        
        if habit['average_start_time']:
            report += f"   🕐 обычно в {habit['average_start_time']}\n"
        
        if habit['average_duration_minutes']:
            hours = habit['average_duration_minutes'] // 60
            minutes = habit['average_duration_minutes'] % 60
            if hours > 0:
                duration_text = f"{hours} ч. {minutes} мин."
            else:
                duration_text = f"{minutes} мин."
            report += f"   ⏱ длительность: {duration_text}\n"
        
        report += f"   📈 уверенность: {habit['confidence_score']}%\n\n"
    
    return report

