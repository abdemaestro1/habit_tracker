"""Milestone routes (nested under goals)."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.api.deps import DbSession, api_error
from app.models.goal import Goal
from app.models.milestone import Milestone
from app.schemas.goals import MilestoneIn, MilestonePatch, ReorderIn

router = APIRouter(prefix="/api", tags=["milestones"])


def _goal_or_404(db: DbSession, goal_id: int) -> Goal:
    goal = db.get(Goal, goal_id)
    if goal is None:
        raise api_error("Goal not found.", 404)
    return goal


def _ms_or_404(db: DbSession, goal_id: int, ms_id: int) -> Milestone:
    ms = db.get(Milestone, ms_id)
    if ms is None or ms.goal_id != goal_id:
        raise api_error("Milestone not found.", 404)
    return ms


@router.get("/goals/{goal_id}/milestones")
def list_milestones(goal_id: int, db: DbSession):
    _goal_or_404(db, goal_id)
    milestones = list(
        db.scalars(
            select(Milestone)
            .where(Milestone.goal_id == goal_id)
            .order_by(Milestone.position, Milestone.id)
        )
    )
    return {"milestones": [m.to_dict() for m in milestones]}


@router.post("/goals/{goal_id}/milestones", status_code=201)
def create_milestone(goal_id: int, payload: MilestoneIn, db: DbSession):
    _goal_or_404(db, goal_id)
    data = payload.model_dump()
    # NOTE: `or -1` would be wrong — max(position) == 0 is falsy but valid.
    # coalesce() already guarantees a non-None result here.
    next_pos = (
        db.scalar(
            select(func.coalesce(func.max(Milestone.position), -1)).where(
                Milestone.goal_id == goal_id
            )
        )
        + 1
    )
    ms = Milestone(goal_id=goal_id, position=next_pos, **data)
    db.add(ms)
    db.commit()
    db.refresh(ms)
    return {"milestone": ms.to_dict()}


@router.patch("/goals/{goal_id}/milestones/{ms_id}")
def update_milestone(
    goal_id: int, ms_id: int, payload: MilestonePatch, db: DbSession
):
    ms = _ms_or_404(db, goal_id, ms_id)
    data = payload.model_dump(exclude_unset=True)

    # Completion handling.
    if "is_completed" in data:
        completed = bool(data.pop("is_completed"))
        if completed and not ms.is_completed:
            ms.completed_at = datetime.now()
        elif not completed and ms.is_completed:
            ms.completed_at = None
        ms.is_completed = completed

    if "deadline" in data and data["deadline"] is not None:
        ms.deadline = data["deadline"]

    for key in ("title", "description", "priority", "notes", "position"):
        if key in data and data[key] is not None:
            setattr(ms, key, data[key])

    db.commit()
    db.refresh(ms)
    return {"milestone": ms.to_dict()}


@router.post("/goals/{goal_id}/milestones/{ms_id}/complete")
def complete_milestone(goal_id: int, ms_id: int, db: DbSession):
    """Toggle-style completion endpoint (used by the UI checkbox)."""
    ms = _ms_or_404(db, goal_id, ms_id)
    ms.is_completed = not ms.is_completed
    ms.completed_at = datetime.now() if ms.is_completed else None
    db.commit()
    db.refresh(ms)
    return {"milestone": ms.to_dict()}


@router.delete("/goals/{goal_id}/milestones/{ms_id}")
def delete_milestone(goal_id: int, ms_id: int, db: DbSession):
    ms = _ms_or_404(db, goal_id, ms_id)
    db.delete(ms)
    db.commit()
    return {"deleted": ms_id}


@router.post("/goals/{goal_id}/milestones/reorder")
def reorder_milestones(goal_id: int, payload: ReorderIn, db: DbSession):
    """Set an explicit order (dense positions 0..n-1)."""
    _goal_or_404(db, goal_id)
    ids = payload.ordered_ids
    milestones = list(
        db.scalars(select(Milestone).where(Milestone.goal_id == goal_id))
    )
    known = {m.id for m in milestones}
    if set(ids) != known:
        raise api_error(
            "ordered_ids must contain exactly the milestone ids of this goal."
        )
    by_id = {m.id: m for m in milestones}
    for position, ms_id in enumerate(ids):
        by_id[ms_id].position = position
    db.commit()
    return {"milestones": [by_id[i].to_dict() for i in ids]}
