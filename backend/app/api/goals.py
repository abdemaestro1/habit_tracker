"""Goals CRUD + progress (new module)."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Query, Request
from sqlalchemy import select

from app.api.deps import DbSession, api_error
from app.models.goal import Goal, GoalHabit
from app.models.habit import Habit
from app.models.milestone import Milestone
from app.schemas.goals import GoalIn, GoalProgressIn, GoalStatusIn, ReorderIn
from app.services import goal_progress

router = APIRouter(prefix="/api", tags=["goals"])


def _goal_or_404(db: DbSession, goal_id: int) -> Goal:
    goal = db.get(Goal, goal_id)
    if goal is None:
        raise api_error("Goal not found.", 404)
    return goal


@router.get("/goals")
def list_goals(
    db: DbSession,
    include_archived: bool = Query(False),
    status: str | None = Query(None),
):
    stmt = select(Goal)
    if not include_archived:
        stmt = stmt.where(Goal.is_archived.is_(False))
    if status:
        stmt = stmt.where(Goal.status == status)
    goals = list(db.scalars(stmt.order_by(Goal.deadline.is_(None), Goal.deadline)))

    payload = []
    for goal in goals:
        item = goal_progress.attach_progress(db, goal)
        item["habit_ids"] = [
            gh.habit_id
            for gh in db.scalars(
                select(GoalHabit).where(GoalHabit.goal_id == goal.id)
            )
        ]
        payload.append(item)
    return {"goals": payload}


@router.post("/goals", status_code=201)
def create_goal(payload: GoalIn, db: DbSession):
    data = payload.model_dump()  # keep `date` objects for SQLAlchemy
    habit_ids = data.pop("habit_ids", [])

    if data.get("deadline") and data.get("start_date"):
        if _d(data["start_date"]) > _d(data["deadline"]):
            raise api_error("Start date must be on or before the deadline.")

    goal = Goal(**{k: v for k, v in data.items() if k in _GOAL_FIELDS})
    goal.manual_progress = float(data.get("manual_progress") or 0.0)
    db.add(goal)
    db.flush()

    _set_habit_links(db, goal, habit_ids)
    db.commit()
    db.refresh(goal)
    return {"goal": goal_progress.attach_progress(db, goal)}


@router.put("/goals/{goal_id}")
@router.patch("/goals/{goal_id}")
def update_goal(goal_id: int, payload: GoalIn, db: DbSession):
    goal = _goal_or_404(db, goal_id)
    data = payload.model_dump()  # keep `date` objects for SQLAlchemy
    habit_ids = data.pop("habit_ids", None)

    if data.get("deadline") and data.get("start_date"):
        if _d(data["start_date"]) > _d(data["deadline"]):
            raise api_error("Start date must be on or before the deadline.")

    for key, value in data.items():
        if key in _GOAL_FIELDS:
            setattr(goal, key, value)

    if habit_ids is not None:
        _set_habit_links(db, goal, habit_ids)

    # Completing a goal requires all milestones done (spec: never auto-complete).
    if goal.status == "completed" and not _milestones_done(db, goal):
        raise api_error(
            "This goal still has open milestones. Complete them first "
            "(or set the status back)."
        )

    db.commit()
    db.refresh(goal)
    return {"goal": goal_progress.attach_progress(db, goal)}


@router.post("/goals/{goal_id}/status")
def set_goal_status(goal_id: int, payload: GoalStatusIn, db: DbSession):
    """Explicit status change — the only thing that ever completes a goal.

    The card's status pill and the edit modal both land here. Progress alone
    never completes a goal, so `completed` carries the same milestone rule as
    `update_goal`; every other status is a free choice (pause, cancel, …).
    """
    goal = _goal_or_404(db, goal_id)
    if payload.status == "completed" and not _milestones_done(db, goal):
        raise api_error(
            "This goal still has open milestones. Complete them first "
            "(or pick another status)."
        )
    if goal.status != payload.status:
        goal.status = payload.status
        db.commit()
        db.refresh(goal)
    return {"goal": goal_progress.attach_progress(db, goal)}


@router.post("/goals/{goal_id}/progress")
def set_progress(goal_id: int, payload: GoalProgressIn, db: DbSession):
    """Manual progress update (only valid for manual-mode goals)."""
    goal = _goal_or_404(db, goal_id)
    if goal.progress_mode != "manual":
        raise api_error(
            "This goal's progress is computed from linked habits; switch its "
            "progress mode to Manual first."
        )
    goal.manual_progress = payload.progress
    if goal.status == "not_started" and payload.progress > 0:
        goal.status = "in_progress"
    db.commit()
    db.refresh(goal)
    return {"goal": goal_progress.attach_progress(db, goal)}


@router.post("/goals/{goal_id}/archive")
async def archive_goal(goal_id: int, request: Request, db: DbSession):
    goal = _goal_or_404(db, goal_id)
    body = await _json(request)
    archived = body.get("archived")
    goal.is_archived = bool(not goal.is_archived if archived is None else archived)
    db.commit()
    return {"goal": goal_progress.attach_progress(db, goal)}


@router.delete("/goals/{goal_id}")
async def delete_goal(goal_id: int, request: Request, db: DbSession):
    goal = _goal_or_404(db, goal_id)
    body = await _json(request)
    if not body.get("confirm"):
        raise api_error("Deletion must be confirmed (confirm: true).")
    db.delete(goal)  # cascades milestones + goal_habits
    db.commit()
    return {"deleted": goal_id}


@router.get("/goals/{goal_id}/history")
def goal_history(goal_id: int, db: DbSession):
    """Goal history: status/deadline changes + milestone completions.

    Since the schema does not keep an audit log, history is reconstructed
    deterministically from current rows (milestones with completion dates and
    the goal's own timestamps).
    """
    goal = _goal_or_404(db, goal_id)
    events: list[dict] = [
        {
            "at": goal.created_at.isoformat() if goal.created_at else None,
            "kind": "created",
            "text": f"Goal “{goal.title}” created.",
        }
    ]
    milestones = list(
        db.scalars(
            select(Milestone)
            .where(Milestone.goal_id == goal.id)
            .order_by(Milestone.position)
        )
    )
    for m in milestones:
        if m.is_completed and m.completed_at:
            events.append(
                {
                    "at": m.completed_at.isoformat(),
                    "kind": "milestone_completed",
                    "text": f"Milestone “{m.title}” completed.",
                }
            )
    if goal.status == "completed":
        events.append(
            {
                "at": goal.updated_at.isoformat() if goal.updated_at else None,
                "kind": "status",
                "text": "Goal marked as completed.",
            }
        )
    events.sort(key=lambda e: e["at"] or "")
    return {"history": events}


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------
_GOAL_FIELDS = {
    "title",
    "description",
    "category_id",
    "start_date",
    "deadline",
    "priority",
    "progress_mode",
    "manual_progress",
    "target_value",
    "unit",
    "status",
    "notes",
}


def _milestones_done(db: DbSession, goal: Goal) -> bool:
    """True when a goal has no milestones or every milestone is completed."""
    milestones = list(
        db.scalars(select(Milestone).where(Milestone.goal_id == goal.id))
    )
    return all(m.is_completed for m in milestones)


def _set_habit_links(db: DbSession, goal: Goal, habit_ids: list[int]) -> None:
    """Replace the goal's linked habits (single source of auto progress)."""
    wanted = set(int(i) for i in habit_ids)
    if wanted:
        valid = set(
            db.scalars(select(Habit.id).where(Habit.id.in_(wanted)))
        )
        missing = wanted - valid
        if missing:
            raise api_error(f"Unknown habit id(s): {sorted(missing)}.")
    existing = list(
        db.scalars(select(GoalHabit).where(GoalHabit.goal_id == goal.id))
    )
    for link in existing:
        if link.habit_id not in wanted:
            db.delete(link)
    for hid in wanted - {link.habit_id for link in existing}:
        db.add(GoalHabit(goal_id=goal.id, habit_id=hid))
    db.flush()


def _d(value) -> date:
    return value if isinstance(value, date) else date.fromisoformat(str(value))


async def _json(request: Request) -> dict:
    try:
        body = await request.json()
    except Exception:
        body = {}
    return body if isinstance(body, dict) else {}
