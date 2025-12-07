"""Генерация еженедельных отчётов для пользователей."""
from datetime import datetime, timedelta, timezone
from typing import Dict, List
from sqlalchemy.orm import Session
from sqlalchemy import and_, func
import pytz

from .models import User, Event, HabitStats
from .config import settings
from .llm_client import call_intent_llm


def get_user_timezone(user: User) -> pytz.timezone:
    """Получить часовой пояс пользователя."""
    tz_str = user.timezone or settings.default_timezone
    return pytz.timezone(tz_str)


def generate_weekly_report(db: Session, user: User) -> str:
    """
    Генерирует еженедельный отчёт для пользователя.
    
    Returns:
        Текст отчёта
    """
    user_tz = get_user_timezone(user)
    now_utc = datetime.now(timezone.utc)
    
    # Период: последние 7 дней
    week_start = now_utc - timedelta(days=7)
    
    # Получаем события за неделю
    events = db.query(Event).filter(
        and_(
            Event.user_id == user.id,
            Event.start_utc >= week_start,
            Event.start_utc <= now_utc
        )
    ).order_by(Event.start_utc).all()
    
    print(f"[WEEKLY] Пользователь user_id={user.id}, telegram_id={user.telegram_id}, найдено событий: {len(events)}")
    
    # Статистика
    stats = _calculate_statistics(events, user_tz)
    
    # Получаем привычки
    habits = db.query(HabitStats).filter(
        HabitStats.user_id == user.id
    ).order_by(HabitStats.confidence_score.desc()).limit(5).all()
    
    # Форматируем отчёт
    report = _format_report(stats, habits, user_tz)
    
    return report


def _calculate_statistics(events: List[Event], user_tz: pytz.timezone) -> Dict:
    """Вычисляет статистику по событиям."""
    total_events = len(events)
    
    # Категории (простая эвристика по ключевым словам)
    work_keywords = ['работа', 'встреча', 'звонок', 'совещание', 'дедлайн', 'проект', 'задача', 'клиент']
    personal_keywords = ['отдых', 'друзья', 'семья', 'кино', 'прогулка', 'развлечение']
    sport_keywords = ['тренировка', 'спорт', 'фитнес', 'бег', 'йога', 'зал']
    
    work_count = 0
    personal_count = 0
    sport_count = 0
    other_count = 0
    
    completed_count = 0
    cancelled_count = 0
    moved_count = 0
    total_duration_hours = 0
    
    # Статистика по квадрантам
    from .eisenhower_matrix import get_quadrant_statistics
    quadrant_stats = get_quadrant_statistics(events)
    
    for event in events:
        title_lower = event.title.lower()
        
        if any(kw in title_lower for kw in work_keywords):
            work_count += 1
        elif any(kw in title_lower for kw in personal_keywords):
            personal_count += 1
        elif any(kw in title_lower for kw in sport_keywords):
            sport_count += 1
        else:
            other_count += 1
        
        if event.cancelled:
            cancelled_count += 1
        else:
            completed_count += 1
        
        if event.moved_count > 0:
            moved_count += 1
        
        # Длительность в часах
        duration = (event.end_utc - event.start_utc).total_seconds() / 3600
        total_duration_hours += duration
    
    return {
        'total_events': total_events,
        'work_count': work_count,
        'personal_count': personal_count,
        'sport_count': sport_count,
        'other_count': other_count,
        'completed_count': completed_count,
        'cancelled_count': cancelled_count,
        'moved_count': moved_count,
        'total_duration_hours': round(total_duration_hours, 1),
        'quadrant_stats': quadrant_stats
    }


