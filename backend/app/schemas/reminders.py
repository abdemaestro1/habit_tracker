"""Reminder & notification schemas."""

from __future__ import annotations

from datetime import date, datetime, time

from pydantic import BaseModel, Field, field_validator

REMINDER_TYPES = ("once", "daily", "weekly", "monthly", "before_deadline")
ENTITY_TYPES = ("habit", "goal", "milestone", "task", "deadline")


class ReminderIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    description: str = ""
    entity_type: str | None = None
    entity_id: int | None = None
    reminder_type: str = "once"
    remind_date: date | None = None
    remind_time: time = time(9, 0)
    repeat_weekday: int | None = None
    repeat_day: int | None = None
    lead_days: int = 1
    repeat_until: date | None = None
    is_enabled: bool = True

    @field_validator("reminder_type")
    @classmethod
    def _type(cls, v: str) -> str:
        if v not in REMINDER_TYPES:
            raise ValueError("Unknown reminder type.")
        return v

    @field_validator("entity_type")
    @classmethod
    def _entity(cls, v: str | None) -> str | None:
        if v is not None and v not in ENTITY_TYPES:
            raise ValueError("Unknown entity type.")
        return v

    @field_validator("repeat_weekday")
    @classmethod
    def _weekday(cls, v: int | None) -> int | None:
        if v is not None and not (0 <= v <= 6):
            raise ValueError("Weekday must be 0 (Monday) .. 6 (Sunday).")
        return v


class ReminderPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = None
    reminder_type: str | None = None
    remind_date: date | None = None
    remind_time: time | None = None
    repeat_weekday: int | None = None
    repeat_day: int | None = None
    lead_days: int | None = None
    repeat_until: date | None = None
    is_enabled: bool | None = None
    status: str | None = None


class SnoozeIn(BaseModel):
    minutes: int = Field(default=10, ge=1, le=10080)


class MarkReadIn(BaseModel):
    ids: list[int] | None = None
