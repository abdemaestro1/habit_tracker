"""Habit model (faithful port of the legacy Flask application)."""

import json
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.core.database import Base

TRACKING_TYPES = ("boolean", "duration", "count", "quantity")

TRACKING_TYPE_LABELS = {
    "boolean": "Yes / No",
    "duration": "Duration (minutes)",
    "count": "Count",
    "quantity": "Quantity",
}

SCHEDULE_TYPES = ("daily", "weekly")

WEEKDAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

# Priority (mirrors goals/milestones so the whole app uses one scale).
PRIORITY_TYPES = ("low", "medium", "high", "urgent")
PRIORITY_LABELS = {
    "low": "Low",
    "medium": "Medium",
    "high": "High",
    "urgent": "Urgent",
}

# Habit partitions: one habit split into parts (e.g. Prayer → Fajr, Dohr,
# Asr, Maghrib, Isha). Stored as a JSON array of names in a text column.
MAX_PARTS = 30
MAX_PART_LENGTH = 40


class Habit(Base):
    """A tracked behaviour."""

    __tablename__ = "habits"
    __table_args__ = (
        CheckConstraint(
            "tracking_type in ('boolean','duration','count','quantity')",
            name="ck_habit_tracking_type",
        ),
        CheckConstraint(
            "schedule_type in ('daily','weekly')",
            name="ck_habit_schedule_type",
        ),
        CheckConstraint(
            "priority in ('low','medium','high','urgent')",
            name="ck_habit_priority",
        ),
    )

    id = Column(Integer, primary_key=True)
    name = Column(String(120), nullable=False, index=True)
    description = Column(Text, nullable=False, default="")
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=True)

    tracking_type = Column(String(20), nullable=False, default="boolean")
    target_value = Column(Float, nullable=True)
    target_unit = Column(String(30), nullable=False, default="")

    # daily = every day, weekly = only the selected weekdays (Monday = 0).
    schedule_type = Column(String(20), nullable=False, default="daily")
    weekdays = Column(String(64), nullable=False, default="0,1,2,3,4,5,6")

    # How important the habit is (low / medium / high / urgent).
    priority = Column(String(10), nullable=False, default="medium")
    # Optional partitions, stored as a JSON array of names ('' or '[]' = none).
    parts = Column(Text, nullable=False, default="")

    created_at = Column(DateTime, nullable=False, default=datetime.now)
    is_archived = Column(Boolean, nullable=False, default=False)
    # True when the habit was created by the sample-data generator.
    is_demo = Column(Boolean, nullable=False, default=False)

    category = relationship("Category", back_populates="habits")
    records = relationship(
        "HabitRecord",
        back_populates="habit",
        cascade="all, delete-orphan",
    )

    # ------------------------------------------------------------------
    # Helpers (identical semantics to the legacy app)
    # ------------------------------------------------------------------
    @property
    def created_date(self) -> date:
        """Creation date (a `datetime.date`, local time)."""
        return (self.created_at or datetime.now()).date()

    @property
    def weekday_list(self) -> list[int]:
        """Sorted list of weekday numbers (Monday = 0) this habit runs on."""
        if self.schedule_type == "daily" or not self.weekdays:
            return list(range(7))
        days = []
        for part in str(self.weekdays).split(","):
            part = part.strip()
            if part.isdigit() and 0 <= int(part) <= 6:
                days.append(int(part))
        return sorted(set(days))

    @weekday_list.setter
    def weekday_list(self, value) -> None:
        days = sorted({int(v) for v in value if 0 <= int(v) <= 6})
        self.weekdays = ",".join(str(d) for d in days)

    @property
    def weekday_set(self) -> set[int]:
        return set(self.weekday_list)

    @property
    def part_list(self) -> list[str]:
        """Partition names in order (empty list when the habit has none)."""
        raw = (self.parts or "").strip()
        if not raw:
            return []
        try:
            data = json.loads(raw)
        except (TypeError, ValueError):  # corrupt payload → no parts
            return []
        if not isinstance(data, list):
            return []
        out = []
        for item in data:
            name = str(item).strip()
            if name and name not in out:
                out.append(name)
        return out

    @part_list.setter
    def part_list(self, value) -> None:
        parts = []
        for item in value or []:
            name = str(item).strip()
            if name and name not in parts:
                parts.append(name)
        self.parts = json.dumps(parts, ensure_ascii=False)

    @property
    def priority_label(self) -> str:
        return PRIORITY_LABELS.get(self.priority or "medium", self.priority)

    def is_scheduled_on(self, day) -> bool:
        """True when the habit is expected to run on `day`."""
        if not isinstance(day, date):
            day = date.fromisoformat(str(day))
        if day < self.created_date:
            return False
        return day.weekday() in self.weekday_set

    @property
    def category_name(self) -> str:
        if self.category is not None:
            return self.category.name
        return "Other"

    @property
    def schedule_label(self) -> str:
        if self.schedule_type == "daily":
            return "Every day"
        labels = [WEEKDAY_LABELS[i] for i in self.weekday_list]
        return ", ".join(labels) if labels else "Never"

    @property
    def target_label(self) -> str:
        if self.tracking_type == "boolean" or self.target_value in (None, 0):
            return ""
        unit = self.target_unit or ""
        return f"{self.target_value:g} {unit}".strip()

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description or "",
            "category_id": self.category_id,
            "category": self.category_name,
            "tracking_type": self.tracking_type,
            "tracking_type_label": TRACKING_TYPE_LABELS.get(
                self.tracking_type, self.tracking_type
            ),
            "target_value": self.target_value,
            "target_unit": self.target_unit or "",
            "schedule_type": self.schedule_type,
            "weekdays": self.weekday_list,
            "schedule_label": self.schedule_label,
            "target_label": self.target_label,
            "priority": self.priority or "medium",
            "priority_label": self.priority_label,
            "parts": self.part_list,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "is_archived": bool(self.is_archived),
            "is_demo": bool(self.is_demo),
        }