def _format_report(stats: Dict, habits: List[HabitStats], user_tz: pytz.timezone) -> str:
    """Форматирует отчёт в читаемый текст."""
    report = "📊 *Твой недельный отчёт*\n\n"
    
    # Общая статистика
    report += f"📅 *События:*\n"
    report += f"   Всего: {stats['total_events']}\n"
    
    categories = []
    if stats['work_count'] > 0:
        categories.append(f"{stats['work_count']} рабочих")
    if stats['personal_count'] > 0:
        categories.append(f"{stats['personal_count']} личных")
    if stats['sport_count'] > 0:
        categories.append(f"{stats['sport_count']} тренировок")
    if stats['other_count'] > 0:
        categories.append(f"{stats['other_count']} прочих")
    
    if categories:
        report += f"   Из них: {', '.join(categories)}\n"
    
    report += "\n"
    
    # Статусы событий
    if stats['moved_count'] > 0:
        report += f"🔄 Перенесено: {stats['moved_count']} событий\n"
    if stats['cancelled_count'] > 0:
        report += f"❌ Отменено: {stats['cancelled_count']} событий\n"
    
    report += "\n"
    
    # Время
    report += f"⏱ *Время:*\n"
    report += f"   Общее время занятости: {stats['total_duration_hours']} ч.\n"
    report += "\n"
    
    # Статистика по квадрантам
    if 'quadrant_stats' in stats:
        q_stats = stats['quadrant_stats']
        if sum(q_stats.values()) > 0:
            report += f"📊 *Матрица Эйзенхауэра:*\n"
            report += f"   Q1 (важно и срочно): {q_stats[1]}\n"
            report += f"   Q2 (важно, но не срочно): {q_stats[2]}\n"
            report += f"   Q3 (не важно, но срочно): {q_stats[3]}\n"
            report += f"   Q4 (не важно и не срочно): {q_stats[4]}\n"
            report += "\n"
    
    # Привычки
    if habits:
        report += f"✨ *Привычки за неделю:*\n"
        for habit in habits[:3]:  # Показываем топ-3
            if habit.frequency == "weekly" and habit.typical_days:
                days_ru = {
                    'monday': 'пн', 'tuesday': 'вт', 'wednesday': 'ср',
                    'thursday': 'чт', 'friday': 'пт', 'saturday': 'сб', 'sunday': 'вс'
                }
                day_list = [days_ru.get(d, d) for d in habit.typical_days.split(',')]
                report += f"   • {habit.habit_title}: по {', '.join(day_list)}\n"
            else:
                report += f"   • {habit.habit_title}: {habit.count_occurrences} раз\n"
        report += "\n"
    
    # Рекомендация
    recommendation = _generate_recommendation(stats, habits)
    if recommendation:
        report += f"💡 *Совет:*\n{recommendation}\n"
    
    return report


def _generate_recommendation(stats: Dict, habits: List[HabitStats]) -> str:
    """Генерирует рекомендацию на основе статистики."""
    recommendations = []
    
    # Проверка баланса
    if stats['work_count'] > 0 and stats['personal_count'] == 0 and stats['sport_count'] == 0:
        recommendations.append("Попробуй добавить один день без рабочих встреч — например, среду.")
    
    # Проверка перегрузки
    if stats['total_events'] > 20:
        recommendations.append("У тебя было много событий на этой неделе. На следующей неделе можно запланировать больше времени на отдых.")
    
    # Проверка переносов
    if stats['moved_count'] > stats['total_events'] * 0.3:
        recommendations.append("Много событий было перенесено. Попробуй планировать более реалистично.")
    
    # Проверка привычек
    if not habits:
        recommendations.append("Создавай больше регулярных событий — это поможет сформировать полезные привычки!")
    
    if recommendations:
        return recommendations[0]  # Возвращаем первую рекомендацию
    
    return "Отличная неделя! Продолжай в том же духе! 🎉"


async def generate_llm_weekly_report(stats: Dict, habits: List[HabitStats]) -> str:
    """
    Генерирует отчёт через LLM (опционально, для более красивых формулировок).
    Пока используем локальную генерацию.
    """
    # Можно улучшить, вызвав LLM для генерации более красивого текста
    # Но для простоты используем локальную генерацию
    return _format_report(stats, habits, pytz.timezone(settings.default_timezone))

