"""Агент для обработки запросов пользователя через LLM и работы с БД."""
from datetime import datetime, timedelta, date, time, timezone
from typing import Optional, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_
import pytz

from .models import User, Event
from .schemas import (
    CalendarIntent,
    CreateEventIntent,
    UpdateEventIntent,
    MoveEventIntent,
    DeleteEventIntent,
    ListEventsIntent,
    HelpIntent
)
from .llm_client import call_intent_llm
from .config import settings


def get_or_create_user(db: Session, telegram_id: int) -> User:
    """Получить или создать пользователя."""
    user = db.query(User).filter(User.telegram_id == telegram_id).first()
    if not user:
        user = User(telegram_id=telegram_id, timezone=settings.default_timezone)
        db.add(user)
        db.commit()
        db.refresh(user)
        print(f"[USER] Создан новый пользователь: telegram_id={telegram_id}, user_id={user.id}")
    else:
        print(f"[USER] Найден пользователь: telegram_id={telegram_id}, user_id={user.id}")
    return user


def get_user_timezone(user: User) -> pytz.timezone:
    """Получить часовой пояс пользователя."""
    tz_str = user.timezone or settings.default_timezone
    return pytz.timezone(tz_str)


async def handle_user_query(
    db: Session,
    user: User,
    text: str,
    now_utc: datetime,
    return_suggestion: bool = False
) -> tuple[str, Optional[str]]:
    """
    Обрабатывает запрос пользователя и возвращает текстовый ответ и опциональный совет.
    
    Returns:
        (основной_ответ, умный_совет)
    """
    try:
        # Определяем локальное время пользователя
        user_tz = get_user_timezone(user)
        now_local = now_utc.astimezone(user_tz)
        
        # Вызываем LLM для разбора запроса
        intent_data = await call_intent_llm(text, now_local, str(user_tz))
        
        # Определяем тип интента
        intent_type = intent_data.get("intent", "help")
        
        # Обрабатываем в зависимости от интента
        response = ""
        if intent_type == "create_event":
            response = await handle_create_event(db, user, intent_data, user_tz, now_utc)
        elif intent_type == "list_events":
            response = await handle_list_events(db, user, intent_data, user_tz, now_utc)
        elif intent_type == "delete_event":
            response = await handle_delete_event(db, user, intent_data, user_tz)
        elif intent_type == "update_event":
            response = await handle_update_event(db, user, intent_data, user_tz, now_utc)
        elif intent_type == "move_event":
            response = await handle_move_event(db, user, intent_data, user_tz, now_utc)
        elif intent_type == "advice":
            response = await handle_advice_request(db, user, intent_data, user_tz, now_utc, text)
        elif intent_type == "help":
            response = get_help_message()
        else:
            response = "Не понял ваш запрос. Попробуйте переформулировать или напишите /help"
        
        # Генерируем умные советы, если нужно
        suggestion = None
        if return_suggestion:
            try:
                from .smart_tips import generate_smart_suggestions
                suggestion = await generate_smart_suggestions(db, user)
            except Exception as e:
                print(f"Ошибка генерации совета: {e}")
        
        return response, suggestion
            
    except Exception as e:
        error_msg = f"Произошла ошибка: {str(e)}. Попробуйте переформулировать запрос."
        return error_msg, None


async def handle_create_event(
    db: Session,
    user: User,
    intent_data: dict,
    user_tz: pytz.timezone,
    now_utc: datetime
) -> str:
    """Обрабатывает создание события (включая повторяющиеся)."""
    try:
        title = intent_data.get("title", "Событие")
        start_time_str = intent_data["start_time"]
        start_time = datetime.strptime(start_time_str, "%H:%M").time()
        
        # Проверяем, есть ли повторяющиеся дни
        repeat_days = intent_data.get("repeat_days", [])
        repeat_until = None
        if "repeat_until" in intent_data and intent_data["repeat_until"]:
            repeat_until = datetime.strptime(intent_data["repeat_until"], "%Y-%m-%d").date()
        
        if repeat_days:
            # Создаём повторяющиеся события
            return await _create_recurring_events(
                db, user, intent_data, user_tz, now_utc, 
                title, start_time, repeat_days, repeat_until
            )
        else:
            # Создаём одно событие
            return await _create_single_event(
                db, user, intent_data, user_tz, now_utc, title, start_time
            )
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        return f"Ошибка при создании события: {str(e)}"


