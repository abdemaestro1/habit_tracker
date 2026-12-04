"""Input validation shared by all routes.

Ported from the legacy `services/validation.py`; the only change is that the
database session is passed in explicitly instead of using a global.
"""

from __future__ import annotations

from datetime import date, datetime

from app.models.habit import (
    MAX_PART_LENGTH,
    MAX_PARTS,
    PRIORITY_TYPES,
    SCHEDULE_TYPES,
    TRACKING_TYPES,
)
from app.models.habit_record import (
    STATUS_COMPLETED,
    STATUS_HALF_DONE,
    STATUS_NOT_COMPLETED,
    STATUS_SKIPPED,
    VALID_STATUSES,
)
from app.services.date_utils import PeriodError, parse_date

MAX_NAME_LENGTH = 120
MAX_DESCRIPTION_LENGTH = 2000
MAX_NOTES_LENGTH = 1000
MAX_UNIT_LENGTH = 30


class ValidationError(ValueError):
    """Raised when user input is invalid. Carries a list of messages."""

    def __init__(self, errors):
        if isinstance(errors, str):
            errors = [errors]
        self.errors = list(errors)
        super().__init__(" ".join(self.errors))


def _as_float(value, field, errors, required=False, minimum=None, allow_none=True):
    if value in (None, ""):
        if required:
            errors.append(f"{field} is required.")
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        errors.append(f"{field} must be a number.")
        return None
    if minimum is not None and number < minimum:
        errors.append(f"{field} must be at least {minimum:g}.")
        return None
    if number != number or number in (float("inf"), float("-inf")):
        errors.append(f"{field} must be a finite number.")
        return None
    return number


def _clean_parts(raw, errors):
    """Normalise a habit's partition list: strip, drop empties, dedupe."""
    if raw in (None, "", []):
        return []
    if isinstance(raw, str):
        raw = [p for p in raw.split(",")]
    if not isinstance(raw, (list, tuple)):
        errors.append("Parts must be a list of names.")
        return []
    parts: list[str] = []
    seen: set[str] = set()
    for item in raw:
        name = str(item).strip()
        if not name:
            continue
        if len(name) > MAX_PART_LENGTH:
            errors.append(
                f"Each part must be {MAX_PART_LENGTH} characters or fewer "
                f"({name[:20]}…)."
            )
            continue
        key = name.lower()
        if key in seen:  # keep the first spelling, ignore duplicates
            continue
        seen.add(key)
        parts.append(name)
    if len(parts) > MAX_PARTS:
        errors.append(f"A habit can have at most {MAX_PARTS} parts.")
        parts = parts[:MAX_PARTS]
    return parts


def validate_habit_payload(data, db, existing=None):
    """Validate and normalise a habit create/update payload.

    Returns a clean dict; raises ValidationError with all problems found.
    """
    if not isinstance(data, dict):
        raise ValidationError("Invalid payload.")

    errors = []
    clean = {}

    name = str(data.get("name") or "").strip()
    if not name:
        errors.append("Habit name is required.")
    elif len(name) > MAX_NAME_LENGTH:
        errors.append(f"Name must be {MAX_NAME_LENGTH} characters or fewer.")
    clean["name"] = name

    description = str(data.get("description") or "").strip()
    if len(description) > MAX_DESCRIPTION_LENGTH:
        errors.append(
            f"Description must be {MAX_DESCRIPTION_LENGTH} characters or fewer."
        )
    clean["description"] = description

    tracking_type = str(data.get("tracking_type") or "boolean").strip()
    if tracking_type not in TRACKING_TYPES:
        errors.append(f"Unknown tracking type: {tracking_type!r}.")
    clean["tracking_type"] = tracking_type

    # Target value / unit.
    needs_target = tracking_type in ("duration", "count", "quantity")
    target = _as_float(
        data.get("target_value"),
        "Target value",
        errors,
        required=needs_target,
    )
    if target is not None and needs_target and target <= 0:
        errors.append("Target value must be greater than zero.")
        target = None
    clean["target_value"] = target

    unit = str(data.get("target_unit") or "").strip()
    if tracking_type == "duration" and not unit:
        unit = "minutes"
    if tracking_type == "quantity" and not unit:
        errors.append("A unit is required for quantity habits (e.g. pages, km).")
    if len(unit) > MAX_UNIT_LENGTH:
        errors.append(f"Unit must be {MAX_UNIT_LENGTH} characters or fewer.")
    clean["target_unit"] = unit
    if tracking_type == "boolean":
        clean["target_value"] = None
        clean["target_unit"] = ""

    # Category.
    category_id = data.get("category_id")
    if category_id in (None, "", 0, "0"):
        clean["category_id"] = None
    else:
        try:
            clean["category_id"] = int(category_id)
        except (TypeError, ValueError):
            errors.append("Invalid category.")
            clean["category_id"] = None

    # Priority.
    priority = str(data.get("priority") or "medium").strip().lower()
    if priority not in PRIORITY_TYPES:
        errors.append(f"Unknown priority: {priority!r}.")
        priority = "medium"
    clean["priority"] = priority

    # Partitions (optional sub-steps, e.g. Prayer → Fajr, Dohr, ...).
    clean["parts"] = _clean_parts(data.get("parts"), errors)

    # Schedule.
    schedule_type = str(data.get("schedule_type") or "daily").strip()
    if schedule_type not in SCHEDULE_TYPES:
        errors.append(f"Unknown schedule type: {schedule_type!r}.")
    clean["schedule_type"] = schedule_type

    raw_weekdays = data.get("weekdays")
    if schedule_type == "weekly":
        if isinstance(raw_weekdays, str):
            raw_weekdays = [p for p in raw_weekdays.split(",") if p.strip() != ""]
        if not isinstance(raw_weekdays, (list, tuple)):
            raw_weekdays = []
        days = []
        bad = False
        for item in raw_weekdays:
            try:
                day = int(item)
            except (TypeError, ValueError):
                bad = True
                continue
            if 0 <= day <= 6:
                days.append(day)
            else:
                bad = True
        if bad:
            errors.append(
                "Weekdays must be numbers between 0 (Monday) and 6 (Sunday)."
            )
        days = sorted(set(days))
        if not days:
            errors.append("Select at least one weekday for a weekly habit.")
        clean["weekdays"] = days
    else:
        clean["weekdays"] = list(range(7))

    if errors:
        raise ValidationError(errors)

    # Validate the category exists (or leave uncategorised).
    if clean["category_id"] is not None:
        from app.models.category import Category

        if db.get(Category, clean["category_id"]) is None:
            raise ValidationError("The selected category does not exist.")

    return clean


