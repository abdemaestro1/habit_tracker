"""In-app notification centre helpers."""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.notification import Notification
from app.models.reminder import Reminder
from app.services import reminder_scheduler


def list_notifications(
    db: Session,
    unread_only: bool = False,
    limit: int = 100,
) -> list[Notification]:
    stmt = select(Notification).order_by(Notification.created_at.desc()).limit(limit)
    if unread_only:
        stmt = stmt.where(Notification.read_at.is_(None))
    return list(db.scalars(stmt))


def unread_count(db: Session) -> int:
    return int(
        db.scalar(
            select(func.count(Notification.id)).where(Notification.read_at.is_(None))
        )
        or 0
    )


def mark_read(db: Session, notification_ids: list[int] | None = None) -> int:
    """Mark given ids (or everything) as read. Returns the number changed."""
    now = datetime.now()
    stmt = select(Notification).where(Notification.read_at.is_(None))
    if notification_ids:
        stmt = stmt.where(Notification.id.in_(notification_ids))
    rows = list(db.scalars(stmt))
    for row in rows:
        row.read_at = now
    db.commit()
    return len(rows)


def dismiss(db: Session, notification_id: int) -> Notification | None:
    row = db.get(Notification, notification_id)
    if row is None:
        return None
    if row.dismissed_at is None:
        row.dismissed_at = datetime.now()
        if row.read_at is None:
            row.read_at = datetime.now()
    db.commit()
    return row


def delete_notification(db: Session, notification_id: int) -> bool:
    row = db.get(Notification, notification_id)
    if row is None:
        return False
    db.delete(row)
    db.commit()
    return True


def deadline_indicators(db: Session, today=None) -> dict:
    """Upcoming + overdue deadline indicators for the topbar/dashboard.

    Sources: goals, milestones and pending one-time reminders with dates.
    """
    from app.models.goal import Goal
    from app.models.milestone import Milestone

    today = today or datetime.now().date()
    horizon = today + timedelta(days=7)

    upcoming: list[dict] = []
    overdue: list[dict] = []

    goals = list(
        db.scalars(select(Goal).where(Goal.is_archived.is_(False)))
    )
    for goal in goals:
        if goal.status in ("completed", "cancelled") or goal.deadline is None:
            continue
        days_left = (goal.deadline - today).days
        entry = {
            "entity_type": "goal",
            "entity_id": goal.id,
            "title": goal.title,
            "date": goal.deadline.isoformat(),
            "days_left": days_left,
        }
        (overdue if days_left < 0 else upcoming).append(entry)

    milestones = list(
        db.scalars(
            select(Milestone)
            .join(Goal, Milestone.goal_id == Goal.id)
            .where(Goal.is_archived.is_(False), Milestone.is_completed.is_(False))
        )
    )
    for ms in milestones:
        if ms.deadline is None:
            continue
        days_left = (ms.deadline - today).days
        entry = {
            "entity_type": "milestone",
            "entity_id": ms.id,
            "title": ms.title,
            "date": ms.deadline.isoformat(),
            "days_left": days_left,
        }
        (overdue if days_left < 0 else upcoming).append(entry)

    upcoming.sort(key=lambda e: e["date"])
    overdue.sort(key=lambda e: e["date"])
    return {
        "upcoming": upcoming[:10],
        "overdue": overdue[:10],
        "upcoming_count": len(upcoming),
        "overdue_count": len(overdue),
        "horizon": horizon.isoformat(),
    }


def tick(db: Session, now: datetime | None = None) -> list[Notification]:
    """Run one scheduler pass: fire due reminders, return new notifications."""
    return reminder_scheduler.process_due(db, now=now)
