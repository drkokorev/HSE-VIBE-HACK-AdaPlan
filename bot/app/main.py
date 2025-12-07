"""Точка входа приложения."""
import asyncio
from .telegram_bot import setup_bot, bot_instance
from .scheduler import reminder_worker, analyze_habits_worker, weekly_report_worker
from .database import init_db


async def main():
    """Главная функция запуска бота и планировщика."""
    try:
        # Инициализация БД
        print("[MAIN] Запуск приложения...")
        init_db()
        
        # Настройка бота
        print("[MAIN] Настройка бота...")
        bot, dp = await setup_bot()
        
        print("[MAIN] Бот запущен, ожидание сообщений...")
        # Запускаем бота и все планировщики параллельно
        await asyncio.gather(
            dp.start_polling(bot),
            reminder_worker(),
            analyze_habits_worker(),
            weekly_report_worker()
        )
    except Exception as e:
        print(f"[MAIN] Критическая ошибка: {e}")
        import traceback
        traceback.print_exc()
        raise


if __name__ == "__main__":
    asyncio.run(main())

