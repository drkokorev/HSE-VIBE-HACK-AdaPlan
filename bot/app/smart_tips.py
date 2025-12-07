"""Умные советы и подсказки на основе календаря и привычек."""
from datetime import datetime, timedelta, timezone
from typing import List, Optional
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


async def generate_smart_suggestions(
    db: Session,
    user: User,
    recent_events: Optional[List[Event]] = None,
    habits: Optional[List] = None
) -> Optional[str]:
    """
    Генерирует умные советы на основе текущей ситуации пользователя.
    
    Returns:
        Текст совета или None, если советы не нужны
    """
    user_tz = get_user_timezone(user)
    now_utc = datetime.now(timezone.utc)
    
    # Если события не переданы, получаем их из БД
    if recent_events is None:
        recent_events = _get_recent_events(db, user, days=7)
    
    if not recent_events:
        return None
    
    suggestions = []
    
    # 1. Проверка перегрузки дня
    overload_tip = _check_day_overload(db, user, user_tz, now_utc)
    if overload_tip:
        suggestions.append(overload_tip)
    
    # 2. Проверка баланса работы/отдыха
    balance_tip = _check_work_life_balance(db, user, user_tz, now_utc)
    if balance_tip:
        suggestions.append(balance_tip)
    
    # 3. Проверка частых переносов
    postpone_tip = _check_frequent_postpones(db, user)
    if postpone_tip:
        suggestions.append(postpone_tip)
    
    # 4. Подтверждение привычек
    habit_tip = _suggest_habit_confirmation(db, user, habits)
    if habit_tip:
        suggestions.append(habit_tip)
    
    if suggestions:
        # Выбираем самый важный совет (первый)
        return suggestions[0]
    
    return None


def _get_recent_events(db: Session, user: User, days: int = 7) -> List[Event]:
    """Получает недавние события пользователя."""
    start_date = datetime.now(timezone.utc) - timedelta(days=days)
    return db.query(Event).filter(
        and_(
            Event.user_id == user.id,
            Event.start_utc >= start_date,
            Event.cancelled == False
        )
    ).order_by(Event.start_utc).all()


def _check_day_overload(db: Session, user: User, user_tz: pytz.timezone, now_utc: datetime) -> Optional[str]:
    """Проверяет перегрузку дня."""
    # Получаем события на завтра
    tomorrow_local = (now_utc.astimezone(user_tz) + timedelta(days=1)).date()
    tomorrow_start = user_tz.localize(datetime.combine(tomorrow_local, datetime.min.time()))
    tomorrow_end = user_tz.localize(datetime.combine(tomorrow_local, datetime.max.time()))
    
    tomorrow_start_utc = tomorrow_start.astimezone(timezone.utc).replace(tzinfo=None)
    tomorrow_end_utc = tomorrow_end.astimezone(timezone.utc).replace(tzinfo=None)
    
    tomorrow_events = db.query(Event).filter(
        and_(
            Event.user_id == user.id,
            Event.start_utc >= tomorrow_start_utc,
            Event.start_utc <= tomorrow_end_utc,
            Event.cancelled == False
        )
    ).all()
    
    if len(tomorrow_events) < 5:
        return None
    
    # Анализируем квадранты
    from .eisenhower_matrix import get_quadrant_statistics
    stats = get_quadrant_statistics(tomorrow_events)
    q1_count = stats[1]
    q3_count = stats[3]
    q4_count = stats[4]
    
    # Вычисляем среднее количество событий в день за последние 30 дней
    thirty_days_ago = now_utc - timedelta(days=30)
    all_recent = db.query(Event).filter(
        and_(
            Event.user_id == user.id,
            Event.start_utc >= thirty_days_ago,
            Event.cancelled == False
        )
    ).all()
    
    if len(all_recent) < 10:
        return None
    
    # Группируем по дням
    events_by_day = {}
    for event in all_recent:
        day = event.start_utc.replace(tzinfo=timezone.utc).astimezone(user_tz).date()
        events_by_day[day] = events_by_day.get(day, 0) + 1
    
    if not events_by_day:
        return None
    
    avg_per_day = sum(events_by_day.values()) / len(events_by_day)
    
    # Если на завтра больше чем в 1.5 раза среднего
    if len(tomorrow_events) > avg_per_day * 1.5:
        tip = f"⚠️ Ты уже запланировал {len(tomorrow_events)} задач на завтра, обычно у тебя {int(avg_per_day)}."
        
        # Дополнительные советы на основе квадрантов
        if q1_count > 3:
            tip += f" У тебя {q1_count} задач Q1 (важно и срочно) — это много! Возможно, стоит пересмотреть приоритеты."
        elif q3_count + q4_count > len(tomorrow_events) * 0.5:
            tip += f" Много задач Q3/Q4 ({q3_count + q4_count}). Может, часть из них стоит удалить или перенести?"
        
        return tip
    
    # Проверка баланса квадрантов
    if q3_count + q4_count > q1_count + stats[2]:
        return f"💡 На завтра у тебя больше задач Q3/Q4 ({q3_count + q4_count}), чем важных Q1/Q2 ({q1_count + stats[2]}). Попробуй сфокусироваться на важном!"
    elif stats[2] == 0 and q1_count > 0:
        return "💡 Нет задач Q2 (важно, но не срочно). Попробуй добавить долгосрочные важные задачи для баланса."
    
    return None


