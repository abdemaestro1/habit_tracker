"""Settings routes: backup/restore, sample data, reset."""

from __future__ import annotations

import json
from datetime import datetime

from flask import Blueprint, jsonify, render_template, request

from models import db_session
from models.habit import Category, Habit
from models.habit_record import HabitRecord
from services import sample_data
from services.validation import ValidationError, validate_category_payload

settings_bp = Blueprint("settings", __name__)


@settings_bp.route("/settings")
def page():
    habit_count = db_session.query(Habit).count()
    record_count = db_session.query(HabitRecord).count()
    archived = db_session.query(Habit).filter_by(is_archived=True).count()
    return render_template(
        "settings.html",
        habit_count=habit_count,
        record_count=record_count,
        archived_count=archived,
        demo_active=sample_data.has_demo_data(),
    )


@settings_bp.route("/api/settings/status")
def api_status():
    return jsonify(
        {
            "habits": db_session.query(Habit).count(),
            "records": db_session.query(HabitRecord).count(),
            "categories": db_session.query(Category).count(),
            "archived": db_session.query(Habit).filter_by(is_archived=True).count(),
            "demo": sample_data.has_demo_data(),
        }
    )


# ----------------------------------------------------------------------
# Sample (demonstration) data
# ----------------------------------------------------------------------
@settings_bp.route("/api/settings/sample-data", methods=["POST"])
def api_sample_data():
    data = request.get_json(silent=True) or {}
    action = data.get("action")

    if action == "generate":
        try:
            days = int(data.get("days", 90))
        except (TypeError, ValueError):
            return jsonify({"errors": ["days must be a number."]}), 400
        days = max(7, min(days, 730))
        seed = data.get("seed")
        try:
            seed = int(seed) if seed is not None else 1234
        except (TypeError, ValueError):
            return jsonify({"errors": ["seed must be a number."]}), 400
        sample_data.generate(days=days, seed=seed)
        return jsonify({"generated": True, "days": days})

    if action == "clear":
        sample_data.clear()
        return jsonify({"cleared": True})

    return jsonify({"errors": ["action must be 'generate' or 'clear'."]}), 400


