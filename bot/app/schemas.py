"""Pydantic схемы для валидации данных."""
from datetime import datetime, date, time
from typing import Optional, Literal, Union
from pydantic import BaseModel


class EventCreate(BaseModel):
    """Схема для создания события."""
    title: str
    description: Optional[str] = None
    start_local: datetime
    end_local: datetime
    remind_offset_minutes: Optional[int] = None
    is_important: Optional[bool] = None
    is_urgent: Optional[bool] = None
    eisenhower_quadrant: Optional[int] = None


class EventUpdate(BaseModel):
    """Схема для обновления события."""
    event_id: int
    title: Optional[str] = None
    description: Optional[str] = None
    start_local: Optional[datetime] = None
    end_local: Optional[datetime] = None
    remind_offset_minutes: Optional[int] = None
    is_important: Optional[bool] = None
    is_urgent: Optional[bool] = None
    eisenhower_quadrant: Optional[int] = None


class EventOut(BaseModel):
    """Схема для вывода события."""
    id: int
    title: str
    description: Optional[str]
    start_local: datetime
    end_local: datetime
    remind_at_local: Optional[datetime]
    is_important: Optional[bool] = None
    is_urgent: Optional[bool] = None
    eisenhower_quadrant: Optional[int] = None

    class Config:
        from_attributes = True


# Интенты
class BaseIntent(BaseModel):
    """Базовый класс для интентов."""
    intent: str


class CreateEventIntent(BaseIntent):
    """Интент создания события."""
    intent: Literal["create_event"]
    title: str
    description: Optional[str] = None
    date: date
    start_time: time
    end_time: Optional[time] = None
    duration_minutes: Optional[int] = None
    remind_offset_minutes: Optional[int] = None


class UpdateEventIntent(BaseIntent):
    """Интент обновления события."""
    intent: Literal["update_event"]
    title: Optional[str] = None
    date: Optional[date] = None
    start_time: Optional[time] = None
    new_title: Optional[str] = None
    new_description: Optional[str] = None
    new_date: Optional[date] = None
    new_start_time: Optional[time] = None
    new_end_time: Optional[time] = None
    new_duration_minutes: Optional[int] = None
    remind_offset_minutes: Optional[int] = None


class MoveEventIntent(BaseIntent):
    """Интент переноса события."""
    intent: Literal["move_event"]
    title: Optional[str] = None
    date: Optional[date] = None
    new_date: date
    new_start_time: time
    new_end_time: Optional[time] = None
    new_duration_minutes: Optional[int] = None


class DeleteEventIntent(BaseIntent):
    """Интент удаления события."""
    intent: Literal["delete_event"]
    title: Optional[str] = None
    date: Optional[date] = None


class ListEventsIntent(BaseIntent):
    """Интент списка событий."""
    intent: Literal["list_events"]
    period: Literal["day", "week"]
    date: Optional[date] = None


class HelpIntent(BaseIntent):
    """Интент помощи."""
    intent: Literal["help"]


# Объединяющий тип для всех интентов
CalendarIntent = Union[
    CreateEventIntent,
    UpdateEventIntent,
    MoveEventIntent,
    DeleteEventIntent,
    ListEventsIntent,
    HelpIntent
]