async def _create_single_event(
    db: Session,
    user: User,
    intent_data: dict,
    user_tz: pytz.timezone,
    now_utc: datetime,
    title: str,
    start_time: time
) -> str:
    """Создаёт одно событие."""
    # Парсим данные из интента
    event_date = datetime.strptime(intent_data["date"], "%Y-%m-%d").date()
    
    # Формируем datetime начала
    start_local = user_tz.localize(datetime.combine(event_date, start_time))
    
    # Определяем время окончания
    if "end_time" in intent_data and intent_data["end_time"]:
        end_time = datetime.strptime(intent_data["end_time"], "%H:%M").time()
        end_local = user_tz.localize(datetime.combine(event_date, end_time))
    elif "duration_minutes" in intent_data and intent_data["duration_minutes"]:
        end_local = start_local + timedelta(minutes=intent_data["duration_minutes"])
    else:
        # По умолчанию 1 час
        end_local = start_local + timedelta(hours=1)
    
    # Конвертируем в UTC для БД
    start_utc = start_local.astimezone(pytz.UTC).replace(tzinfo=None)
    end_utc = end_local.astimezone(pytz.UTC).replace(tzinfo=None)
    
    # Рассчитываем напоминание
    remind_at_utc = None
    if "remind_offset_minutes" in intent_data and intent_data["remind_offset_minutes"]:
        remind_local = start_local - timedelta(minutes=intent_data["remind_offset_minutes"])
        remind_at_utc = remind_local.astimezone(pytz.UTC).replace(tzinfo=None)
    
    # Классифицируем событие по матрице Эйзенхауэра
    from .llm_client import classify_event_priority
    is_important, is_urgent, quadrant = await classify_event_priority(
        title=title,
        description=intent_data.get("description"),
        start_local=start_local,
        end_local=end_local
    )
    
    # Создаём событие
    event = Event(
        user_id=user.id,
        title=title,
        description=intent_data.get("description"),
        start_utc=start_utc,
        end_utc=end_utc,
        remind_at_utc=remind_at_utc,
        reminder_sent=False,
        is_important=is_important,
        is_urgent=is_urgent,
        eisenhower_quadrant=quadrant
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    print(f"[EVENT] Создано событие: id={event.id}, user_id={event.user_id}, telegram_id={user.telegram_id}, title='{event.title}'")
    
    # Формируем ответ
    quadrant_names = {1: "Q1 (важно и срочно)", 2: "Q2 (важно, но не срочно)", 
                     3: "Q3 (не важно, но срочно)", 4: "Q4 (не важно и не срочно)"}
    quadrant_emoji = {1: "🔥", 2: "📋", 3: "⚡", 4: "🗑️"}
    
    response = f"✅ Событие создано:\n"
    response += f"📅 {event.title}\n"
    response += f"🕐 {start_local.strftime('%d.%m.%Y %H:%M')} - {end_local.strftime('%H:%M')}\n"
    if event.description:
        response += f"📝 {event.description}\n"
    if remind_at_utc:
        remind_local = remind_at_utc.replace(tzinfo=pytz.UTC).astimezone(user_tz)
        response += f"🔔 Напоминание: {remind_local.strftime('%d.%m.%Y %H:%M')}\n"
    if event.eisenhower_quadrant:
        q = event.eisenhower_quadrant
        response += f"{quadrant_emoji.get(q, '📊')} {quadrant_names.get(q, f'Q{q}')}\n"
    
    return response


async def _create_recurring_events(
    db: Session,
    user: User,
    intent_data: dict,
    user_tz: pytz.timezone,
    now_utc: datetime,
    title: str,
    start_time: time,
    repeat_days: list,
    repeat_until: Optional[date]
) -> str:
    """Создаёт повторяющиеся события."""
    # Маппинг дней недели
    day_map = {
        "monday": 0,
        "tuesday": 1,
        "wednesday": 2,
        "thursday": 3,
        "friday": 4,
        "saturday": 5,
        "sunday": 6
    }
    
    # Определяем период повторения
    now_local = now_utc.astimezone(user_tz)
    start_date = now_local.date()
    
    if repeat_until:
        end_date = repeat_until
    else:
        # По умолчанию до конца текущего месяца
        if now_local.month == 12:
            end_date = date(now_local.year + 1, 1, 1) - timedelta(days=1)
        else:
            end_date = date(now_local.year, now_local.month + 1, 1) - timedelta(days=1)
    
    # Определяем длительность
    duration_minutes = intent_data.get("duration_minutes", 60)
    if "end_time" in intent_data and intent_data["end_time"]:
        end_time = datetime.strptime(intent_data["end_time"], "%H:%M").time()
        start_dt = datetime.combine(date.today(), start_time)
        end_dt = datetime.combine(date.today(), end_time)
        duration_minutes = int((end_dt - start_dt).total_seconds() / 60)
    
    # Находим все даты для повторения
    target_weekdays = [day_map[day.lower()] for day in repeat_days if day.lower() in day_map]
    if not target_weekdays:
        return "❌ Неверно указаны дни недели для повторения."
    
    created_dates = []
    current_date = start_date
    
    while current_date <= end_date:
        if current_date.weekday() in target_weekdays:
            # Создаём событие на эту дату
            start_local = user_tz.localize(datetime.combine(current_date, start_time))
            end_local = start_local + timedelta(minutes=duration_minutes)
            
            start_utc = start_local.astimezone(pytz.UTC).replace(tzinfo=None)
            end_utc = end_local.astimezone(pytz.UTC).replace(tzinfo=None)
            
            # Рассчитываем напоминание
            remind_at_utc = None
            if "remind_offset_minutes" in intent_data and intent_data["remind_offset_minutes"]:
                remind_local = start_local - timedelta(minutes=intent_data["remind_offset_minutes"])
                remind_at_utc = remind_local.astimezone(pytz.UTC).replace(tzinfo=None)
            
            # Классифицируем событие по матрице Эйзенхауэра
            from .llm_client import classify_event_priority
            is_important, is_urgent, quadrant = await classify_event_priority(
                title=title,
                description=intent_data.get("description"),
                start_local=start_local,
                end_local=end_local
            )
            
            event = Event(
                user_id=user.id,
                title=title,
                description=intent_data.get("description"),
                start_utc=start_utc,
                end_utc=end_utc,
                remind_at_utc=remind_at_utc,
                reminder_sent=False,
                is_important=is_important,
                is_urgent=is_urgent,
                eisenhower_quadrant=quadrant
            )
            db.add(event)
            print(f"[EVENT] Создано повторяющееся событие: user_id={user.id}, telegram_id={user.telegram_id}, title='{title}', date={current_date}")
            created_dates.append(current_date)
        
        current_date += timedelta(days=1)
    
    db.commit()
    
    # Формируем ответ
    days_ru = {
        "monday": "понедельник", "tuesday": "вторник", "wednesday": "среда",
        "thursday": "четверг", "friday": "пятница", "saturday": "суббота", "sunday": "воскресенье"
    }
    days_list = [days_ru.get(day.lower(), day) for day in repeat_days]
    
    response = f"✅ Создано {len(created_dates)} событий:\n"
    response += f"📅 {title}\n"
    response += f"🔄 Повторение: каждую {' и '.join(days_list)}\n"
    response += f"🕐 Время: {start_time.strftime('%H:%M')}\n"
    response += f"📆 Период: {start_date.strftime('%d.%m.%Y')} - {end_date.strftime('%d.%m.%Y')}\n"
    
    if len(created_dates) <= 10:
        response += f"\n📋 Даты:\n"
        for d in created_dates:
            response += f"   • {d.strftime('%d.%m.%Y')}\n"
    
    return response


async def handle_list_events(
    db: Session,
    user: User,
    intent_data: dict,
    user_tz: pytz.timezone,
    now_utc: datetime
) -> str:
    """Обрабатывает запрос списка событий."""
    try:
        period = intent_data.get("period", "day")
        
        # Определяем дату
        if "date" in intent_data and intent_data["date"]:
            target_date = datetime.strptime(intent_data["date"], "%Y-%m-%d").date()
        else:
            # Конвертируем now_utc в timezone-aware, если нужно
            if now_utc.tzinfo is None:
                now_utc = now_utc.replace(tzinfo=timezone.utc)
            target_date = now_utc.astimezone(user_tz).date()
        
        # Вычисляем диапазон в локальном времени
        if period == "day":
            start_local = user_tz.localize(datetime.combine(target_date, time.min))
            end_local = user_tz.localize(datetime.combine(target_date, time.max))
        else:  # week
            start_local = user_tz.localize(datetime.combine(target_date, time.min))
            end_local = start_local + timedelta(days=7)
        
        # Конвертируем в UTC
        start_utc = start_local.astimezone(pytz.UTC).replace(tzinfo=None)
        end_utc = end_local.astimezone(pytz.UTC).replace(tzinfo=None)
        
        # Получаем события
        events = db.query(Event).filter(
            and_(
                Event.user_id == user.id,
                Event.start_utc >= start_utc,
                Event.start_utc <= end_utc
            )
        ).order_by(Event.start_utc).all()
        
        print(f"[LIST_EVENTS] Пользователь user_id={user.id}, telegram_id={user.telegram_id}, найдено событий: {len(events)}")
        
        if not events:
            period_text = "на этот день" if period == "day" else "на эту неделю"
            return f"📅 Событий {period_text} нет."
        
        # Формируем список
        period_text = "на эту неделю" if period == "week" else f"на {target_date.strftime('%d.%m.%Y')}"
        response = f"📅 События {period_text}:\n\n"
        
        # Проверяем, что все события принадлежат правильному пользователю
        for event in events:
            if event.user_id != user.id:
                print(f"[ERROR] Найдено событие с неправильным user_id! event.user_id={event.user_id}, user.id={user.id}")
                continue
            
            start_local = event.start_utc.replace(tzinfo=pytz.UTC).astimezone(user_tz)
            end_local = event.end_utc.replace(tzinfo=pytz.UTC).astimezone(user_tz)
            response += f"🕐 {start_local.strftime('%H:%M')} - {end_local.strftime('%H:%M')}\n"
            response += f"📌 {event.title}\n"
            if event.description:
                response += f"   {event.description}\n"
            response += "\n"
        
        return response
        
    except Exception as e:
        return f"Ошибка при получении событий: {str(e)}"


async def handle_delete_event(
    db: Session,
    user: User,
    intent_data: dict,
    user_tz: pytz.timezone
) -> str:
    """Обрабатывает удаление события."""
    try:
        query = db.query(Event).filter(Event.user_id == user.id)
        
        # Фильтруем по названию
        if "title" in intent_data and intent_data["title"]:
            title_pattern = f"%{intent_data['title']}%"
            query = query.filter(Event.title.ilike(title_pattern))
        
        # Фильтруем по дате
        if "date" in intent_data and intent_data["date"]:
            target_date = datetime.strptime(intent_data["date"], "%Y-%m-%d").date()
            start_local = user_tz.localize(datetime.combine(target_date, time.min))
            end_local = user_tz.localize(datetime.combine(target_date, time.max))
            start_utc = start_local.astimezone(pytz.UTC).replace(tzinfo=None)
            end_utc = end_local.astimezone(pytz.UTC).replace(tzinfo=None)
            query = query.filter(
                and_(Event.start_utc >= start_utc, Event.start_utc <= end_utc)
            )
        
        events = query.order_by(Event.start_utc).all()
        
        if not events:
            return "❌ Событие не найдено."
        
        # Если несколько, берём ближайшее
        event = events[0]
        title = event.title
        db.delete(event)
        db.commit()
        
        return f"✅ Событие '{title}' удалено."
        
    except Exception as e:
        return f"Ошибка при удалении события: {str(e)}"


async def handle_update_event(
    db: Session,
    user: User,
    intent_data: dict,
    user_tz: pytz.timezone,
    now_utc: datetime
) -> str:
    """Обрабатывает обновление события."""
    try:
        # Находим событие
        query = db.query(Event).filter(Event.user_id == user.id)
        
        if "title" in intent_data and intent_data["title"]:
            title_pattern = f"%{intent_data['title']}%"
            query = query.filter(Event.title.ilike(title_pattern))
        
        if "date" in intent_data and intent_data["date"]:
            target_date = datetime.strptime(intent_data["date"], "%Y-%m-%d").date()
            start_local = user_tz.localize(datetime.combine(target_date, time.min))
            end_local = user_tz.localize(datetime.combine(target_date, time.max))
            start_utc = start_local.astimezone(pytz.UTC).replace(tzinfo=None)
            end_utc = end_local.astimezone(pytz.UTC).replace(tzinfo=None)
            query = query.filter(
                and_(Event.start_utc >= start_utc, Event.start_utc <= end_utc)
            )
        
        event = query.first()
        
        if not event:
            return "❌ Событие не найдено."
        
        # Обновляем поля
        if "new_title" in intent_data and intent_data["new_title"]:
            event.title = intent_data["new_title"]
        
        if "new_description" in intent_data:
            event.description = intent_data["new_description"]
        
        # Обновляем дату и время
        if "new_date" in intent_data and intent_data["new_date"]:
            new_date = datetime.strptime(intent_data["new_date"], "%Y-%m-%d").date()
            new_start_time = datetime.strptime(
                intent_data.get("new_start_time", event.start_utc.strftime("%H:%M")),
                "%H:%M"
            ).time()
            
            start_local = user_tz.localize(datetime.combine(new_date, new_start_time))
            
            if "new_end_time" in intent_data and intent_data["new_end_time"]:
                new_end_time = datetime.strptime(intent_data["new_end_time"], "%H:%M").time()
                end_local = user_tz.localize(datetime.combine(new_date, new_end_time))
            elif "new_duration_minutes" in intent_data and intent_data["new_duration_minutes"]:
                end_local = start_local + timedelta(minutes=intent_data["new_duration_minutes"])
            else:
                # Сохраняем длительность
                duration = event.end_utc - event.start_utc
                end_local = start_local + duration
            
            event.start_utc = start_local.astimezone(pytz.UTC).replace(tzinfo=None)
            event.end_utc = end_local.astimezone(pytz.UTC).replace(tzinfo=None)
        
        # Обновляем напоминание
        if "remind_offset_minutes" in intent_data and intent_data["remind_offset_minutes"]:
            start_local = event.start_utc.replace(tzinfo=pytz.UTC).astimezone(user_tz)
            remind_local = start_local - timedelta(minutes=intent_data["remind_offset_minutes"])
            event.remind_at_utc = remind_local.astimezone(pytz.UTC).replace(tzinfo=None)
            event.reminder_sent = False
        
        # Переклассифицируем событие, если изменились название, описание или время
        if ("new_title" in intent_data and intent_data["new_title"]) or \
           ("new_description" in intent_data) or \
           ("new_date" in intent_data and intent_data["new_date"]) or \
           ("new_start_time" in intent_data and intent_data["new_start_time"]):
            from .llm_client import classify_event_priority
            start_local = event.start_utc.replace(tzinfo=pytz.UTC).astimezone(user_tz)
            end_local = event.end_utc.replace(tzinfo=pytz.UTC).astimezone(user_tz)
            is_important, is_urgent, quadrant = await classify_event_priority(
                title=event.title,
                description=event.description,
                start_local=start_local,
                end_local=end_local
            )
            event.is_important = is_important
            event.is_urgent = is_urgent
            event.eisenhower_quadrant = quadrant
        
        db.commit()
        
        return f"✅ Событие '{event.title}' обновлено."
        
    except Exception as e:
        return f"Ошибка при обновлении события: {str(e)}"


async def handle_move_event(
    db: Session,
    user: User,
    intent_data: dict,
    user_tz: pytz.timezone,
    now_utc: datetime
) -> str:
    """Обрабатывает перенос события."""
    try:
        # Находим событие
        query = db.query(Event).filter(Event.user_id == user.id)
        
        if "title" in intent_data and intent_data["title"]:
            title_pattern = f"%{intent_data['title']}%"
            query = query.filter(Event.title.ilike(title_pattern))
        
        if "date" in intent_data and intent_data["date"]:
            target_date = datetime.strptime(intent_data["date"], "%Y-%m-%d").date()
            start_local = user_tz.localize(datetime.combine(target_date, time.min))
            end_local = user_tz.localize(datetime.combine(target_date, time.max))
            start_utc = start_local.astimezone(pytz.UTC).replace(tzinfo=None)
            end_utc = end_local.astimezone(pytz.UTC).replace(tzinfo=None)
            query = query.filter(
                and_(Event.start_utc >= start_utc, Event.start_utc <= end_utc)
            )
        
        event = query.first()
        
        if not event:
            return "❌ Событие не найдено."
        
        # Переносим на новую дату/время
        new_date = datetime.strptime(intent_data["new_date"], "%Y-%m-%d").date()
        new_start_time = datetime.strptime(intent_data["new_start_time"], "%H:%M").time()
        
        start_local = user_tz.localize(datetime.combine(new_date, new_start_time))
        
        if "new_end_time" in intent_data and intent_data["new_end_time"]:
            new_end_time = datetime.strptime(intent_data["new_end_time"], "%H:%M").time()
            end_local = user_tz.localize(datetime.combine(new_date, new_end_time))
        elif "new_duration_minutes" in intent_data and intent_data["new_duration_minutes"]:
            end_local = start_local + timedelta(minutes=intent_data["new_duration_minutes"])
        else:
            # Сохраняем длительность
            duration = event.end_utc - event.start_utc
            end_local = start_local + duration
        
        event.start_utc = start_local.astimezone(pytz.UTC).replace(tzinfo=None)
        event.end_utc = end_local.astimezone(pytz.UTC).replace(tzinfo=None)
        
        # Сбрасываем напоминание, если оно было
        if event.remind_at_utc:
            event.reminder_sent = False
        
        db.commit()
        
        start_local_display = start_local.strftime('%d.%m.%Y %H:%M')
        return f"✅ Событие '{event.title}' перенесено на {start_local_display}."
        
    except Exception as e:
        return f"Ошибка при переносе события: {str(e)}"


async def handle_advice_request(
    db: Session,
    user: User,
    intent_data: dict,
    user_tz: pytz.timezone,
    now_utc: datetime,
    user_query: str
) -> str:
    """Обрабатывает запрос на совет по планированию."""
    try:
        from .advice_agent import collect_schedule_context_for_advice, generate_schedule_advice
        
        scope = intent_data.get("scope", "generic")
        focus_date_str = intent_data.get("focus_date")
        focus_date = None
        
        if focus_date_str:
            try:
                focus_date = datetime.strptime(focus_date_str, "%Y-%m-%d").date()
            except:
                pass
        
        # Собираем контекст
        schedule_context = collect_schedule_context_for_advice(
            db, user, scope, focus_date, user_tz, now_utc
        )
        
        # Генерируем совет
        advice = await generate_schedule_advice(
            user, scope, focus_date, schedule_context, user_query
        )
        
        # Форматируем ответ
        response = "🧠 *Совет по твоему расписанию*\n\n"
        response += advice
        
        return response
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        return f"Ошибка при генерации совета: {str(e)}"


def get_help_message() -> str:
    """Возвращает сообщение со справкой."""
    return """📅 *Календарь-бот*

Я понимаю текстовые и голосовые сообщения на русском языке.

*Что я умею:*

✅ *Создавать события:*
• "Создай встречу завтра в 15:00"
• "Добавь событие 'Врач' на понедельник в 10:00, напомни за час"
• "Встреча с командой послезавтра в 14:00 на 2 часа"

📋 *Показывать события:*
• "Покажи мои события на завтра"
• "Что у меня сегодня?"
• "События на эту неделю"

✏️ *Редактировать события:*
• "Измени встречу с врачом: новое время 11:00"
• "Обнови описание события 'Встреча'"

🔄 *Переносить события:*
• "Перенеси встречу на вторник в 16:00"
• "Перемести событие 'Врач' на завтра"

❌ *Удалять события:*
• "Удали встречу с врачом"
• "Отмени событие на понедельник"

🔔 *Напоминания:*
• "Напомни за 10 минут до начала"
• "Напомни за час"
• "Напомни за день"

📊 *Новые функции:*
• /habits — анализ твоих привычек
• /weekly — еженедельный отчёт
• /matrix — матрица Эйзенхауэра (приоритеты задач)
• /advice — персональный совет по планированию

💡 Я также даю умные советы на основе твоего календаря и автоматически классифицирую события по матрице Эйзенхауэра!

💬 Просто напиши "помоги", "дай совет", "я ничего не успеваю" или "как спланировать день" — и я дам персональные рекомендации!

Можете писать текстом или отправлять голосовые сообщения! 🎤
"""

