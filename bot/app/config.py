"""Конфигурация приложения из переменных окружения."""
import os
from pathlib import Path
from dotenv import load_dotenv

# Загружаем .env из директории bot/
env_path = Path(__file__).parent.parent / ".env"
if env_path.exists():
    load_dotenv(dotenv_path=env_path)
    print(f"[CONFIG] Загружен .env файл: {env_path}")
else:
    print(f"[CONFIG] WARNING: .env файл не найден: {env_path}")
    print("[CONFIG] Используются значения по умолчанию или переменные окружения системы")


class Settings:
    """Настройки приложения."""
    
    # Telegram
    telegram_bot_token: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    
    # Database
    database_url: str = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg2://calendar_user:calendar_pass@db:5432/calendar_db"
    )
    
    # OpenRouter
    openrouter_api_key: str = os.getenv("OPENROUTER_API_KEY", "")
    openrouter_model: str = os.getenv("OPENROUTER_MODEL", "openrouter/auto")
    
    # OpenAI (для Whisper)
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    
    # Timezone
    default_timezone: str = os.getenv("DEFAULT_TIMEZONE", "Europe/Vilnius")
    
    # Напоминания
    reminder_check_interval_seconds: int = int(os.getenv("REMINDER_CHECK_INTERVAL_SECONDS", "60"))


# Глобальный экземпляр настроек
settings = Settings()

# Валидация DATABASE_URL
if settings.database_url:
    # Проверяем, что в URL указана правильная база данных
    if "/calendar_db" not in settings.database_url and "/calendar_user" in settings.database_url:
        print("[WARNING] DATABASE_URL содержит неправильное имя базы данных!")
        print(f"[WARNING] Текущий URL: {settings.database_url.split('@')[-1] if '@' in settings.database_url else settings.database_url}")
        print("[WARNING] База данных должна называться 'calendar_db', а не 'calendar_user'")
        print("[WARNING] Правильный формат: postgresql+psycopg2://calendar_user:calendar_pass@db:5432/calendar_db")
    elif "/calendar_db" in settings.database_url:
        print(f"[CONFIG] DATABASE_URL настроен правильно: {settings.database_url.split('@')[-1] if '@' in settings.database_url else settings.database_url}")

