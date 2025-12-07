"""Инициализация базы данных."""
from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from .config import settings

# Логируем URL для отладки (без пароля)
db_url_for_log = settings.database_url.split('@')[-1] if '@' in settings.database_url else settings.database_url
print(f"[DATABASE] Подключение к БД: {db_url_for_log}")

# Создание engine
engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    echo=False
)

# Создание SessionLocal
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Базовый класс для моделей
Base = declarative_base()


def init_db():
    """Инициализация базы данных - создание всех таблиц."""
    try:
        print("[DATABASE] Инициализация базы данных...")
        Base.metadata.create_all(bind=engine)
        
        # Миграция: добавляем новые колонки если их нет
        from sqlalchemy import text, inspect
        inspector = inspect(engine)
        
        # Проверяем таблицу events
        if 'events' in inspector.get_table_names():
            columns = [col['name'] for col in inspector.get_columns('events')]
            
            # Добавляем moved_count если нет
            if 'moved_count' not in columns:
                print("[DATABASE] Добавляем колонку moved_count в events...")
                with engine.connect() as conn:
                    conn.execute(text("ALTER TABLE events ADD COLUMN moved_count INTEGER DEFAULT 0"))
                    conn.commit()
            
            # Добавляем cancelled если нет
            if 'cancelled' not in columns:
                print("[DATABASE] Добавляем колонку cancelled в events...")
                with engine.connect() as conn:
                    conn.execute(text("ALTER TABLE events ADD COLUMN cancelled BOOLEAN DEFAULT FALSE"))
                    conn.commit()
            
            # Добавляем поля матрицы Эйзенхауэра
            if 'is_important' not in columns:
                print("[DATABASE] Добавляем колонку is_important в events...")
                with engine.connect() as conn:
                    conn.execute(text("ALTER TABLE events ADD COLUMN is_important BOOLEAN DEFAULT FALSE"))
                    conn.commit()
            
            if 'is_urgent' not in columns:
                print("[DATABASE] Добавляем колонку is_urgent в events...")
                with engine.connect() as conn:
                    conn.execute(text("ALTER TABLE events ADD COLUMN is_urgent BOOLEAN DEFAULT FALSE"))
                    conn.commit()
            
            if 'eisenhower_quadrant' not in columns:
                print("[DATABASE] Добавляем колонку eisenhower_quadrant в events...")
                with engine.connect() as conn:
                    conn.execute(text("ALTER TABLE events ADD COLUMN eisenhower_quadrant INTEGER"))
                    conn.commit()
        
        print("[DATABASE] База данных успешно инициализирована")
    except Exception as e:
        print(f"[DATABASE] Ошибка при инициализации БД: {e}")
        import traceback
        traceback.print_exc()
        raise


def get_db():
    """Генератор сессий БД."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

