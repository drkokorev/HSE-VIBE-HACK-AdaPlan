"""SQLAlchemy модели для базы данных."""
from sqlalchemy import Column, Integer, BigInteger, String, Text, DateTime, Boolean, ForeignKey
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from .database import Base


class User(Base):
    """Модель пользователя Telegram."""
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    telegram_id = Column(BigInteger, unique=True, index=True, nullable=False)
    timezone = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Event(Base):
    """Модель события календаря."""
    __tablename__ = "events"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True)

    # Время начала и конца в UTC
    start_utc = Column(DateTime(timezone=True), nullable=False)
    end_utc = Column(DateTime(timezone=True), nullable=False)

    # Напоминание
    remind_at_utc = Column(DateTime(timezone=True), nullable=True)
    reminder_sent = Column(Boolean, default=False)

    # Для отслеживания переносов
    moved_count = Column(Integer, default=0)
    cancelled = Column(Boolean, default=False)

    # Матрица Эйзенхауэра
    is_important = Column(Boolean, default=False)
    is_urgent = Column(Boolean, default=False)
    eisenhower_quadrant = Column(Integer, nullable=True)  # 1, 2, 3, или 4

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    user = relationship("User", backref="events")


class HabitStats(Base):
    """Модель статистики привычек пользователя."""
    __tablename__ = "habit_stats"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    habit_name = Column(String, nullable=False)  # например "exercise", "reading"
    habit_title = Column(String, nullable=False)  # отображаемое название, например "тренировка"
    
    frequency = Column(String, nullable=True)  # "daily", "weekly", "custom"
    average_start_time = Column(String, nullable=True)  # среднее время начала, например "19:00"
    average_duration_minutes = Column(Integer, nullable=True)
    count_occurrences = Column(Integer, default=0)
    last_occurrence_at = Column(DateTime(timezone=True), nullable=True)
    
    # Дополнительная информация
    typical_days = Column(String, nullable=True)  # дни недели, например "tuesday,thursday"
    confidence_score = Column(Integer, default=0)  # уверенность в привычке (0-100)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    user = relationship("User", backref="habit_stats")

