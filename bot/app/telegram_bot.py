"""Telegram-бот на aiogram."""
import asyncio
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message, Voice
from sqlalchemy.orm import Session
from datetime import datetime, timezone
import httpx

from .config import settings
from .database import get_db, init_db
from .nlp_agent import handle_user_query, get_or_create_user
from .stt_client import transcribe_voice

# Глобальные переменные для бота (нужны для планировщика)
bot_instance = None
dp = None


async def download_file(file_path: str) -> bytes:
    """Скачивает файл из Telegram."""
    async with httpx.AsyncClient() as client:
        url = f"https://api.telegram.org/file/bot{settings.telegram_bot_token}/{file_path}"
        response = await client.get(url)
        response.raise_for_status()
        return response.content


async def start_command(message: Message):
    """Обработчик команды /start."""
    db = next(get_db())
    try:
        user = get_or_create_user(db, message.from_user.id)
        
        welcome_text = """👋 Привет! Я твой персональный календарь-бот.

Я понимаю текстовые и голосовые сообщения на русском языке.

*Что я умею:*
• Создавать события
• Показывать события (сегодня, завтра, на дату)
• Редактировать и удалять события
• Переносить события
• Создавать напоминания

*Примеры команд:*
• "Создай встречу завтра в 15:00"
• "Покажи мои события на завтра"
• "Отмени встречу с врачом в понедельник"
• "Напомни за час до начала"

Можете писать текстом или отправлять голосовые сообщения! 🎤

Напишите /help для подробной справки."""
        
        await message.answer(welcome_text, parse_mode="Markdown")
        
    finally:
        db.close()


async def help_command(message: Message):
    """Обработчик команды /help."""
    from .nlp_agent import get_help_message
    help_text = get_help_message()
    await message.answer(help_text, parse_mode="Markdown")


async def habits_command(message: Message):
    """Обработчик команды /habits."""
    db = next(get_db())
    try:
        user = get_or_create_user(db, message.from_user.id)
        
        from .habit_detector import analyze_user_habits, format_habits_report
        from .nlp_agent import get_user_timezone
        import pytz
        
        user_tz = get_user_timezone(user)
        habits = analyze_user_habits(db, user)
        report = format_habits_report(habits, user_tz)
        
        await message.answer(report, parse_mode="Markdown")
        
    except Exception as e:
        await message.answer(
            "Ошибка при анализе привычек. Попробуйте позже.",
            parse_mode="Markdown"
        )
        print(f"Ошибка в habits_command: {e}")
    finally:
        db.close()


async def weekly_command(message: Message):
    """Обработчик команды /weekly."""
    db = next(get_db())
    try:
        user = get_or_create_user(db, message.from_user.id)
        
        from .weekly_report import generate_weekly_report
        report = generate_weekly_report(db, user)
        
        await message.answer(report, parse_mode="Markdown")
        
    except Exception as e:
        await message.answer(
            "Ошибка при генерации отчёта. Попробуйте позже.",
            parse_mode="Markdown"
        )
        print(f"Ошибка в weekly_command: {e}")
    finally:
        db.close()


async def matrix_command(message: Message):
    """Обработчик команды /matrix."""
    db = next(get_db())
    try:
        user = get_or_create_user(db, message.from_user.id)
        
        from .eisenhower_matrix import get_events_by_quadrant, format_matrix_report, get_user_timezone
        import pytz
        
        user_tz = get_user_timezone(user)
        quadrants = get_events_by_quadrant(db, user, days_ahead=3)
        report = format_matrix_report(quadrants, user_tz, days_ahead=3)
        
        await message.answer(report, parse_mode="Markdown")
        
    except Exception as e:
        await message.answer(
            "Ошибка при генерации матрицы. Попробуйте позже.",
            parse_mode="Markdown"
        )
        print(f"Ошибка в matrix_command: {e}")
        import traceback
        traceback.print_exc()
    finally:
        db.close()


