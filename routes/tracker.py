"""Daily Tracker routes: read and write habit records for a date."""

from __future__ import annotations

from datetime import date, timedelta

from flask import Blueprint, jsonify, request

from models import db_session
from models.habit import Habit
from models.habit_record import HabitRecord, STATUS_LABELS
from services.date_utils import PeriodError, format_date, parse_date
from services.statistics import index_records, scheduled_dates
from services.validation import ValidationError, validate_record_payload

tracker_bp = Blueprint("tracker", __name__)


def _active_habits():
    return (
        db_session.query(Habit)
        .filter(Habit.is_archived.is_(False))
        .order_by(Habit.name)
        .all()
    )


@tracker_bp.route("/tracker")
def page():
    """Daily tracker page. The date is passed to the client as a default."""
    raw = request.args.get("date")
    try:
        selected = parse_date(raw, "date") if raw else date.today()
    except PeriodError:
        selected = date.today()
    if selected > date.today():
        selected = date.today()
    return render("tracker.html", selected_date=selected)


def render(template, **context):
    from flask import render_template

    return render_template(template, **context)


@tracker_bp.route("/api/tracker")
def api_day():
    """Habits + records for one date, ready for the tracker UI."""
    raw = request.args.get("date")
    try:
        day = parse_date(raw, "date") if raw else date.today()
    except PeriodError as exc:
        return jsonify({"errors": [str(exc)]}), 400
    if day > date.today():
        return jsonify({"errors": ["Cannot view future dates."]}), 400

    habits = _active_habits()
    habit_ids = [h.id for h in habits]
    records = []
    if habit_ids:
        records = (
            db_session.query(HabitRecord)
            .filter(
                HabitRecord.habit_id.in_(habit_ids),
                HabitRecord.date == day,
            )
            .all()
    )
    idx = index_records(records)

    # Recent history per habit (last 30 scheduled days) for quick editing.
    history_start = day - timedelta(days=45)
    history_records = []
    if habit_ids:
        history_records = (
            db_session.query(HabitRecord)
            .filter(
                HabitRecord.habit_id.in_(habit_ids),
                HabitRecord.date >= history_start,
                HabitRecord.date <= day,
            )
            .all()
        )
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
                {
                    "date": d.isoformat(),
                    "status": rec.status if rec else "not_recorded",
                }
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

    return jsonify(
        {
            "date": day.isoformat(),
            "date_label": format_date(day),
            "is_today": day == date.today(),
            "habits": items,
            "statuses": STATUS_LABELS,
        }
    )


@tracker_bp.route("/api/records", methods=["POST"])
def save_record():
    """Create or update the record for (habit, date). Idempotent upsert."""
    data = request.get_json(silent=True) or {}

    habit_id = data.get("habit_id")
    try:
        habit = db_session.get(Habit, int(habit_id))
    except (TypeError, ValueError):
        habit = None
    if habit is None:
        return jsonify({"errors": ["Habit not found."]}), 404
    if habit.is_archived:
        return jsonify({"errors": ["This habit is archived."]}), 400

    try:
        clean = validate_record_payload(data, habit)
    except ValidationError as exc:
        return jsonify({"errors": exc.errors}), 400

    # Records cannot predate the habit: such rows would never be scheduled
    # and would silently drop out of every statistic.
    if clean["date"] < habit.created_date:
        return (
            jsonify(
                {
                    "errors": [
                        f"This habit was created on "
                        f"{habit.created_date.isoformat()}; earlier records "
                        "would not be counted."
                    ]
                }
            ),
            400,
        )

    record = (
        db_session.query(HabitRecord)
        .filter_by(habit_id=habit.id, date=clean["date"])
        .first()
    )

    if record is None:
        record = HabitRecord(habit_id=habit.id, date=clean["date"])
        db_session.add(record)

    # Update in place: the primary key and creation time are preserved.
    record.status = clean["status"]
    record.value = clean["value"]
    record.target_value = clean["target_value"]
    record.notes = clean["notes"]
    # updated_at is refreshed by the SQLAlchemy onupdate hook.

    db_session.commit()
    db_session.refresh(record)
    return jsonify({"record": record.to_dict()})


@tracker_bp.route("/api/records/<int:record_id>", methods=["DELETE"])
def delete_record(record_id):
    """Remove a record so the day returns to 'not recorded'."""
    record = db_session.get(HabitRecord, record_id)
    if record is None:
        return jsonify({"errors": ["Record not found."]}), 404
    db_session.delete(record)
    db_session.commit()
    return jsonify({"deleted": record_id})


@tracker_bp.route("/api/records/bulk", methods=["POST"])
def bulk_save():
    """Save several records at once (used by 'mark all as completed')."""
    data = request.get_json(silent=True) or {}
    entries = data.get("records")
    if not isinstance(entries, list):
        return jsonify({"errors": ["records must be a list."]}), 400

    saved, errors = [], []
    for entry in entries[:200]:
        habit_id = entry.get("habit_id") if isinstance(entry, dict) else None
        try:
            habit = db_session.get(Habit, int(habit_id))
        except (TypeError, ValueError):
            habit = None
        if habit is None:
            errors.append({"habit_id": habit_id, "errors": ["Habit not found."]})
            continue
        try:
            clean = validate_record_payload(entry, habit)
        except ValidationError as exc:
            errors.append({"habit_id": habit_id, "errors": exc.errors})
            continue

        record = (
            db_session.query(HabitRecord)
            .filter_by(habit_id=habit.id, date=clean["date"])
            .first()
        )
        if record is None:
            record = HabitRecord(habit_id=habit.id, date=clean["date"])
            db_session.add(record)
        record.status = clean["status"]
        record.value = clean["value"]
        record.target_value = clean["target_value"]
        record.notes = clean["notes"]
        saved.append(record)

    db_session.commit()
    return jsonify(
        {
            "saved": [r.to_dict() for r in saved],
            "errors": errors,
        }
    )
