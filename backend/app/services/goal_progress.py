"""Goal progress calculation.

Rules (documented, deterministic, testable):

MANUAL mode
    The user sets the progress directly (0-100). It is stored on the goal
    (`manual_progress`) and never modified by the system.

AUTO (linked habits) mode
    progress = 100 * completed_decisions / scheduled_decisions over the
    goal's active window, aggregated across the linked habits.

    * The window is [goal.start_date (or creation date), today] clipped to
      the deadline when one exists and is in the past.
    * Only *scheduled* days count (weekday schedules + creation date).
    * Skipped records count as a recorded decision (they are excluded from
      the completion-rate denominator, exactly like the main statistics
      engine).
    * Not-recorded days are never counted as failures — they simply do not
      contribute to the numerator or the denominator.
    * Each (habit, scheduled day) decision contributes exactly once, so
      linking several habits can never double-count progress.

Milestones are NOT part of the numeric progress: they are a separate
checklist. A goal is never auto-completed — completion requires an explicit
user action once the completion criteria are met (see `completion_criteria`).
"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.goal import Goal, GoalHabit
from app.models.habit import Habit
from app.models.habit_record import STATUS_COMPLETED, HabitRecord
from app.models.milestone import Milestone
from app.services.statistics import scheduled_dates


def _goal_window(goal: Goal, today: date) -> tuple[date, date]:
    start = goal.start_date or (goal.created_at.date() if goal.created_at else today)
    if start > today:
        start = today
    end = today
    if goal.deadline and goal.deadline < today:
        end = goal.deadline
    if end < start:
        end = start
    return start, end


def auto_progress(db: Session, goal: Goal, today: date | None = None) -> float:
    """Compute progress from linked habits (see module docstring)."""
    today = today or date.today()
    habit_ids = list(
        db.scalars(select(GoalHabit.habit_id).where(GoalHabit.goal_id == goal.id))
    )
    if not habit_ids:
        return 0.0

    habits = list(
        db.scalars(
            select(Habit).where(Habit.id.in_(habit_ids), Habit.is_archived.is_(False))
        )
    )
    if not habits:
        return 0.0

    start, end = _goal_window(goal, today)

    completed = 0
    decisions = 0
    for habit in habits:
        days = scheduled_dates(habit, start, end)
        if not days:
            continue
        rows = db.execute(
            select(HabitRecord.date, HabitRecord.status).where(
                HabitRecord.habit_id == habit.id, HabitRecord.date.in_(days)
            )
        ).all()
        statuses = {row[0]: row[1] for row in rows}
        for day in days:
            status = statuses.get(day)
            if status is None:
                continue  # not recorded → never a failure
            decisions += 1
            if status == STATUS_COMPLETED:
                completed += 1

    if decisions == 0:
        return 0.0
    return round(completed / decisions * 100.0, 2)


def compute_progress(db: Session, goal: Goal, today: date | None = None) -> float:
    """Progress percent (0-100) for a goal according to its mode."""
    if goal.progress_mode == "auto_habits":
        return auto_progress(db, goal, today=today)
    value = float(goal.manual_progress or 0.0)
    return max(0.0, min(100.0, round(value, 2)))


def milestone_stats(db: Session, goal_id: int) -> dict:
    milestones = list(
        db.scalars(select(Milestone).where(Milestone.goal_id == goal_id))
    )
    total = len(milestones)
    completed = sum(1 for m in milestones if m.is_completed)
    overdue = sum(1 for m in milestones if m.is_overdue)
    upcoming = sorted(
        (
            m for m in milestones
            if not m.is_completed and m.deadline and m.deadline >= date.today()
        ),
        key=lambda m: m.deadline,
    )
    return {
        "total": total,
        "completed": completed,
        "overdue": overdue,
        "percent": round(completed / total * 100.0, 2) if total else 0.0,
        "next": upcoming[0].to_dict() if upcoming else None,
    }


def completion_criteria(goal: Goal, milestones: list[Milestone]) -> dict:
    """When may the user mark this goal completed?

    The system never flips the status itself — it only reports whether the
    criteria are satisfied.
    """
    milestones_ok = all(m.is_completed for m in milestones) if milestones else True
    return {
        "milestones_completed": milestones_ok,
        "has_milestones": bool(milestones),
        "ready": milestones_ok,
        "note": (
            "All milestones are complete." if milestones_ok
            else "Some milestones are still open."
        ),
    }


def attach_progress(db: Session, goal: Goal, today: date | None = None) -> dict:
    """Full goal payload with computed progress + milestone statistics."""
    progress = compute_progress(db, goal, today=today)
    payload = goal.to_dict(progress=progress)
    payload["milestones"] = milestone_stats(db, goal.id)
    return payload


def goal_dashboard_stats(db: Session, today: date | None = None) -> dict:
    """Aggregates for the Goals dashboard section."""
    today = today or date.today()
    goals = list(db.scalars(select(Goal).where(Goal.is_archived.is_(False))))
    active = [g for g in goals if g.status not in ("completed", "cancelled")]
    completed = [g for g in goals if g.status == "completed"]
    overdue = [g for g in goals if g.is_overdue]

    upcoming = sorted(
        (g for g in active if g.deadline and g.deadline >= today),
        key=lambda g: g.deadline,
    )

    progress_values = [compute_progress(db, g, today=today) for g in active]
    avg = (
        round(sum(progress_values) / len(progress_values), 2)
        if progress_values
        else None
    )

    # Next milestone across all active goals (deadline-ordered).
    next_milestone = None
    for goal in upcoming + [g for g in active if g not in upcoming]:
        stats = milestone_stats(db, goal.id)
        if stats["next"]:
            candidate = stats["next"]
            if next_milestone is None or (
                candidate["deadline"] and
                (next_milestone["deadline"] is None or
                 candidate["deadline"] < next_milestone["deadline"])
            ):
                candidate = dict(candidate, goal_title=goal.title, goal_id=goal.id)
                next_milestone = candidate

    return {
        "active": len(active),
        "completed": len(completed),
        "overdue": len(overdue),
        "paused": sum(1 for g in goals if g.status == "paused"),
        "avg_progress": avg,
        "upcoming_deadlines": [
            {
                "id": g.id,
                "title": g.title,
                "deadline": g.deadline.isoformat(),
                "days_left": (g.deadline - today).days,
                "progress": compute_progress(db, g, today=today),
            }
            for g in upcoming[:8]
        ],
        "next_milestone": next_milestone,
    }
