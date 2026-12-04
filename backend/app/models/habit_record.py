"""HabitRecord model: one row per habit per day."""

import json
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
STATUS_HALF_DONE = "half_done"
STATUS_NOT_COMPLETED = "not_completed"
STATUS_SKIPPED = "skipped"

# "not recorded" is not stored: the absence of a row means "not recorded".
VALID_STATUSES = (
    STATUS_COMPLETED,
    STATUS_HALF_DONE,
    STATUS_NOT_COMPLETED,
    STATUS_SKIPPED,
)

STATUS_LABELS = {
    STATUS_COMPLETED: "Completed",
    STATUS_HALF_DONE: "Half done",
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
            "status in ('completed','half_done','not_completed','skipped')",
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
    # Actual recorded value (minutes, reps, pages ...). Null for boolean habits
    # except "half_done", where it stores the achieved percentage (0-100).
    value = Column(Float, nullable=True)
    # Target at the moment of recording (kept so old records stay meaningful).
    target_value = Column(Float, nullable=True)
    # For partitioned habits: which parts were completed that day (JSON list).
    parts_done = Column(Text, nullable=False, default="")
    notes = Column(Text, nullable=False, default="")

    created_at = Column(DateTime, nullable=False, default=datetime.now)
    updated_at = Column(
        DateTime, nullable=False, default=datetime.now, onupdate=datetime.now
    )
    # True when created by the sample-data generator.
    is_demo = Column(Boolean, nullable=False, default=False)

    habit = relationship("Habit", back_populates="records")

    @property
    def parts_done_list(self) -> list[str]:
        """Names of the habit parts completed on this day (JSON list)."""
        raw = (self.parts_done or "").strip()
        if not raw:
            return []
        try:
            data = json.loads(raw)
        except (TypeError, ValueError):
            return []
        if not isinstance(data, list):
            return []
        return [str(p).strip() for p in data if str(p).strip()]

    @parts_done_list.setter
    def parts_done_list(self, value) -> None:
        names = []
        for item in value or []:
            name = str(item).strip()
            if name and name not in names:
                names.append(name)
        self.parts_done = json.dumps(names, ensure_ascii=False)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "habit_id": self.habit_id,
            "date": self.date.isoformat() if self.date else None,
            "status": self.status,
            "value": self.value,
            "target_value": self.target_value,
            "parts_done": self.parts_done_list,
            "notes": self.notes or "",
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "is_demo": bool(self.is_demo),
        }
