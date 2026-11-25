"""Goal model — long/short term goals with milestones and habit links."""

from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.core.database import Base

GOAL_STATUSES = ("not_started", "in_progress", "completed", "paused", "cancelled")

# "overdue" is never stored: it is derived from the deadline on every read,
# so a stale flag can never contradict the actual date.
GOAL_STATUS_LABELS = {
    "not_started": "Not started",
    "in_progress": "In progress",
    "completed": "Completed",
    "paused": "Paused",
    "overdue": "Overdue",
    "cancelled": "Cancelled",
}

PRIORITIES = ("low", "medium", "high", "urgent")
PRIORITY_LABELS = {
    "low": "Low",
    "medium": "Medium",
    "high": "High",
    "urgent": "Urgent",
}

PROGRESS_MODES = ("manual", "auto_habits")
PROGRESS_MODE_LABELS = {
    "manual": "Manual",
    "auto_habits": "Automatic (linked habits)",
}


class Goal(Base):
    __tablename__ = "goals"
    __table_args__ = (
        CheckConstraint(
            "status in ('not_started','in_progress','completed','paused','cancelled')",
            name="ck_goal_status",
        ),
        CheckConstraint(
            "priority in ('low','medium','high','urgent')",
            name="ck_goal_priority",
        ),
        CheckConstraint(
            "progress_mode in ('manual','auto_habits')",
            name="ck_goal_progress_mode",
        ),
    )

    id = Column(Integer, primary_key=True)
    title = Column(String(120), nullable=False, index=True)
    description = Column(Text, nullable=False, default="")
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=True)

    created_at = Column(DateTime, nullable=False, default=datetime.now)
    start_date = Column(Date, nullable=True)
    deadline = Column(Date, nullable=True, index=True)

    priority = Column(String(10), nullable=False, default="medium")
    # manual: progress is stored directly; auto_habits: computed from linked
    # habits (see services/goal_progress.py) so nothing is ever double-counted.
    progress_mode = Column(String(20), nullable=False, default="manual")
    manual_progress = Column(Float, nullable=False, default=0.0)

    target_value = Column(Float, nullable=True)
    unit = Column(String(30), nullable=False, default="")

    status = Column(String(20), nullable=False, default="not_started")
    notes = Column(Text, nullable=False, default="")
    is_archived = Column(Boolean, nullable=False, default=False)

    updated_at = Column(
        DateTime, nullable=False, default=datetime.now, onupdate=datetime.now
    )

    category = relationship("Category")
    milestones = relationship(
        "Milestone",
        back_populates="goal",
        cascade="all, delete-orphan",
        order_by="Milestone.position",
    )
    goal_habits = relationship(
        "GoalHabit",
        back_populates="goal",
        cascade="all, delete-orphan",
    )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @property
    def is_overdue(self) -> bool:
        """Derived: deadline passed and the goal is not finished."""
        if self.deadline is None:
            return False
        if self.status in ("completed", "cancelled"):
            return False
        return self.deadline < date.today()

    @property
    def effective_status(self) -> str:
        """Stored status, upgraded to 'overdue' when the deadline has passed."""
        if self.is_overdue:
            return "overdue"
        return self.status

    @property
    def status_label(self) -> str:
        return GOAL_STATUS_LABELS.get(self.status, self.status)

    @property
    def effective_status_label(self) -> str:
        return GOAL_STATUS_LABELS.get(self.effective_status, self.effective_status)

    @property
    def priority_label(self) -> str:
        return PRIORITY_LABELS.get(self.priority, self.priority)

    def to_dict(self, progress: float | None = None) -> dict:
        """Serialise the goal. `progress` is injected by the progress service
        (it may require the linked habits / records)."""
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description or "",
            "category_id": self.category_id,
            "category": self.category.name if self.category else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "start_date": self.start_date.isoformat() if self.start_date else None,
            "deadline": self.deadline.isoformat() if self.deadline else None,
            "priority": self.priority,
            "priority_label": self.priority_label,
            "progress_mode": self.progress_mode,
            "progress_mode_label": PROGRESS_MODE_LABELS.get(
                self.progress_mode, self.progress_mode
            ),
            "progress": round(progress if progress is not None else self.manual_progress, 2),
            "manual_progress": round(self.manual_progress or 0, 2),
            "target_value": self.target_value,
            "unit": self.unit or "",
            "status": self.status,
            "status_label": self.status_label,
            "effective_status": self.effective_status,
            "effective_status_label": self.effective_status_label,
            "is_overdue": self.is_overdue,
            "notes": self.notes or "",
            "is_archived": bool(self.is_archived),
        }


class GoalHabit(Base):
    """Join table: which habits feed a goal's automatic progress."""

    __tablename__ = "goal_habits"

    goal_id = Column(
        Integer, ForeignKey("goals.id", ondelete="CASCADE"), primary_key=True
    )
    habit_id = Column(
        Integer, ForeignKey("habits.id", ondelete="CASCADE"), primary_key=True
    )

    goal = relationship("Goal", back_populates="goal_habits")
    habit = relationship("Habit")
