"""Milestone model — ordered steps inside a goal."""

from datetime import date, datetime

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
)
from sqlalchemy.orm import relationship

from app.core.database import Base

MILESTONE_PRIORITIES = ("low", "medium", "high", "urgent")


class Milestone(Base):
    __tablename__ = "milestones"
    __table_args__ = (
        CheckConstraint(
            "priority in ('low','medium','high','urgent')",
            name="ck_milestone_priority",
        ),
    )

    id = Column(Integer, primary_key=True)
    goal_id = Column(
        Integer, ForeignKey("goals.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title = Column(String(120), nullable=False)
    description = Column(Text, nullable=False, default="")
    deadline = Column(Date, nullable=True)
    is_completed = Column(Boolean, nullable=False, default=False)
    completed_at = Column(DateTime, nullable=True)
    priority = Column(String(10), nullable=False, default="medium")
    # Ordering inside the goal (0-based, dense).
    position = Column(Integer, nullable=False, default=0)
    notes = Column(Text, nullable=False, default="")
    created_at = Column(DateTime, nullable=False, default=datetime.now)
    updated_at = Column(
        DateTime, nullable=False, default=datetime.now, onupdate=datetime.now
    )

    goal = relationship("Goal", back_populates="milestones")

    @property
    def is_overdue(self) -> bool:
        """Derived: deadline passed and the milestone is not completed."""
        if self.deadline is None or self.is_completed:
            return False
        return self.deadline < date.today()

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "goal_id": self.goal_id,
            "title": self.title,
            "description": self.description or "",
            "deadline": self.deadline.isoformat() if self.deadline else None,
            "is_completed": bool(self.is_completed),
            "completed_at": (
                self.completed_at.isoformat() if self.completed_at else None
            ),
            "priority": self.priority,
            "position": self.position,
            "notes": self.notes or "",
            "is_overdue": self.is_overdue,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
