"""Habits management routes (CRUD + categories)."""

from __future__ import annotations

from datetime import date

from flask import Blueprint, jsonify, request

from models import db_session
from models.habit import TRACKING_TYPE_LABELS, Category, Habit
from models.habit_record import HabitRecord
from services.statistics import compute_stats
from services.validation import (
    ValidationError,
    validate_category_payload,
    validate_habit_payload,
)

habits_bp = Blueprint("habits", __name__)


def _habit_or_404(habit_id):
    habit = db_session.get(Habit, habit_id)
    if habit is None:
        return None, (jsonify({"errors": ["Habit not found."]}), 404)
    return habit, None


@habits_bp.route("/habits")
def page():
    from flask import render_template

    return render_template("habits.html")


@habits_bp.route("/api/habits")
def api_list():
    include_archived = request.args.get("include_archived") in ("1", "true", "yes")
    query = db_session.query(Habit)
    if not include_archived:
        query = query.filter(Habit.is_archived.is_(False))
    habits = query.order_by(Habit.is_archived, Habit.name).all()

    # Lightweight per-habit stats for the current month (for the habit list).
    today = date.today()
    month_start = today.replace(day=1)
    record_counts = {}
    if habits:
        ids = [h.id for h in habits]
        rows = (
            db_session.query(HabitRecord.habit_id, HabitRecord.status)
            .filter(
                HabitRecord.habit_id.in_(ids),
                HabitRecord.date >= month_start,
                HabitRecord.date <= today,
            )
            .all()
        )
        for hid, status in rows:
            bucket = record_counts.setdefault(
                hid, {"completed": 0, "not_completed": 0, "skipped": 0}
            )
            if status in bucket:
                bucket[status] += 1

    return jsonify(
        {
            "habits": [
                {**h.to_dict(), "month": record_counts.get(h.id, {})}
                for h in habits
            ],
            "tracking_type_labels": TRACKING_TYPE_LABELS,
        }
    )


@habits_bp.route("/api/habits", methods=["POST"])
def api_create():
    data = request.get_json(silent=True) or {}
    try:
        clean = validate_habit_payload(data)
    except ValidationError as exc:
        return jsonify({"errors": exc.errors}), 400

    habit = Habit(
        name=clean["name"],
        description=clean["description"],
        category_id=clean["category_id"],
        tracking_type=clean["tracking_type"],
        target_value=clean["target_value"],
        target_unit=clean["target_unit"],
        schedule_type=clean["schedule_type"],
    )
    habit.weekday_list = clean["weekdays"]
    db_session.add(habit)
    db_session.commit()
    db_session.refresh(habit)
    return jsonify({"habit": habit.to_dict()}), 201


@habits_bp.route("/api/habits/<int:habit_id>", methods=["PUT", "PATCH"])
def api_update(habit_id):
    habit, error = _habit_or_404(habit_id)
    if error:
        return error

    data = request.get_json(silent=True) or {}
    # Merge with existing values so partial payloads behave predictably.
    merged = {
        "name": data.get("name", habit.name),
        "description": data.get("description", habit.description),
        "category_id": data.get("category_id", habit.category_id),
        "tracking_type": data.get("tracking_type", habit.tracking_type),
        "target_value": data.get("target_value", habit.target_value),
        "target_unit": data.get("target_unit", habit.target_unit),
        "schedule_type": data.get("schedule_type", habit.schedule_type),
        "weekdays": data.get("weekdays", habit.weekday_list),
    }
    try:
        clean = validate_habit_payload(merged)
    except ValidationError as exc:
        return jsonify({"errors": exc.errors}), 400

    # Changing tracking type invalidates old values: keep records but reset
    # the stored value so statistics do not mix units.
    if clean["tracking_type"] != habit.tracking_type:
        for record in habit.records:
            if record.value is not None:
                record.value = None
                record.target_value = clean["target_value"]

    habit.name = clean["name"]
    habit.description = clean["description"]
    habit.category_id = clean["category_id"]
    habit.tracking_type = clean["tracking_type"]
    habit.target_value = clean["target_value"]
    habit.target_unit = clean["target_unit"]
    habit.schedule_type = clean["schedule_type"]
    habit.weekday_list = clean["weekdays"]

    db_session.commit()
    db_session.refresh(habit)
    return jsonify({"habit": habit.to_dict()})


@habits_bp.route("/api/habits/<int:habit_id>/archive", methods=["POST"])
def api_archive(habit_id):
    habit, error = _habit_or_404(habit_id)
    if error:
        return error
    data = request.get_json(silent=True) or {}
    archived = data.get("archived")
    if archived is None:
        archived = not habit.is_archived
    habit.is_archived = bool(archived)
    db_session.commit()
    return jsonify({"habit": habit.to_dict()})


@habits_bp.route("/api/habits/<int:habit_id>", methods=["DELETE"])
def api_delete(habit_id):
    habit, error = _habit_or_404(habit_id)
    if error:
        return error
    data = request.get_json(silent=True) or {}
    if not data.get("confirm"):
        return jsonify(
            {"errors": ["Deletion must be confirmed (confirm: true)."]}
        ), 400
    db_session.delete(habit)  # cascade removes its records
    db_session.commit()
    return jsonify({"deleted": habit_id})


@habits_bp.route("/api/habits/<int:habit_id>/stats")
def api_habit_stats(habit_id):
    """Per-habit statistics over an arbitrary period (used by habit detail)."""
    habit, error = _habit_or_404(habit_id)
    if error:
        return error
    from services.date_utils import PeriodError, resolve_period

    try:
        period = resolve_period(
            request.args.get("period", "last_30_days"),
            start=request.args.get("start"),
            end=request.args.get("end"),
        )
    except PeriodError as exc:
        return jsonify({"errors": [str(exc)]}), 400

    records = (
        db_session.query(HabitRecord).filter_by(habit_id=habit.id).all()
    )
    stats = compute_stats([habit], records, period["start"], period["end"])
    return jsonify({"period": period, "stats": stats})


# ----------------------------------------------------------------------
# Categories
# ----------------------------------------------------------------------
@habits_bp.route("/api/categories")
def api_categories():
    categories = db_session.query(Category).order_by(Category.name).all()
    return jsonify({"categories": [c.to_dict() for c in categories]})


@habits_bp.route("/api/categories", methods=["POST"])
def api_category_create():
    data = request.get_json(silent=True) or {}
    try:
        clean = validate_category_payload(data)
    except ValidationError as exc:
        return jsonify({"errors": exc.errors}), 400

    existing = (
        db_session.query(Category)
        .filter(Category.name.ilike(clean["name"]))
        .first()
    )
    if existing:
        return jsonify({"errors": ["That category already exists."]}), 400

    category = Category(name=clean["name"])
    db_session.add(category)
    db_session.commit()
    db_session.refresh(category)
    return jsonify({"category": category.to_dict()}), 201


@habits_bp.route("/api/categories/<int:category_id>", methods=["DELETE"])
def api_category_delete(category_id):
    category = db_session.get(Category, category_id)
    if category is None:
        return jsonify({"errors": ["Category not found."]}), 404

    in_use = db_session.query(Habit).filter_by(category_id=category.id).count()
    if in_use:
        return (
            jsonify(
                {
                    "errors": [
                        f"Category is used by {in_use} habit(s). "
                        "Reassign them first."
                    ]
                }
            ),
            400,
        )
    db_session.delete(category)
    db_session.commit()
    return jsonify({"deleted": category_id})
