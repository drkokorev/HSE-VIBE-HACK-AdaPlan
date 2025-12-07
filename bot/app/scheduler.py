"""Планировщик напоминаний и фоновых задач."""
import asyncio
from datetime import datetime, timezone, time as dt_time
from sqlalchemy.orm import Session
from sqlalchemy import and_
import pytz

from .models import Event, User
from .database import SessionLocal
from .config import settings
from .habit_detector import analyze_user_habits
from .weekly_report import generate_weekly_report


def get_bot_instance():
    """Получить экземпляр бота (избегаем циклического импорта)."""
    from .telegram_bot import bot_instance
    return bot_instance


async def send_reminder(event: Event, bot):
    """Отправляет напоминание пользователю."""
    try:
        user_tz = pytz.timezone(settings.default_timezone)
        if event.user.timezone:
            user_tz = pytz.timezone(event.user.timezone)
        
        start_local = event.start_utc.replace(tzinfo=pytz.UTC).astimezone(user_tz)
        
        message = f"🔔 *Напоминание*\n\n"
        message += f"📅 {event.title}\n"
        message += f"🕐 {start_local.strftime('%d.%m.%Y %H:%M')}\n"
        if event.description:
            message += f"📝 {event.description}\n"
        
        await bot.send_message(
            chat_id=event.user.telegram_id,
            text=message,
            parse_mode="Markdown"
        )
        
    except Exception as e:
        print(f"Ошибка при отправке напоминания: {e}")


async def reminder_worker():
    """Фоновый работник для проверки и отправки напоминаний."""
    # Ждём немного, чтобы бот успел инициализироваться
    await asyncio.sleep(5)
    
    while True:
        try:
            bot = get_bot_instance()
            if not bot:
                await asyncio.sleep(settings.reminder_check_interval_seconds)
                continue
                
            db = SessionLocal()
            try:
                now_utc = datetime.now(timezone.utc)
                
                # Находим события, для которых нужно отправить напоминание
                events = db.query(Event).filter(
                    and_(
                        Event.remind_at_utc.isnot(None),
                        Event.reminder_sent == False,
                        Event.remind_at_utc <= now_utc
                    )
                ).all()
                
                # Отправляем напоминания
                for event in events:
                    await send_reminder(event, bot)
                    event.reminder_sent = True
                    db.commit()
                
            finally:
                db.close()
                
        except Exception as e:
            print(f"Ошибка в планировщике напоминаний: {e}")
        
        # Ждём перед следующей проверкой
        await asyncio.sleep(settings.reminder_check_interval_seconds)


async def analyze_habits_worker():
    """Фоновый работник для анализа привычек (раз в сутки)."""
    # Ждём инициализации
    await asyncio.sleep(30)
    
    last_analysis = {}  # user_id -> timestamp последнего анализа
    
    while True:
        try:
            bot = get_bot_instance()
            if not bot:
                await asyncio.sleep(3600)  # Проверяем раз в час
                continue
            
            db = SessionLocal()
            try:
                now_utc = datetime.now(timezone.utc)
                
                # Получаем всех пользователей
                users = db.query(User).all()
                
                for user in users:
                    # Анализируем привычки раз в сутки
                    user_key = user.id
                    last_time = last_analysis.get(user_key)
                    
                    if last_time is None or (now_utc - last_time).total_seconds() >= 86400:
                        try:
                            habits = analyze_user_habits(db, user)
                            last_analysis[user_key] = now_utc
                            print(f"[HABITS] Проанализированы привычки для пользователя {user.telegram_id}")
                        except Exception as e:
                            print(f"[HABITS] Ошибка анализа привычек для {user.telegram_id}: {e}")
                
            finally:
                db.close()
                
        except Exception as e:
            print(f"Ошибка в планировщике привычек: {e}")
        
        # Проверяем раз в час
        await asyncio.sleep(3600)


async def weekly_report_worker():
    """Фоновый работник для отправки еженедельных отчётов (каждое воскресенье в 18:00)."""
    # Ждём инициализации
    await asyncio.sleep(60)
    
    while True:
        try:
            bot = get_bot_instance()
            if not bot:
                await asyncio.sleep(3600)
                continue
            
            db = SessionLocal()
            try:
                now_utc = datetime.now(timezone.utc)
                now_local = now_utc.astimezone(pytz.timezone(settings.default_timezone))
                
                # Проверяем, воскресенье ли и время около 18:00
                if now_local.weekday() == 6:  # Воскресенье
                    hour = now_local.hour
                    if 17 <= hour <= 19:  # В окне 17-19 часов
                        # Получаем всех пользователей
                        users = db.query(User).all()
                        
                        for user in users:
                            try:
                                report = generate_weekly_report(db, user)
                                await bot.send_message(
                                    chat_id=user.telegram_id,
                                    text=report,
                                    parse_mode="Markdown"
                                )
                                print(f"[WEEKLY] Отправлен отчёт пользователю {user.telegram_id}")
                            except Exception as e:
                                print(f"[WEEKLY] Ошибка отправки отчёта {user.telegram_id}: {e}")
                
            finally:
                db.close()
                
        except Exception as e:
            print(f"Ошибка в планировщике еженедельных отчётов: {e}")
        
        # Проверяем раз в час
        await asyncio.sleep(3600)

