"""Модуль для работы с матрицей Эйзенхауэра."""
from datetime import datetime, timedelta, timezone
from typing import List, Dict, Optional
from sqlalchemy.orm import Session
from sqlalchemy import and_
import pytz

from .models import User, Event
from .config import settings


def get_user_timezone(user: User) -> pytz.timezone:
    """Получить часовой пояс пользователя."""
    tz_str = user.timezone or settings.default_timezone
    return pytz.timezone(tz_str)


def get_events_by_quadrant(
    db: Session,
    user: User,
    days_ahead: int = 3
) -> Dict[int, List[Event]]:
    """
    Получает события пользователя, сгруппированные по квадрантам.
    
    Returns:
        Словарь {1: [events], 2: [events], 3: [events], 4: [events]}
    """
    user_tz = get_user_timezone(user)
    now_utc = datetime.now(timezone.utc)
    end_date = now_utc + timedelta(days=days_ahead)
    
    # Получаем события на ближайшие дни
    events = db.query(Event).filter(
        and_(
            Event.user_id == user.id,
            Event.start_utc >= now_utc,
            Event.start_utc <= end_date,
            Event.cancelled == False
        )
    ).order_by(Event.start_utc).all()
    
    print(f"[MATRIX] Пользователь user_id={user.id}, telegram_id={user.telegram_id}, найдено событий: {len(events)}")
    
    # Группируем по квадрантам
    quadrants = {1: [], 2: [], 3: [], 4: []}
    
    for event in events:
        quadrant = event.eisenhower_quadrant
        if quadrant and quadrant in [1, 2, 3, 4]:
            quadrants[quadrant].append(event)
        else:
            # Если квадрант не определён, определяем по флагам
            if event.is_important and event.is_urgent:
                quadrants[1].append(event)
            elif event.is_important and not event.is_urgent:
                quadrants[2].append(event)
            elif not event.is_important and event.is_urgent:
                quadrants[3].append(event)
            else:
                quadrants[4].append(event)
    
    return quadrants


def format_matrix_report(
    quadrants: Dict[int, List[Event]],
    user_tz: pytz.timezone,
    days_ahead: int = 3
) -> str:
    """Форматирует отчёт по матрице Эйзенхауэра."""
    quadrant_names = {
        1: "Q1 (Важно и срочно) — делать сразу",
        2: "Q2 (Важно, но не срочно) — планировать",
        3: "Q3 (Не важно, но срочно) — делегировать",
        4: "Q4 (Не важно и не срочно) — убрать"
    }
    
    quadrant_emojis = {
        1: "🔥",
        2: "📋",
        3: "⚡",
        4: "🗑️"
    }
    
    report = f"📊 *Матрица Эйзенхауэра на ближайшие {days_ahead} дня:*\n\n"
    
    total_events = sum(len(events) for events in quadrants.values())
    if total_events == 0:
        return report + "Нет событий на ближайшие дни."
    
    for quadrant in [1, 2, 3, 4]:
        events = quadrants[quadrant]
        if not events:
            continue
        
        emoji = quadrant_emojis[quadrant]
        report += f"{emoji} *{quadrant_names[quadrant]}*\n"
        
        for event in events:
            start_local = event.start_utc.replace(tzinfo=timezone.utc).astimezone(user_tz)
            end_local = event.end_utc.replace(tzinfo=timezone.utc).astimezone(user_tz)
            
            # Определяем, сегодня или завтра
            now_local = datetime.now(user_tz)
            event_date = start_local.date()
            today = now_local.date()
            
            if event_date == today:
                date_str = "Сегодня"
            elif event_date == today + timedelta(days=1):
                date_str = "Завтра"
            else:
                date_str = start_local.strftime('%d.%m')
            
            time_str = start_local.strftime('%H:%M')
            report += f"   {date_str} {time_str} — {event.title}\n"
        
        report += "\n"
    
    # Статистика
    q1_count = len(quadrants[1])
    q2_count = len(quadrants[2])
    q3_count = len(quadrants[3])
    q4_count = len(quadrants[4])
    
    report += f"📈 *Статистика:*\n"
    report += f"   Q1: {q1_count}, Q2: {q2_count}, Q3: {q3_count}, Q4: {q4_count}\n\n"
    
    # Рекомендации
    if q4_count > q1_count + q2_count:
        report += "💡 *Совет:* У тебя много задач Q4. Хочешь, я предложу, какие из них стоит удалить или объединить?\n"
    elif q3_count > q2_count:
        report += "💡 *Совет:* Много срочных, но неважных задач (Q3). Попробуй делегировать или минимизировать их.\n"
    elif q1_count > 5:
        report += "💡 *Совет:* Слишком много задач Q1. Возможно, стоит пересмотреть приоритеты и часть задач перенести в Q2.\n"
    elif q2_count == 0:
        report += "💡 *Совет:* Нет задач Q2 (важно, но не срочно). Попробуй добавить долгосрочные важные задачи.\n"
    
    return report


def get_quadrant_statistics(
    events: List[Event]
) -> Dict[int, int]:
    """Вычисляет статистику по квадрантам для списка событий."""
    stats = {1: 0, 2: 0, 3: 0, 4: 0}
    
    for event in events:
        quadrant = event.eisenhower_quadrant
        if quadrant and quadrant in [1, 2, 3, 4]:
            stats[quadrant] += 1
        else:
            # Определяем по флагам
            if event.is_important and event.is_urgent:
                stats[1] += 1
            elif event.is_important and not event.is_urgent:
                stats[2] += 1
            elif not event.is_important and event.is_urgent:
                stats[3] += 1
            else:
                stats[4] += 1
    
    return stats