async def text_handler(message: Message):
    """Обработчик текстовых сообщений."""
    db = next(get_db())
    try:
        telegram_id = message.from_user.id
        print(f"[TEXT_HANDLER] Получено сообщение от telegram_id={telegram_id}, текст: {message.text[:50]}")
        user = get_or_create_user(db, telegram_id)
        print(f"[TEXT_HANDLER] Пользователь: user_id={user.id}, telegram_id={user.telegram_id}")
        now_utc = datetime.now(timezone.utc)
        
        # Обрабатываем запрос (возвращает ответ и опциональный совет)
        response, suggestion = await handle_user_query(db, user, message.text, now_utc, return_suggestion=True)
        
        await message.answer(response, parse_mode="Markdown")
        
        # Отправляем умный совет отдельным сообщением, если есть
        if suggestion:
            await asyncio.sleep(1)  # Небольшая задержка для лучшего UX
            await message.answer(suggestion, parse_mode="Markdown")
        
    except Exception as e:
        await message.answer(
            "Что-то пошло не так, попробуйте переформулировать запрос или ещё раз.",
            parse_mode="Markdown"
        )
        print(f"Ошибка в text_handler: {e}")
    finally:
        db.close()


async def voice_handler(message: Message):
    """Обработчик голосовых сообщений."""
    db = next(get_db())
    try:
        # Скачиваем файл
        file = await bot_instance.get_file(message.voice.file_id)
        file_bytes = await download_file(file.file_path)
        print(f"[VOICE] Скачан файл, размер: {len(file_bytes)} байт")
        
        # Транскрибируем
        try:
            transcribed_text = await transcribe_voice(file_bytes)
            if not transcribed_text or not transcribed_text.strip():
                await message.answer("❌ Не удалось распознать речь. Попробуйте записать сообщение ещё раз.")
                return
            
            print(f"[VOICE] Транскрибировано: {transcribed_text}")
            await message.answer(f"🎤 Вы сказали: {transcribed_text}")
        except Exception as e:
            error_msg = str(e)
            # Более понятное сообщение для пользователя
            if "квота" in error_msg.lower() or "quota" in error_msg.lower():
                await message.answer(
                    "❌ *Проблема с OpenAI API*\n\n"
                    "У вашего API ключа закончилась квота или не настроен биллинг.\n\n"
                    "Что делать:\n"
                    "1. Проверьте баланс на https://platform.openai.com/account/billing\n"
                    "2. Настройте биллинг и пополните баланс\n"
                    "3. Или используйте текстовые сообщения вместо голосовых",
                    parse_mode="Markdown"
                )
            elif "api key" in error_msg.lower() or "ключ" in error_msg.lower():
                await message.answer(
                    "❌ *Проблема с API ключом*\n\n"
                    "Неверный или отсутствующий OPENAI_API_KEY.\n"
                    "Проверьте настройки бота.",
                    parse_mode="Markdown"
                )
            else:
                await message.answer(f"❌ Не смог распознать голос: {error_msg}")
            
            print(f"[VOICE] Ошибка транскрибации: {e}")
            import traceback
            traceback.print_exc()
            return
        
        # Обрабатываем как текстовый запрос
        user = get_or_create_user(db, message.from_user.id)
        now_utc = datetime.now(timezone.utc)
        
        response, suggestion = await handle_user_query(db, user, transcribed_text, now_utc, return_suggestion=True)
        await message.answer(response, parse_mode="Markdown")
        
        # Отправляем умный совет отдельным сообщением, если есть
        if suggestion:
            await asyncio.sleep(1)
            await message.answer(suggestion, parse_mode="Markdown")
        
    except Exception as e:
        await message.answer(
            "❌ Что-то пошло не так при обработке голосового сообщения. Попробуйте ещё раз.",
            parse_mode="Markdown"
        )
        print(f"[VOICE] Ошибка в voice_handler: {e}")
        import traceback
        traceback.print_exc()
    finally:
        db.close()


async def setup_bot():
    """Настройка и запуск бота."""
    global bot_instance, dp
    
    # Создание бота и диспетчера
    bot_instance = Bot(token=settings.telegram_bot_token)
    dp = Dispatcher()
    
    # Регистрация хэндлеров
    dp.message.register(start_command, Command("start"))
    dp.message.register(help_command, Command("help"))
    dp.message.register(habits_command, Command("habits"))
    dp.message.register(weekly_command, Command("weekly"))
    dp.message.register(matrix_command, Command("matrix"))
    dp.message.register(advice_command, Command("advice"))
    dp.message.register(voice_handler, F.voice)
    dp.message.register(text_handler)
    
    return bot_instance, dp