# ----------------------------------------------------------------------
# Restore a JSON backup
# ----------------------------------------------------------------------
@settings_bp.route("/api/settings/restore", methods=["POST"])
def api_restore():
    data = request.get_json(silent=True) or {}
    payload = data.get("backup")
    if payload is None:
        return jsonify({"errors": ["No backup payload provided."]}), 400
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except ValueError:
            return jsonify({"errors": ["Backup is not valid JSON."]}), 400
    if not isinstance(payload, dict) or payload.get("format") != "actionlog-backup":
        return jsonify({"errors": ["Not an ActionLog backup file."]}), 400

    replace = bool(data.get("replace", False))
    mode = data.get("mode", "merge")  # merge | replace
    if mode not in ("merge", "replace"):
        return jsonify({"errors": ["mode must be 'merge' or 'replace'."]}), 400

    habits_created = 0
    records_created = 0
    errors = []

    try:
        if mode == "replace":
            db_session.query(HabitRecord).delete(synchronize_session=False)
            db_session.query(Habit).delete(synchronize_session=False)
            db_session.commit()

        # Categories.
        for cat in payload.get("categories", []) or []:
            name = str(cat.get("name") or "").strip()
            if not name:
                continue
            exists = (
                db_session.query(Category)
                .filter(Category.name.ilike(name))
                .first()
            )
            if not exists:
                db_session.add(Category(name=name))
        db_session.commit()

        for habit_data in payload.get("habits", []) or []:
            name = str(habit_data.get("name") or "").strip()
            if not name:
                errors.append("Skipped a habit without a name.")
                continue

            category = None
            cat_name = str(habit_data.get("category") or "").strip()
            if cat_name:
                category = (
                    db_session.query(Category)
                    .filter(Category.name.ilike(cat_name))
                    .first()
                )
                if category is None:
                    category = Category(name=cat_name)
                    db_session.add(category)
                    db_session.flush()

            created_at = None
            raw_created = habit_data.get("created_at")
            if raw_created:
                try:
                    created_at = datetime.fromisoformat(str(raw_created))
                except ValueError:
                    created_at = None

            habit = Habit(
                name=name[:120],
                description=str(habit_data.get("description") or "")[:2000],
                category_id=category.id if category else None,
                tracking_type=habit_data.get("tracking_type") or "boolean",
                target_value=habit_data.get("target_value"),
                target_unit=str(habit_data.get("target_unit") or "")[:30],
                schedule_type=habit_data.get("schedule_type") or "daily",
                created_at=created_at or datetime.now(),
                is_archived=bool(habit_data.get("is_archived")),
                is_demo=bool(habit_data.get("is_demo")),
            )
            days = habit_data.get("weekdays")
            if isinstance(days, list) and days:
                try:
                    habit.weekday_list = [int(d) for d in days]
                except (TypeError, ValueError):
                    habit.weekday_list = list(range(7))
            db_session.add(habit)
            db_session.flush()
            habits_created += 1

        db_session.commit()

        # Records reference habits by name.
        habit_by_name = {h.name: h for h in db_session.query(Habit).all()}
        for rec in payload.get("records", []) or []:
            habit = habit_by_name.get(str(rec.get("habit") or ""))
            if habit is None:
                continue
            raw_date = rec.get("date")
            if not raw_date:
                continue
            try:
                day = datetime.fromisoformat(str(raw_date)).date()
            except ValueError:
                errors.append(f"Skipped a record with invalid date {raw_date!r}.")
                continue
            status = rec.get("status")
            if status not in ("completed", "not_completed", "skipped"):
                continue

            existing = (
                db_session.query(HabitRecord)
                .filter_by(habit_id=habit.id, date=day)
                .first()
            )
            if existing is not None and mode == "merge":
                continue  # never overwrite existing rows in merge mode

            if existing is None:
                existing = HabitRecord(habit_id=habit.id, date=day)
                db_session.add(existing)
            existing.status = status
            existing.value = rec.get("value")
            existing.target_value = rec.get("target_value")
            existing.notes = str(rec.get("notes") or "")[:1000]
            existing.is_demo = bool(rec.get("is_demo"))
            records_created += 1

        db_session.commit()
    except Exception as exc:  # pragma: no cover - rollback on any failure
        db_session.rollback()
        return jsonify({"errors": [f"Restore failed: {exc}"]}), 400

    return jsonify(
        {
            "restored": True,
            "mode": mode,
            "habits_created": habits_created,
            "records_written": records_created,
            "warnings": errors,
        }
    )


# ----------------------------------------------------------------------
# Danger zone: wipe everything
# ----------------------------------------------------------------------
@settings_bp.route("/api/settings/reset", methods=["POST"])
def api_reset():
    data = request.get_json(silent=True) or {}
    if not data.get("confirm"):
        return jsonify({"errors": ["Reset must be confirmed (confirm: true)."]}), 400

    db_session.query(HabitRecord).delete(synchronize_session=False)
    db_session.query(Habit).delete(synchronize_session=False)
    db_session.commit()
    return jsonify({"reset": True})


@settings_bp.route("/api/settings/categories", methods=["POST"])
def api_quick_category():
    """Create a category from the settings page."""
    data = request.get_json(silent=True) or {}
    try:
        clean = validate_category_payload(data)
    except ValidationError as exc:
        return jsonify({"errors": exc.errors}), 400

    existing = (
        db_session.query(Category).filter(Category.name.ilike(clean["name"])).first()
    )
    if existing:
        return jsonify({"errors": ["That category already exists."]}), 400
    category = Category(name=clean["name"])
    db_session.add(category)
    db_session.commit()
    db_session.refresh(category)
    return jsonify({"category": category.to_dict()}), 201


@settings_bp.route("/api/settings/categories/<int:category_id>", methods=["DELETE"])
def api_quick_category_delete(category_id):
    category = db_session.get(Category, category_id)
    if category is None:
        return jsonify({"errors": ["Category not found."]}), 404
    in_use = db_session.query(Habit).filter_by(category_id=category.id).count()
    if in_use:
        return (
            jsonify({"errors": [f"In use by {in_use} habit(s)."]}),
            400,
        )
    db_session.delete(category)
    db_session.commit()
    return jsonify({"deleted": category_id})
