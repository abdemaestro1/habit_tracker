"""Habit & record schemas."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field, field_validator


class HabitIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    category_id: int | None = None
    tracking_type: str = "boolean"
    target_value: float | None = None
    target_unit: str = ""
    schedule_type: str = "daily"
    weekdays: list[int] = Field(default_factory=lambda: list(range(7)))
    priority: str = "medium"
    parts: list[str] = Field(default_factory=list)

    @field_validator("tracking_type")
    @classmethod
    def _tracking(cls, v: str) -> str:
        if v not in ("boolean", "duration", "count", "quantity"):
            raise ValueError("Unknown tracking type.")
        return v

    @field_validator("schedule_type")
    @classmethod
    def _schedule(cls, v: str) -> str:
        if v not in ("daily", "weekly"):
            raise ValueError("Unknown schedule type.")
        return v

    @field_validator("priority")
    @classmethod
    def _priority(cls, v: str) -> str:
        if v not in ("low", "medium", "high", "urgent"):
            raise ValueError("Priority must be one of: low, medium, high, urgent.")
        return v

    @field_validator("weekdays")
    @classmethod
    def _weekdays(cls, v: list[int]) -> list[int]:
        if any(not (0 <= d <= 6) for d in v):
            raise ValueError("Weekdays must be between 0 (Monday) and 6 (Sunday).")
        return sorted(set(v))


class HabitPatch(BaseModel):
    """Partial habit update — missing fields keep their current values."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = None
    category_id: int | None = None
    tracking_type: str | None = None
    target_value: float | None = None
    target_unit: str | None = None
    schedule_type: str | None = None
    weekdays: list[int] | None = None
    priority: str | None = None
    parts: list[str] | None = None

    @field_validator("tracking_type")
    @classmethod
    def _tracking(cls, v: str | None) -> str | None:
        if v is not None and v not in ("boolean", "duration", "count", "quantity"):
            raise ValueError("Unknown tracking type.")
        return v

    @field_validator("schedule_type")
    @classmethod
    def _schedule(cls, v: str | None) -> str | None:
        if v is not None and v not in ("daily", "weekly"):
            raise ValueError("Unknown schedule type.")
        return v

    @field_validator("priority")
    @classmethod
    def _priority(cls, v: str | None) -> str | None:
        if v is not None and v not in ("low", "medium", "high", "urgent"):
            raise ValueError("Priority must be one of: low, medium, high, urgent.")
        return v

    @field_validator("weekdays")
    @classmethod
    def _weekdays(cls, v: list[int] | None) -> list[int] | None:
        if v is not None and any(not (0 <= d <= 6) for d in v):
            raise ValueError("Weekdays must be between 0 (Monday) and 6 (Sunday).")
        return sorted(set(v)) if v is not None else None


class RecordIn(BaseModel):
    habit_id: int
    date: date
    status: str
    value: float | None = None
    parts_done: list[str] | None = None
    notes: str = ""

    @field_validator("status")
    @classmethod
    def _status(cls, v: str) -> str:
        if v not in ("completed", "half_done", "not_completed", "skipped"):
            raise ValueError(
                "Status must be one of: completed, half_done, not_completed, skipped."
            )
        return v


class BulkRecordIn(BaseModel):
    records: list[RecordIn]


class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)


class DeleteConfirm(BaseModel):
    confirm: bool = False
