"""Daily Tracker routes: read and write habit records for a date.

Faithful port of routes/tracker.py.
"""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Query, Request
from sqlalchemy import select

from app.api.deps import DbSession, active_habits, api_error, from_validation
from app.models.habit import Habit
from app.models.habit_record import STATUS_LABELS, HabitRecord
from app.schemas.habits import BulkRecordIn, RecordIn
from app.services.date_utils import PeriodError, format_date, parse_date
from app.services.statistics import index_records, scheduled_dates
from app.services.validation import ValidationError, validate_record_payload

router = APIRouter(prefix="/api", tags=["tracker"])


@router.get("/tracker")
def api_day(
    db: DbSession,
    date_q: str | None = Query(None, alias="date"),
):
    """Habits + records for one date, ready for the tracker UI."""
    try:
        day = parse_date(date_q, "date") if date_q else date.today()
    except PeriodError as exc:
        raise api_error(str(exc)) from exc
    if day > date.today():
        raise api_error("Cannot view future dates.")

    habits = active_habits(db)
    habit_ids = [h.id for h in habits]

    records: list[HabitRecord] = []
    history_records: list[HabitRecord] = []
    if habit_ids:
        records = list(
            db.scalars(
                select(HabitRecord).where(
                    HabitRecord.habit_id.in_(habit_ids),
                    HabitRecord.date == day,
                )
            )
        )
        history_start = day - timedelta(days=45)
        history_records = list(
            db.scalars(
                select(HabitRecord).where(
                    HabitRecord.habit_id.in_(habit_ids),
                    HabitRecord.date >= history_start,
                    HabitRecord.date <= day,
                )
            )
        )
    idx = index_records(records)
    history_start = day - timedelta(days=45)
    history_idx = index_records(history_records)

    items = []
    for habit in habits:
        scheduled = habit.is_scheduled_on(day)
        record = idx.get((habit.id, day))

        # Last 10 scheduled days up to (and including) the selected date.
        recent_days = scheduled_dates(habit, history_start, day)[-10:]
        history = []
        for d in recent_days:
            rec = history_idx.get((habit.id, d))
            history.append(
                {"date": d.isoformat(), "status": rec.status if rec else "not_recorded"}
            )

        items.append(
            {
                "habit": habit.to_dict(),
                "scheduled": scheduled,
                "record": record.to_dict() if record else None,
                "history": history,
            }
        )

    # Sort: scheduled first, then by name.
    items.sort(key=lambda i: (not i["scheduled"], i["habit"]["name"].lower()))

    return {
        "date": day.isoformat(),
        "date_label": format_date(day),
        "is_today": day == date.today(),
        "habits": items,
        "statuses": STATUS_LABELS,
    }


@router.post("/records")
def save_record(payload: RecordIn, db: DbSession):
    """Create or update the record for (habit, date). Idempotent upsert."""
    habit = db.get(Habit, payload.habit_id)
    if habit is None:
        raise api_error("Habit not found.", 404)
    if habit.is_archived:
        raise api_error("This habit is archived.")

    try:
        clean = validate_record_payload(payload.model_dump(mode="json"), habit)
    except ValidationError as exc:
        raise from_validation(exc) from exc

    # Records cannot predate the habit: such rows would never be scheduled
    # and would silently drop out of every statistic.
    if clean["date"] < habit.created_date:
        raise api_error(
            f"This habit was created on {habit.created_date.isoformat()}; "
            "earlier records would not be counted."
        )

    record = db.scalar(
        select(HabitRecord).where(
            HabitRecord.habit_id == habit.id, HabitRecord.date == clean["date"]
        )
    )
    if record is None:
        record = HabitRecord(habit_id=habit.id, date=clean["date"])
        db.add(record)

    # Update in place: primary key and creation time are preserved.
    record.status = clean["status"]
    record.value = clean["value"]
    record.target_value = clean["target_value"]
    record.parts_done_list = clean["parts_done"]
    record.notes = clean["notes"]

    db.commit()
    db.refresh(record)
    return {"record": record.to_dict()}


@router.delete("/records/{record_id}")
def delete_record(record_id: int, db: DbSession):
    """Remove a record so the day returns to 'not recorded'."""
    record = db.get(HabitRecord, record_id)
    if record is None:
        raise api_error("Record not found.", 404)
    db.delete(record)
    db.commit()
    return {"deleted": record_id}


@router.post("/records/bulk")
def bulk_save(payload: BulkRecordIn, db: DbSession):
    """Save several records at once (used by 'mark all as completed')."""
    saved: list[HabitRecord] = []
    errors: list[dict] = []

    for entry in payload.records[:200]:
        habit = db.get(Habit, entry.habit_id)
        if habit is None:
            errors.append(
                {"habit_id": entry.habit_id, "errors": ["Habit not found."]}
            )
            continue
        try:
            clean = validate_record_payload(entry.model_dump(mode="json"), habit)
        except ValidationError as exc:
            errors.append({"habit_id": entry.habit_id, "errors": exc.errors})
            continue

        if clean["date"] < habit.created_date:
            errors.append(
                {
                    "habit_id": entry.habit_id,
                    "errors": [
                        f"This habit was created on {habit.created_date.isoformat()}."
                    ],
                }
            )
            continue

        record = db.scalar(
            select(HabitRecord).where(
                HabitRecord.habit_id == habit.id, HabitRecord.date == clean["date"]
            )
        )
        if record is None:
            record = HabitRecord(habit_id=habit.id, date=clean["date"])
            db.add(record)
        record.status = clean["status"]
        record.value = clean["value"]
        record.target_value = clean["target_value"]
        record.parts_done_list = clean["parts_done"]
        record.notes = clean["notes"]
        saved.append(record)

    db.commit()
    return {"saved": [r.to_dict() for r in saved], "errors": errors}
