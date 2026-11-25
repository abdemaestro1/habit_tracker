"""Reminders CRUD + snooze/dismiss/complete (spec section 8)."""

from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, Query, Request
from sqlalchemy import select

from app.api.deps import DbSession, api_error
from app.models.goal import Goal
from app.models.habit import Habit
from app.models.milestone import Milestone
from app.models.reminder import Reminder
from app.schemas.reminders import ReminderIn, ReminderPatch, SnoozeIn
from app.services import reminder_scheduler

router = APIRouter(prefix="/api", tags=["reminders"])


def _reminder_or_404(db: DbSession, reminder_id: int) -> Reminder:
    reminder = db.get(Reminder, reminder_id)
    if reminder is None:
        raise api_error("Reminder not found.", 404)
    return reminder


@router.get("/reminders")
def list_reminders(
    db: DbSession,
    status: str | None = Query(None),
    include_disabled: bool = Query(True),
):
    stmt = select(Reminder)
    if status:
        stmt = stmt.where(Reminder.status == status)
    if not include_disabled:
        stmt = stmt.where(Reminder.is_enabled.is_(True))
    reminders = list(db.scalars(stmt.order_by(Reminder.id.desc())))

    # Next few upcoming occurrences for the list UI.
    now = datetime.now()
    upcoming = {
        r.id: moment
        for r, moment in reminder_scheduler.upcoming_occurrences(
            reminders, now, horizon_days=30
        )
    }
    return {
        "reminders": [
            {**r.to_dict(), "next_run": _iso(upcoming.get(r.id))}
            for r in reminders
        ]
    }


@router.post("/reminders", status_code=201)
def create_reminder(payload: ReminderIn, db: DbSession):
    data = payload.model_dump()
    _validate_schedule(data)

    reminder = Reminder(
        title=data["title"],
        description=data["description"],
        entity_type=data["entity_type"],
        entity_id=data["entity_id"],
        reminder_type=data["reminder_type"],
        remind_date=data["remind_date"],
        remind_time=data["remind_time"],
        repeat_weekday=data["repeat_weekday"],
        repeat_day=data["repeat_day"],
        lead_days=data["lead_days"],
        repeat_until=data["repeat_until"],
        is_enabled=data["is_enabled"],
    )
    _resolve_deadline_source(db, reminder)
    db.add(reminder)
    db.commit()
    db.refresh(reminder)
    return {"reminder": reminder.to_dict()}


@router.patch("/reminders/{reminder_id}")
def update_reminder(reminder_id: int, payload: ReminderPatch, db: DbSession):
    reminder = _reminder_or_404(db, reminder_id)
    data = payload.model_dump(exclude_unset=True)

    merged = {**_current(reminder), **data}
    _validate_schedule(merged)

    for key in (
        "title",
        "description",
        "reminder_type",
        "remind_date",
        "remind_time",
        "repeat_weekday",
        "repeat_day",
        "lead_days",
        "repeat_until",
        "is_enabled",
    ):
        if key in data:
            setattr(reminder, key, data[key])
    if "status" in data and data["status"] in (
        "pending",
        "dismissed",
        "completed",
        "cancelled",
    ):
        reminder.status = data["status"]
        if data["status"] == "pending":
            reminder.snooze_until = None

    _resolve_deadline_source(db, reminder)
    db.commit()
    db.refresh(reminder)
    return {"reminder": reminder.to_dict()}


@router.delete("/reminders/{reminder_id}")
async def delete_reminder(reminder_id: int, request: Request, db: DbSession):
    reminder = _reminder_or_404(db, reminder_id)
    try:
        body = await request.json()
    except Exception:
        body = {}
    if isinstance(body, dict) and body.get("confirm") is False:
        raise api_error("Deletion must be confirmed (confirm: true).")
    db.delete(reminder)  # cascades reminder_events
    db.commit()
    return {"deleted": reminder_id}


@router.post("/reminders/{reminder_id}/snooze")
def snooze_reminder(reminder_id: int, payload: SnoozeIn, db: DbSession):
    reminder = _reminder_or_404(db, reminder_id)
    reminder_scheduler.snooze(reminder, minutes=payload.minutes)
    db.commit()
    db.refresh(reminder)
    return {"reminder": reminder.to_dict()}


@router.post("/reminders/{reminder_id}/dismiss")
def dismiss_reminder(reminder_id: int, db: DbSession):
    reminder = _reminder_or_404(db, reminder_id)
    reminder.status = "dismissed"
    reminder.snooze_until = None
    db.commit()
    db.refresh(reminder)
    return {"reminder": reminder.to_dict()}


@router.post("/reminders/{reminder_id}/complete")
def complete_reminder(reminder_id: int, db: DbSession):
    reminder = _reminder_or_404(db, reminder_id)
    reminder.status = "completed"
    reminder.snooze_until = None
    db.commit()
    db.refresh(reminder)
    return {"reminder": reminder.to_dict()}


@router.post("/reminders/tick")
def tick(db: DbSession):
    """Run one scheduler pass immediately (also used by tests)."""
    created = reminder_scheduler.process_due(db)
    return {"fired": len(created), "notifications": [n.to_dict() for n in created]}


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------
def _validate_schedule(data: dict) -> None:
    rtype = data.get("reminder_type")
    if rtype == "once" and not data.get("remind_date"):
        raise api_error("One-time reminders require a date.")
    if rtype == "weekly" and data.get("repeat_weekday") is None:
        raise api_error("Weekly reminders require a weekday (0=Monday .. 6).")
    if rtype == "monthly" and data.get("repeat_day") is None:
        raise api_error("Monthly reminders require a day of month (1-31).")
    if rtype == "before_deadline":
        entity_type = data.get("entity_type")
        if entity_type not in ("goal", "milestone", "habit"):
            raise api_error(
                "Deadline reminders must be linked to a goal, milestone or habit."
            )


def _current(reminder: Reminder) -> dict:
    return {
        "title": reminder.title,
        "description": reminder.description,
        "reminder_type": reminder.reminder_type,
        "remind_date": reminder.remind_date,
        "remind_time": reminder.remind_time,
        "repeat_weekday": reminder.repeat_weekday,
        "repeat_day": reminder.repeat_day,
        "lead_days": reminder.lead_days,
        "repeat_until": reminder.repeat_until,
        "entity_type": reminder.entity_type,
        "entity_id": reminder.entity_id,
    }


def _resolve_deadline_source(db: DbSession, reminder: Reminder) -> None:
    """For before_deadline reminders, materialise the entity's deadline.

    The scheduler stays decoupled from the domain models: the deadline date
    is copied into remind_date at (re)creation time, and refreshed whenever
    the reminder is updated.
    """
    if reminder.reminder_type != "before_deadline":
        return
    deadline: date | None = None
    if reminder.entity_type == "goal" and reminder.entity_id:
        goal = db.get(Goal, reminder.entity_id)
        deadline = goal.deadline if goal else None
    elif reminder.entity_type == "milestone" and reminder.entity_id:
        ms = db.get(Milestone, reminder.entity_id)
        deadline = ms.deadline if ms else None
    elif reminder.entity_type == "habit" and reminder.entity_id:
        # Habits have no deadline; fall back to remind_date supplied by user.
        deadline = reminder.remind_date
    if deadline is not None:
        reminder.remind_date = deadline


def _iso(moment: datetime | None) -> str | None:
    return moment.isoformat(timespec="minutes") if moment else None
