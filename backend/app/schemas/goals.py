"""Goal & milestone schemas."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field, field_validator

GOAL_STATUSES = ("not_started", "in_progress", "completed", "paused", "cancelled")
PRIORITIES = ("low", "medium", "high", "urgent")
PROGRESS_MODES = ("manual", "auto_habits")


class GoalIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    description: str = ""
    category_id: int | None = None
    start_date: date | None = None
    deadline: date | None = None
    priority: str = "medium"
    progress_mode: str = "manual"
    manual_progress: float = 0.0
    target_value: float | None = None
    unit: str = ""
    status: str = "not_started"
    notes: str = ""
    habit_ids: list[int] = Field(default_factory=list)

    @field_validator("priority")
    @classmethod
    def _priority(cls, v: str) -> str:
        if v not in PRIORITIES:
            raise ValueError("Unknown priority.")
        return v

    @field_validator("progress_mode")
    @classmethod
    def _mode(cls, v: str) -> str:
        if v not in PROGRESS_MODES:
            raise ValueError("Unknown progress mode.")
        return v

    @field_validator("status")
    @classmethod
    def _status(cls, v: str) -> str:
        if v not in GOAL_STATUSES:
            raise ValueError("Unknown status.")
        return v

    @field_validator("manual_progress")
    @classmethod
    def _progress(cls, v: float) -> float:
        return max(0.0, min(100.0, v))


class GoalProgressIn(BaseModel):
    progress: float = Field(ge=0, le=100)


class GoalStatusIn(BaseModel):
    """In-place status change from the goal card / edit modal."""

    status: str

    @field_validator("status")
    @classmethod
    def _status(cls, v: str) -> str:
        v = (v or "").strip()
        if v not in GOAL_STATUSES:
            raise ValueError(
                f"Unknown status. Use one of: {', '.join(GOAL_STATUSES)}."
            )
        return v


class MilestoneIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    description: str = ""
    deadline: date | None = None
    priority: str = "medium"
    notes: str = ""

    @field_validator("priority")
    @classmethod
    def _priority(cls, v: str) -> str:
        if v not in PRIORITIES:
            raise ValueError("Unknown priority.")
        return v


class MilestonePatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = None
    deadline: date | None = None
    priority: str | None = None
    notes: str | None = None
    is_completed: bool | None = None
    position: int | None = None


class ReorderIn(BaseModel):
    ordered_ids: list[int] = Field(min_length=1)