def _check_work_life_balance(db: Session, user: User, user_tz: pytz.timezone, now_utc: datetime) -> Optional[str]:
    """Проверяет баланс работы и отдыха."""
    # Получаем события на ближайшие 3 дня
    three_days_later = now_utc + timedelta(days=3)
    
    upcoming_events = db.query(Event).filter(
        and_(
            Event.user_id == user.id,
            Event.start_utc >= now_utc,
            Event.start_utc <= three_days_later,
            Event.cancelled == False
        )
    ).all()
    
    if len(upcoming_events) < 5:
        return None
    
    # Простая эвристика: ищем ключевые слова
    work_keywords = ['работа', 'встреча', 'звонок', 'совещание', 'дедлайн', 'проект', 'задача']
    personal_keywords = ['отдых', 'спорт', 'тренировка', 'чтение', 'кино', 'прогулка', 'друзья']
    
    work_count = sum(1 for e in upcoming_events 
                    if any(kw in e.title.lower() for kw in work_keywords))
    personal_count = sum(1 for e in upcoming_events 
                        if any(kw in e.title.lower() for kw in personal_keywords))
    
    # Если рабочих событий больше 70% и личных меньше 20%
    total = len(upcoming_events)
    if total > 0 and work_count / total > 0.7 and personal_count / total < 0.2:
        return "💼 Я заметил, что в ближайшие дни только рабочие события. Хочешь добавить время для отдыха или спорта?"
    
    return None


def _check_frequent_postpones(db: Session, user: User) -> Optional[str]:
    """Проверяет частые переносы событий."""
    # Ищем события, которые переносились 3+ раза
    frequently_moved = db.query(Event).filter(
        and_(
            Event.user_id == user.id,
            Event.moved_count >= 3,
            Event.cancelled == False
        )
    ).order_by(Event.moved_count.desc()).limit(1).first()
    
    if frequently_moved:
        return f"🔄 Ты переносишь '{frequently_moved.title}' уже {frequently_moved.moved_count} раз — может, она не так важна? Хочешь, помогу пересмотреть приоритеты?"
    
    return None


def _suggest_habit_confirmation(db: Session, user: User, habits: Optional[List] = None) -> Optional[str]:
    """Предлагает подтверждение устойчивых привычек."""
    if habits is None:
        # Получаем привычки из БД
        habit_stats = db.query(HabitStats).filter(
            and_(
                HabitStats.user_id == user.id,
                HabitStats.confidence_score >= 60
            )
        ).order_by(HabitStats.confidence_score.desc()).limit(1).first()
        
        if not habit_stats:
            return None
        
        # Проверяем, не предлагали ли уже
        # (здесь можно добавить флаг в БД, но для простоты пропустим)
        
        if habit_stats.frequency == "weekly" and habit_stats.typical_days:
            days_ru = {
                'monday': 'понедельник', 'tuesday': 'вторник', 'wednesday': 'среда',
                'thursday': 'четверг', 'friday': 'пятница', 'saturday': 'суббота', 'sunday': 'воскресенье'
            }
            day_list = [days_ru.get(d, d) for d in habit_stats.typical_days.split(',')]
            time_str = f" в {habit_stats.average_start_time}" if habit_stats.average_start_time else ""
            
            return f"✨ Кажется, тебе удобно {habit_stats.habit_title.lower()} по {' и '.join(day_list)}{time_str}. Хочешь, я буду автоматически резервировать это время?"
    
    return None


async def generate_llm_suggestion(context: str) -> Optional[str]:
    """Генерирует совет через LLM на основе контекста."""
    try:
        prompt = f"""Ты — помощник для управления календарём. На основе следующей ситуации дай краткий дружелюбный совет (1-2 предложения, на русском):

{context}

Верни только совет, без дополнительных объяснений."""
        
        # Используем упрощённый вызов LLM (можно улучшить)
        # Для простоты возвращаем None и используем локальную логику
        return None
    except:
        return None