def validate_record_payload(data, habit, max_note_length=MAX_NOTES_LENGTH):
    """Validate a habit record payload against its habit definition.

    Value rules follow the status semantics:

    * ``completed``  — "Done" means the *whole* habit was done: the stored
      value is the target (boolean habits store 100%, or the share of
      partitions actually ticked when the habit is split into parts).
    * ``half_done``  — partial progress: non-boolean habits store the amount
      actually done, boolean habits the achieved percentage (0-100).
    * ``not_completed`` / ``skipped`` — no amount is recorded.
    """
    if not isinstance(data, dict):
        raise ValidationError("Invalid payload.")

    errors = []
    clean = {}

    status = str(data.get("status") or "").strip()
    if status not in VALID_STATUSES:
        errors.append(
            "Status must be one of: completed, half_done, not_completed, skipped."
        )
    clean["status"] = status

    # Date.
    try:
        day = parse_date(data.get("date"), "record date")
    except PeriodError as exc:
        raise ValidationError(str(exc))
    if day > date.today():
        errors.append("Records cannot be created for future dates.")
    clean["date"] = day

    # Parts completed (only meaningful for partitioned habits; unknown or
    # removed part names are dropped instead of failing the whole record).
    known_parts = habit.part_list
    raw_parts = data.get("parts_done")
    if not isinstance(raw_parts, (list, tuple)):
        raw_parts = []
    parts_done: list[str] = []
    for item in raw_parts:
        name = str(item).strip()
        if name and name in known_parts and name not in parts_done:
            parts_done.append(name)
    clean["parts_done"] = parts_done if known_parts else []

    # Value.
    if habit.tracking_type == "boolean":
        number = _as_float(data.get("value"), "Value", errors, minimum=0)
        if number is not None and number > 100:
            errors.append("A percentage cannot exceed 100.")
            number = None
        if status in (STATUS_NOT_COMPLETED, STATUS_SKIPPED):
            # These statuses claim no progress, so no amount is stored.
            number = None
        elif number is None:
            if status == STATUS_COMPLETED:
                # "Done" means the whole habit: every partition ticked, or
                # the full 100% for a habit without partitions.
                if known_parts and clean["parts_done"]:
                    number = round(
                        len(clean["parts_done"]) / len(known_parts) * 100.0, 1
                    )
                else:
                    number = 100.0
            elif status == STATUS_HALF_DONE and clean["parts_done"]:
                # Partitioned habit: derive the percentage from its parts.
                number = round(
                    len(clean["parts_done"]) / len(known_parts) * 100.0, 1
                )
        clean["value"] = number
        clean["target_value"] = 100.0 if number is not None else None
    else:
        # Invalid input adds an error; empty input simply stores no value.
        provided = _as_float(data.get("value"), "Value", errors, minimum=0)
        if status == STATUS_COMPLETED:
            # Done = the full habit: the UI sends no amount, so the target
            # is stored (100% completion). An explicit value is honoured
            # for API clients that record overachievement.
            clean["value"] = habit.target_value if provided is None else provided
        elif status in (STATUS_NOT_COMPLETED, STATUS_SKIPPED):
            clean["value"] = None
        else:
            clean["value"] = provided
        clean["target_value"] = habit.target_value

    # Notes.
    notes = str(data.get("notes") or "")
    if len(notes) > max_note_length:
        errors.append(f"Notes must be {max_note_length} characters or fewer.")
    clean["notes"] = notes.strip()

    if errors:
        raise ValidationError(errors)
    return clean


def validate_category_payload(data):
    if not isinstance(data, dict):
        raise ValidationError("Invalid payload.")
    name = str(data.get("name") or "").strip()
    if not name:
        raise ValidationError("Category name is required.")
    if len(name) > 60:
        raise ValidationError("Category name must be 60 characters or fewer.")
    return {"name": name}


def utcnow():
    """Local 'now' (kept for backwards compatibility)."""
    return datetime.now()
