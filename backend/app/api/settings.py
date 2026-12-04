"""Settings routes: status, backup/restore, sample data, reset.

Faithful port of routes/settings.py.
"""

from __future__ import annotations

import json
from datetime import datetime

from fastapi import APIRouter, Request
from sqlalchemy import func, select

from app.api.deps import DbSession, api_error, from_validation
from app.models.category import Category
from app.models.habit import Habit
from app.models.habit_record import VALID_STATUSES, HabitRecord
from app.schemas.habits import CategoryIn, DeleteConfirm
from app.services import sample_data
from app.services.validation import ValidationError, validate_category_payload

router = APIRouter(prefix="/api", tags=["settings"])


@router.get("/settings/status")
def api_status(db: DbSession):
    return {
        "habits": db.scalar(select(func.count(Habit.id))) or 0,
        "records": db.scalar(select(func.count(HabitRecord.id))) or 0,
        "categories": db.scalar(select(func.count(Category.id))) or 0,
        "archived": db.scalar(
            select(func.count(Habit.id)).where(Habit.is_archived.is_(True))
        )
        or 0,
        "demo": sample_data.has_demo_data(db),
    }


# ----------------------------------------------------------------------
# Sample (demonstration) data
# ----------------------------------------------------------------------
@router.post("/settings/sample-data")
async def api_sample_data(request: Request, db: DbSession):
    body = await _json(request)
    action = body.get("action")

    if action == "generate":
        try:
            days = int(body.get("days", 90))
        except (TypeError, ValueError):
            raise api_error("days must be a number.") from None
        days = max(7, min(days, 730))
        seed = body.get("seed")
        try:
            seed = int(seed) if seed is not None else 1234
        except (TypeError, ValueError):
            raise api_error("seed must be a number.") from None
        sample_data.generate(db, days=days, seed=seed)
        return {"generated": True, "days": days}

    if action == "clear":
        sample_data.clear(db)
        return {"cleared": True}

    raise api_error("action must be 'generate' or 'clear'.")


# ----------------------------------------------------------------------
# Restore a JSON backup
# ----------------------------------------------------------------------
@router.post("/settings/restore")
async def api_restore(request: Request, db: DbSession):
    body = await _json(request)
    payload = body.get("backup")
    if payload is None:
        raise api_error("No backup payload provided.")
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except ValueError:
            raise api_error("Backup is not valid JSON.") from None
    if not isinstance(payload, dict) or payload.get("format") != "actionlog-backup":
        raise api_error("Not an ActionLog backup file.")

    mode = body.get("mode", "merge")  # merge | replace
    if mode not in ("merge", "replace"):
        raise api_error("mode must be 'merge' or 'replace'.")

    habits_created = 0
    records_created = 0
    warnings: list[str] = []

    try:
        if mode == "replace":
            for record in list(db.scalars(select(HabitRecord))):
                db.delete(record)
            for habit in list(db.scalars(select(Habit))):
                db.delete(habit)
            db.commit()

        # Categories.
        for cat in payload.get("categories", []) or []:
            name = str(cat.get("name") or "").strip()
            if not name:
                continue
            exists = db.scalar(
                select(Category).where(func.lower(Category.name) == name.lower())
            )
            if not exists:
                db.add(Category(name=name))
        db.commit()

        for habit_data in payload.get("habits", []) or []:
            name = str(habit_data.get("name") or "").strip()
            if not name:
                warnings.append("Skipped a habit without a name.")
                continue

            category = None
            cat_name = str(habit_data.get("category") or "").strip()
            if cat_name:
                category = db.scalar(
                    select(Category).where(
                        func.lower(Category.name) == cat_name.lower()
                    )
                )
                if category is None:
                    category = Category(name=cat_name)
                    db.add(category)
                    db.flush()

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
                priority=str(habit_data.get("priority") or "medium").lower(),
                created_at=created_at or datetime.now(),
                is_archived=bool(habit_data.get("is_archived")),
                is_demo=bool(habit_data.get("is_demo")),
            )
            if habit.priority not in ("low", "medium", "high", "urgent"):
                habit.priority = "medium"
            parts = habit_data.get("parts")
            if isinstance(parts, list):
                habit.part_list = parts
            days = habit_data.get("weekdays")
            if isinstance(days, list) and days:
                try:
                    habit.weekday_list = [int(d) for d in days]
                except (TypeError, ValueError):
                    habit.weekday_list = list(range(7))
            db.add(habit)
            db.flush()
            habits_created += 1

        db.commit()

        # Records reference habits by name.
        habits = list(db.scalars(select(Habit)))
        habit_by_name = {h.name: h for h in habits}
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
                warnings.append(f"Skipped a record with invalid date {raw_date!r}.")
                continue
            status = rec.get("status")
            if status not in VALID_STATUSES:
                continue

            existing = db.scalar(
                select(HabitRecord).where(
                    HabitRecord.habit_id == habit.id, HabitRecord.date == day
                )
            )
            if existing is not None and mode == "merge":
                continue  # never overwrite existing rows in merge mode

            if existing is None:
                existing = HabitRecord(habit_id=habit.id, date=day)
                db.add(existing)
            existing.status = status
            existing.value = rec.get("value")
            existing.target_value = rec.get("target_value")
            parts_done = rec.get("parts_done")
            if isinstance(parts_done, list):
                existing.parts_done_list = parts_done
            existing.notes = str(rec.get("notes") or "")[:1000]
            existing.is_demo = bool(rec.get("is_demo"))
            records_created += 1

        db.commit()
    except Exception as exc:  # pragma: no cover - rollback on any failure
        db.rollback()
        raise api_error(f"Restore failed: {exc}") from exc

    return {
        "restored": True,
        "mode": mode,
        "habits_created": habits_created,
        "records_written": records_created,
        "warnings": warnings,
    }


# ----------------------------------------------------------------------
# Danger zone: wipe everything
# ----------------------------------------------------------------------
@router.post("/settings/reset")
async def api_reset(request: Request, db: DbSession):
    body = await _json(request)
    if not body.get("confirm"):
        raise api_error("Reset must be confirmed (confirm: true).")

    for record in list(db.scalars(select(HabitRecord))):
        db.delete(record)
    for habit in list(db.scalars(select(Habit))):
        db.delete(habit)
    db.commit()
    return {"reset": True}


@router.post("/settings/categories")
def api_quick_category(payload: CategoryIn, db: DbSession):
    """Create a category from the settings page."""
    try:
        clean = validate_category_payload(payload.model_dump())
    except ValidationError as exc:
        raise from_validation(exc) from exc

    existing = db.scalar(
        select(Category).where(func.lower(Category.name) == clean["name"].lower())
    )
    if existing:
        raise api_error("That category already exists.")
    category = Category(name=clean["name"])
    db.add(category)
    db.commit()
    db.refresh(category)
    return {"category": category.to_dict()}


@router.delete("/settings/categories/{category_id}")
def api_quick_category_delete(category_id: int, db: DbSession):
    category = db.get(Category, category_id)
    if category is None:
        raise api_error("Category not found.", 404)
    in_use = db.scalar(
        select(func.count(Habit.id)).where(Habit.category_id == category.id)
    )
    if in_use:
        raise api_error(f"In use by {in_use} habit(s).")
    db.delete(category)
    db.commit()
    return {"deleted": category_id}


async def _json(request: Request) -> dict:
    try:
        body = await request.json()
    except Exception:
        body = {}
    return body if isinstance(body, dict) else {}
