"""Notification centre routes."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.api.deps import DbSession, api_error
from app.schemas.reminders import MarkReadIn
from app.services import notification_service

router = APIRouter(prefix="/api", tags=["notifications"])


@router.get("/notifications")
def list_notifications(
    db: DbSession,
    unread_only: bool = Query(False),
    limit: int = Query(100, ge=1, le=500),
):
    rows = notification_service.list_notifications(
        db, unread_only=unread_only, limit=limit
    )
    return {
        "notifications": [n.to_dict() for n in rows],
        "unread": notification_service.unread_count(db),
    }


@router.post("/notifications/read")
def mark_read(payload: MarkReadIn, db: DbSession):
    changed = notification_service.mark_read(db, notification_ids=payload.ids)
    return {"marked": changed, "unread": notification_service.unread_count(db)}


@router.post("/notifications/{notification_id}/read")
def mark_one_read(notification_id: int, db: DbSession):
    changed = notification_service.mark_read(db, notification_ids=[notification_id])
    if changed == 0:
        # Already read — not an error, just report it.
        return {"marked": 0, "unread": notification_service.unread_count(db)}
    return {"marked": changed, "unread": notification_service.unread_count(db)}


@router.post("/notifications/{notification_id}/dismiss")
def dismiss(notification_id: int, db: DbSession):
    row = notification_service.dismiss(db, notification_id)
    if row is None:
        raise api_error("Notification not found.", 404)
    return {"notification": row.to_dict()}


@router.delete("/notifications/{notification_id}")
def delete(notification_id: int, db: DbSession):
    if not notification_service.delete_notification(db, notification_id):
        raise api_error("Notification not found.", 404)
    return {"deleted": notification_id}


@router.get("/notifications/deadlines")
def deadlines(db: DbSession):
    """Upcoming + overdue deadline indicators."""
    return notification_service.deadline_indicators(db)
