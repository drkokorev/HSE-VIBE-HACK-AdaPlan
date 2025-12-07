"""Модуль для генерации советов по планированию времени."""
from datetime import datetime, timedelta, date, time, timezone
from typing import Dict, Optional, List
from sqlalchemy.orm import Session
from sqlalchemy import and_
import pytz

from .models import User, Event
from .config import settings
from .llm_client import call_llm_for_advice
from .eisenhower_matrix import get_quadrant_statistics


def get_user_timezone(user: User) -> pytz.timezone:
    """Получить часовой пояс пользователя."""
    tz_str = user.timezone or settings.default_timezone
    return pytz.timezone(tz_str)


def collect_schedule_context_for_advice(
    db: Session,
    user: User,
    scope: str,
    focus_date: Optional[date],
    user_tz: pytz.timezone,
    now_utc: datetime
) -> Dict:
    """
    Собирает контекст по событиям пользователя для генерации советов.
    
    Args:
        db: Сессия БД
        user: Пользователь
        scope: "day", "week", "generic", "overload"
        focus_date: Конкретная дата (если указана)
        user_tz: Часовой пояс пользователя
        now_utc: Текущее время в UTC
        
    Returns:
        Словарь с контекстом расписания
    """
    now_local = now_utc.astimezone(user_tz)
    
    # Определяем временной диапазон
    if scope == "day":
        if focus_date:
            target_date = focus_date
        else:
            target_date = now_local.date()
        
        start_local = user_tz.localize(datetime.combine(target_date, time.min))
        end_local = user_tz.localize(datetime.combine(target_date, time.max))
        
    elif scope == "week":
        if focus_date:
            # Находим понедельник недели, в которую попадает focus_date
            days_since_monday = focus_date.weekday()
            monday = focus_date - timedelta(days=days_since_monday)
        else:
            # Неделя, в которую попадает сегодня
            days_since_monday = now_local.weekday()
            monday = now_local.date() - timedelta(days=days_since_monday)
        
        start_local = user_tz.localize(datetime.combine(monday, time.min))
        end_local = start_local + timedelta(days=7)
        
    else:  # generic или overload - берём ближайшие 7 дней
        start_local = now_local
        end_local = start_local + timedelta(days=7)
    
    # Конвертируем в UTC
    start_utc = start_local.astimezone(pytz.UTC).replace(tzinfo=None)
    end_utc = end_local.astimezone(pytz.UTC).replace(tzinfo=None)
    
    # Получаем события
    events = db.query(Event).filter(
        and_(
            Event.user_id == user.id,
            Event.start_utc >= start_utc,
            Event.start_utc <= end_utc,
            Event.cancelled == False
        )
    ).order_by(Event.start_utc).all()
    
    # Собираем статистику
    total_events = len(events)
    total_duration_hours = 0
    events_by_day = {}
    quadrant_stats = get_quadrant_statistics(events)
    moved_count = sum(1 for e in events if e.moved_count > 0)
    
    for event in events:
        # Длительность
        duration = (event.end_utc - event.start_utc).total_seconds() / 3600
        total_duration_hours += duration
        
        # События по дням
        event_date = event.start_utc.replace(tzinfo=timezone.utc).astimezone(user_tz).date()
        if event_date not in events_by_day:
            events_by_day[event_date] = []
        events_by_day[event_date].append(event)
    
    # Среднее количество событий в день
    avg_events_per_day = total_events / max(len(events_by_day), 1) if events_by_day else 0
    
    # Максимальная загрузка дня
    max_events_in_day = max([len(evs) for evs in events_by_day.values()], default=0)
    max_duration_in_day = 0
    for evs in events_by_day.values():
        day_duration = sum((e.end_utc - e.start_utc).total_seconds() / 3600 for e in evs)
        max_duration_in_day = max(max_duration_in_day, day_duration)
    
    context = {
        "total_events": total_events,
        "total_duration_hours": round(total_duration_hours, 1),
        "avg_events_per_day": round(avg_events_per_day, 1),
        "max_events_in_day": max_events_in_day,
        "max_duration_in_day": round(max_duration_in_day, 1),
        "quadrant_stats": quadrant_stats,
        "moved_count": moved_count,
        "days_count": len(events_by_day),
        "scope": scope,
        "focus_date": focus_date.isoformat() if focus_date else None
    }
    
    return context


async def generate_schedule_advice(
    user: User,
    scope: str,
    focus_date: Optional[date],
    schedule_context: Dict,
    user_query: str
) -> str:
    """
    Генерирует совет по планированию на основе контекста расписания.
    
    Args:
        user: Пользователь
        scope: "day", "week", "generic", "overload"
        focus_date: Конкретная дата (если указана)
        schedule_context: Контекст расписания из collect_schedule_context_for_advice
        user_query: Оригинальный запрос пользователя
        
    Returns:
        Текст совета
    """
    # Формируем системный промпт
    system_prompt = """Ты — персональный помощник по тайм-менеджменту.
Пользователь пишет по-русски.

У пользователя есть календарь с событиями. Тебе передаётся агрегированная информация о его расписании.

Твоя задача — дать конкретные, практичные советы, без воды.

Используй концепцию приоритетов по матрице Эйзенхауэра:
- Q1 (важно и срочно) — делать сразу
- Q2 (важно, но не срочно) — планировать
- Q3 (не важно, но срочно) — делегировать/минимизировать
- Q4 (не важно и не срочно) — отказываться

Отвечай по-русски, коротко, списком или структурированным текстом.

Оцени нагрузку: слишком ли много задач, есть ли перекос в работе/личном/отдыхе.

Предложи:
- что выкинуть или перенести
- как переразбить день/неделю
- какие 2–3 задачи сделать приоритетом (особенно из Q1 и Q2)
- рекомендации по привычкам (например, "поставить блок глубокого фокуса утром")

Если расписание пустое или почти пустое, предложи запланировать блоки для важных задач и отдыха.

Верни чистый текст совета, без дополнительных JSON-структур, без markdown."""

    # Формируем user content
    q_stats = schedule_context.get("quadrant_stats", {})
    user_content = f"""Запрос пользователя: "{user_query}"

Контекст расписания:
- Область: {scope}
- Фокусная дата: {focus_date.isoformat() if focus_date else "не указана"}
- Всего событий: {schedule_context.get('total_events', 0)}
- Суммарное время занятости: {schedule_context.get('total_duration_hours', 0)} часов
- Среднее событий в день: {schedule_context.get('avg_events_per_day', 0)}
- Максимум событий в день: {schedule_context.get('max_events_in_day', 0)}
- Максимальная загрузка дня: {schedule_context.get('max_duration_in_day', 0)} часов
- Количество дней: {schedule_context.get('days_count', 0)}

Распределение по матрице Эйзенхауэра:
- Q1 (важно и срочно): {q_stats.get(1, 0)}
- Q2 (важно, но не срочно): {q_stats.get(2, 0)}
- Q3 (не важно, но срочно): {q_stats.get(3, 0)}
- Q4 (не важно и не срочно): {q_stats.get(4, 0)}

Задач, которые переносились: {schedule_context.get('moved_count', 0)}

Дай конкретные рекомендации на основе этой информации."""

    # Вызываем LLM
    advice = await call_llm_for_advice(system_prompt, user_content)
    
    return advice

