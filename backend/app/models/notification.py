"""Notification model — the persistent in-app notification centre."""

from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.core.database import Base

NOTIFICATION_TYPES = ("reminder", "deadline", "system")


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True)
    type = Column(String(20), nullable=False, default="system")
    title = Column(String(200), nullable=False)
    body = Column(Text, nullable=False, default="")

    entity_type = Column(String(20), nullable=True)
    entity_id = Column(Integer, nullable=True)

    reminder_id = Column(
        Integer, ForeignKey("reminders.id", ondelete="SET NULL"), nullable=True
    )
    # Unique key such as "reminder:12@2026-11-25T09:00" — makes notification
    # creation idempotent even if the scheduler races.
    dedupe_key = Column(String(200), nullable=True, unique=True)

    created_at = Column(DateTime, nullable=False, default=datetime.now, index=True)
    read_at = Column(DateTime, nullable=True)
    dismissed_at = Column(DateTime, nullable=True)

    reminder = relationship("Reminder")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "type": self.type,
            "title": self.title,
            "body": self.body or "",
            "entity_type": self.entity_type,
            "entity_id": self.entity_id,
            "reminder_id": self.reminder_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "read_at": self.read_at.isoformat() if self.read_at else None,
            "dismissed_at": (
                self.dismissed_at.isoformat() if self.dismissed_at else None
            ),
            "is_read": self.read_at is not None,
        }
