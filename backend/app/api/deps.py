"""Shared API helpers: error contract and data loaders.

The legacy app returns errors as `{"errors": ["..."]}` with a proper HTTP
status — the new API keeps that exact contract so the frontend can be ported
without changing its error handling.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.habit import Habit
from app.models.habit_record import HabitRecord
from app.services.date_utils import PeriodError, resolve_period
from app.services.validation import ValidationError

# Standard dependency: one Session per request.
DbSession = Annotated[Session, Depends(get_db)]


def api_error(errors: list[str] | str, status: int = 400) -> HTTPException:
    if isinstance(errors, str):
        errors = [errors]
    return HTTPException(status_code=status, detail={"errors": errors})


def from_validation(exc: ValidationError) -> HTTPException:
    return api_error(exc.errors, 400)


def from_period(exc: PeriodError) -> HTTPException:
    return api_error(str(exc), 400)


def load_period(period: str | None, start: str | None, end: str | None) -> dict:
    """Resolve period query params the way the legacy routes did."""
    if not period:
        period = "custom" if (start or end) else "last_30_days"
    try:
        return resolve_period(period, start=start, end=end)
    except PeriodError as exc:
        raise from_period(exc) from exc


def active_habits(db: Session) -> list[Habit]:
    return list(
        db.scalars(
            select(Habit).where(Habit.is_archived.is_(False)).order_by(Habit.name)
        )
    )


def all_habits(db: Session) -> list[Habit]:
    return list(db.scalars(select(Habit).order_by(Habit.is_archived, Habit.name)))


def load_records(db: Session, habits: list[Habit]) -> list[HabitRecord]:
    if not habits:
        return []
    ids = [h.id for h in habits]
    return list(db.scalars(select(HabitRecord).where(HabitRecord.habit_id.in_(ids))))


def habit_or_404(db: Session, habit_id: int) -> Habit:
    habit = db.get(Habit, habit_id)
    if habit is None:
        raise api_error("Habit not found.", 404)
    return habit
