"""HabitRecord model: one row per habit per day."""

from datetime import datetime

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
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.core.database import Base

STATUS_COMPLETED = "completed"
STATUS_NOT_COMPLETED = "not_completed"
STATUS_SKIPPED = "skipped"

# "not recorded" is not stored: the absence of a row means "not recorded".
VALID_STATUSES = (STATUS_COMPLETED, STATUS_NOT_COMPLETED, STATUS_SKIPPED)

STATUS_LABELS = {
    STATUS_COMPLETED: "Completed",
    STATUS_NOT_COMPLETED: "Not completed",
    STATUS_SKIPPED: "Skipped",
    "not_recorded": "Not recorded",
}


class HabitRecord(Base):
    """A single daily record for a habit.

    There is at most one record per (habit, date). Updating a record keeps the
    same row so history and primary keys stay stable.
    """

    __tablename__ = "habit_records"
    __table_args__ = (
        UniqueConstraint("habit_id", "date", name="uq_record_habit_date"),
        CheckConstraint(
            "status in ('completed','not_completed','skipped')",
            name="ck_record_status",
        ),
    )

    id = Column(Integer, primary_key=True)
    habit_id = Column(
        Integer,
        ForeignKey("habits.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    date = Column(Date, nullable=False, index=True)

    status = Column(String(20), nullable=False, default=STATUS_NOT_COMPLETED)
    # Actual recorded value (minutes, reps, pages ...). Null for boolean habits.
    value = Column(Float, nullable=True)
    # Target at the moment of recording (kept so old records stay meaningful).
    target_value = Column(Float, nullable=True)
    notes = Column(Text, nullable=False, default="")

    created_at = Column(DateTime, nullable=False, default=datetime.now)
    updated_at = Column(
        DateTime, nullable=False, default=datetime.now, onupdate=datetime.now
    )
    # True when created by the sample-data generator.
    is_demo = Column(Boolean, nullable=False, default=False)

    habit = relationship("Habit", back_populates="records")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "habit_id": self.habit_id,
            "date": self.date.isoformat() if self.date else None,
            "status": self.status,
            "value": self.value,
            "target_value": self.target_value,
            "notes": self.notes or "",
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "is_demo": bool(self.is_demo),
        }
