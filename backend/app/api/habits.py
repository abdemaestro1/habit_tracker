"""Habits CRUD + categories (faithful port of routes/habits.py)."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Query, Request
from sqlalchemy import func, select

from app.api.deps import (
    DbSession,
    active_habits,
    all_habits,
    api_error,
    from_validation,
    habit_or_404,
    load_period,
)
from app.models.category import Category
from app.models.habit import TRACKING_TYPE_LABELS, Habit
from app.models.habit_record import HabitRecord
from app.schemas.habits import CategoryIn, DeleteConfirm, HabitIn, HabitPatch
from app.services.statistics import compute_stats
from app.services.validation import (
    ValidationError,
    validate_category_payload,
    validate_habit_payload,
)

router = APIRouter(prefix="/api", tags=["habits"])


# ----------------------------------------------------------------------
# Habits
# ----------------------------------------------------------------------
@router.get("/habits")
def list_habits(
    db: DbSession,
    include_archived: bool = Query(False),
):
    habits = all_habits(db) if include_archived else active_habits(db)

    today = date.today()
    month_start = today.replace(day=1)
    counts: dict[int, dict] = {}
    if habits:
        ids = [h.id for h in habits]
        rows = db.execute(
            select(HabitRecord.habit_id, HabitRecord.status).where(
                HabitRecord.habit_id.in_(ids),
                HabitRecord.date >= month_start,
                HabitRecord.date <= today,
            )
        ).all()
        for hid, status in rows:
            bucket = counts.setdefault(
                hid,
                {"completed": 0, "half_done": 0, "not_completed": 0, "skipped": 0},
            )
            if status in bucket:
                bucket[status] += 1

    return {
        "habits": [{**h.to_dict(), "month": counts.get(h.id, {})} for h in habits],
        "tracking_type_labels": TRACKING_TYPE_LABELS,
    }


@router.post("/habits", status_code=201)
def create_habit(payload: HabitIn, db: DbSession):
    try:
        clean = validate_habit_payload(payload.model_dump(), db)
    except ValidationError as exc:
        raise from_validation(exc) from exc

    habit = Habit(
        name=clean["name"],
        description=clean["description"],
        category_id=clean["category_id"],
        tracking_type=clean["tracking_type"],
        target_value=clean["target_value"],
        target_unit=clean["target_unit"],
        schedule_type=clean["schedule_type"],
        priority=clean["priority"],
    )
    habit.weekday_list = clean["weekdays"]
    habit.part_list = clean["parts"]
    db.add(habit)
    db.commit()
    db.refresh(habit)
    return {"habit": habit.to_dict()}


@router.put("/habits/{habit_id}")
@router.patch("/habits/{habit_id}")
def update_habit(habit_id: int, payload: HabitPatch, db: DbSession):
    habit = habit_or_404(db, habit_id)
    # Merge with existing values so partial payloads behave predictably
    # (identical semantics to the legacy Flask route).
    data = payload.model_dump(exclude_unset=True)
    merged = {
        "name": data.get("name", habit.name),
        "description": data.get("description", habit.description),
        "category_id": data.get("category_id", habit.category_id),
        "tracking_type": data.get("tracking_type", habit.tracking_type),
        "target_value": data.get("target_value", habit.target_value),
        "target_unit": data.get("target_unit", habit.target_unit),
        "schedule_type": data.get("schedule_type", habit.schedule_type),
        "weekdays": data.get("weekdays", habit.weekday_list),
        "priority": data.get("priority", habit.priority or "medium"),
        "parts": data.get("parts", habit.part_list),
    }
    try:
        clean = validate_habit_payload(merged, db)
    except ValidationError as exc:
        raise from_validation(exc) from exc

    # Changing tracking type invalidates old values: keep records but reset
    # stored values so statistics do not mix units.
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
    habit.priority = clean["priority"]
    habit.part_list = clean["parts"]

    db.commit()
    db.refresh(habit)
    return {"habit": habit.to_dict()}


@router.post("/habits/{habit_id}/archive")
async def archive_habit(habit_id: int, request: Request, db: DbSession):
    habit = habit_or_404(db, habit_id)
    body = await _json(request)
    archived = body.get("archived")
    habit.is_archived = bool(not habit.is_archived if archived is None else archived)
    db.commit()
    return {"habit": habit.to_dict()}


@router.delete("/habits/{habit_id}")
async def delete_habit(habit_id: int, request: Request, db: DbSession):
    habit = habit_or_404(db, habit_id)
    body = await _json(request)
    if not body.get("confirm"):
        raise api_error("Deletion must be confirmed (confirm: true).")
    db.delete(habit)  # cascade removes records
    db.commit()
    return {"deleted": habit_id}


@router.get("/habits/{habit_id}/stats")
def habit_stats(
    habit_id: int,
    db: DbSession,
    period: str | None = Query(None),
    start: str | None = Query(None),
    end: str | None = Query(None),
):
    habit = habit_or_404(db, habit_id)
    resolved = load_period(period or "last_30_days", start, end)
    records = list(
        db.scalars(select(HabitRecord).where(HabitRecord.habit_id == habit.id))
    )
    stats = compute_stats(
        [habit], records, resolved["start"], resolved["end"]
    )
    # Serialise dates as ISO (the legacy Flask route leaked RFC-2822 here).
    return {
        "period": {
            **{k: v for k, v in resolved.items() if k not in ("start", "end")},
            "start": resolved["start"].isoformat(),
            "end": resolved["end"].isoformat(),
        },
        "stats": stats,
    }


# ----------------------------------------------------------------------
# Categories
# ----------------------------------------------------------------------
@router.get("/categories")
def list_categories(db: DbSession):
    categories = db.scalars(select(Category).order_by(Category.name)).all()
    return {"categories": [c.to_dict() for c in categories]}


@router.post("/categories", status_code=201)
def create_category(payload: CategoryIn, db: DbSession):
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


@router.delete("/categories/{category_id}")
def delete_category(category_id: int, db: DbSession):
    category = db.get(Category, category_id)
    if category is None:
        raise api_error("Category not found.", 404)
    in_use = db.scalar(
        select(func.count(Habit.id)).where(Habit.category_id == category.id)
    )
    if in_use:
        raise api_error(f"Category is used by {in_use} habit(s). Reassign them first.")
    db.delete(category)
    db.commit()
    return {"deleted": category_id}


async def _json(request: Request) -> dict:
    try:
        body = await request.json()
    except Exception:
        body = {}
    return body if isinstance(body, dict) else {}
