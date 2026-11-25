"""Reminder + ReminderEvent models.

Reminder      — the definition (what should remind me, when, how often).
ReminderEvent — one row per *firing*; the UNIQUE(reminder_id, scheduled_for)
                constraint is the hard guarantee against duplicate
                notifications, independent of scheduler state.
"""

from datetime import date, datetime, time

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.core.database import Base

REMINDER_ENTITY_TYPES = ("habit", "goal", "milestone", "task", "deadline")
REMINDER_TYPES = ("once", "daily", "weekly", "monthly", "before_deadline")
REMINDER_STATUSES = ("pending", "dismissed", "completed", "cancelled")

REMINDER_TYPE_LABELS = {
    "once": "One-time",
    "daily": "Every day",
    "weekly": "Every week",
    "monthly": "Every month",
    "before_deadline": "Before a deadline",
}


class Reminder(Base):
    __tablename__ = "reminders"
    __table_args__ = (
        CheckConstraint(
            "entity_type in ('habit','goal','milestone','task','deadline')",
            name="ck_reminder_entity_type",
        ),
        CheckConstraint(
            "reminder_type in ('once','daily','weekly','monthly','before_deadline')",
            name="ck_reminder_type",
        ),
        CheckConstraint(
            "status in ('pending','dismissed','completed','cancelled')",
            name="ck_reminder_status",
        ),
    )

    id = Column(Integer, primary_key=True)
    title = Column(String(120), nullable=False)
    description = Column(Text, nullable=False, default="")

    # Polymorphic link (habit / goal / milestone) — nullable for plain tasks.
    entity_type = Column(String(20), nullable=True)
    entity_id = Column(Integer, nullable=True)

    # When it fires:
    #   once           -> remind_date + remind_time
    #   daily          -> remind_time (every day)
    #   weekly         -> remind_time + weekday (stored in repeat_weekday)
    #   monthly        -> remind_time + day of month (stored in repeat_day)
    #   before_deadline-> lead_days before the linked entity's deadline
    reminder_type = Column(String(20), nullable=False, default="once")
    remind_date = Column(Date, nullable=True)
    remind_time = Column(Time, nullable=True, default=time(9, 0))
    repeat_weekday = Column(Integer, nullable=True)  # 0 = Monday .. 6 = Sunday
    repeat_day = Column(Integer, nullable=True)  # 1..31 day of month
    lead_days = Column(Integer, nullable=False, default=1)
    # Optional end of recurrence.
    repeat_until = Column(Date, nullable=True)

    status = Column(String(20), nullable=False, default="pending")
    is_enabled = Column(Boolean, nullable=False, default=True)
    # When the user hit "snooze": the occurrence fires again at this moment.
    snooze_until = Column(DateTime, nullable=True)

    created_at = Column(DateTime, nullable=False, default=datetime.now)
    updated_at = Column(
        DateTime, nullable=False, default=datetime.now, onupdate=datetime.now
    )

    events = relationship(
        "ReminderEvent",
        back_populates="reminder",
        cascade="all, delete-orphan",
    )

    @property
    def type_label(self) -> str:
        return REMINDER_TYPE_LABELS.get(self.reminder_type, self.reminder_type)

    @property
    def is_overdue(self) -> bool:
        if self.status != "pending":
            return False
        if self.reminder_type == "once" and self.remind_date:
            return self.remind_date < date.today()
        return False

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description or "",
            "entity_type": self.entity_type,
            "entity_id": self.entity_id,
            "reminder_type": self.reminder_type,
            "reminder_type_label": self.type_label,
            "remind_date": self.remind_date.isoformat() if self.remind_date else None,
            "remind_time": self.remind_time.isoformat() if self.remind_time else None,
            "repeat_weekday": self.repeat_weekday,
            "repeat_day": self.repeat_day,
            "lead_days": self.lead_days,
            "repeat_until": (
                self.repeat_until.isoformat() if self.repeat_until else None
            ),
            "status": self.status,
            "is_enabled": bool(self.is_enabled),
            "snooze_until": (
                self.snooze_until.isoformat() if self.snooze_until else None
            ),
            "is_overdue": self.is_overdue,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class ReminderEvent(Base):
    """One row per scheduled firing — the deduplication record."""

    __tablename__ = "reminder_events"
    __table_args__ = (
        UniqueConstraint("reminder_id", "scheduled_for", name="uq_reminder_event"),
    )

    id = Column(Integer, primary_key=True)
    reminder_id = Column(
        Integer, ForeignKey("reminders.id", ondelete="CASCADE"), nullable=False
    )
    # The exact occurrence this event represents (local naive datetime).
    scheduled_for = Column(DateTime, nullable=False)
    fired_at = Column(DateTime, nullable=False, default=datetime.now)
    # Set when the occurrence was snoozed instead of delivered immediately.
    delivered_at = Column(DateTime, nullable=True)

    reminder = relationship("Reminder", back_populates="events")
