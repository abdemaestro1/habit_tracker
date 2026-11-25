"""Model registry.

Importing this package registers every model on Base.metadata and exposes
the default categories used by the bootstrap seeder.
"""

from app.core.database import Base  # noqa: F401  (re-export)
from app.models.category import Category
from app.models.goal import Goal, GoalHabit
from app.models.habit import Habit
from app.models.habit_record import HabitRecord
from app.models.milestone import Milestone
from app.models.notification import Notification
from app.models.reminder import Reminder, ReminderEvent

DEFAULT_CATEGORIES = [
    "Education",
    "Programming",
    "Mathematics",
    "Technology",
    "Personal Development",
    "Physical Activity",
    "Other",
]

__all__ = [
    "Base",
    "Category",
    "Goal",
    "GoalHabit",
    "Habit",
    "HabitRecord",
    "Milestone",
    "Notification",
    "Reminder",
    "ReminderEvent",
    "DEFAULT_CATEGORIES",
]
