"""Date helpers: period resolution and calendar math.

Calendar weeks run Monday -> Sunday (ISO convention).

VERBATIM PORT of the legacy `services/date_utils.py` — logic unchanged.
"""

from __future__ import annotations

from datetime import date, timedelta

# Period presets offered by the Analytics and Reports pages.
# kind distinguishes calendar periods from rolling (relative) periods.
PERIOD_PRESETS = [
    {"id": "today", "label": "Today", "kind": "calendar"},
    {"id": "last_7_days", "label": "Last 7 days", "kind": "rolling"},
    {"id": "this_week", "label": "This week", "kind": "calendar"},
    {"id": "last_week", "label": "Last week", "kind": "calendar"},
    {"id": "this_month", "label": "This month", "kind": "calendar"},
    {"id": "last_month", "label": "Last month", "kind": "calendar"},
    {"id": "last_30_days", "label": "Last 30 days", "kind": "rolling"},
    {"id": "custom", "label": "Custom range", "kind": "custom"},
]

WEEKDAY_SHORT = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
WEEKDAY_LONG = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]


class PeriodError(ValueError):
    """Raised for invalid period input."""


def parse_date(value, field="date"):
    """Parse an ISO date string (YYYY-MM-DD) into a `date`."""
    if value in (None, ""):
        raise PeriodError(f"Missing {field}.")
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value).strip())
    except (ValueError, TypeError):
        raise PeriodError(f"Invalid {field}: {value!r}. Use YYYY-MM-DD.")


def monday_of(day):
    """Monday of the ISO week containing `day`."""
    return day - timedelta(days=day.weekday())


def sunday_of(day):
    """Sunday of the ISO week containing `day`."""
    return monday_of(day) + timedelta(days=6)


def month_bounds(day):
    """First and last day of the month containing `day`."""
    first = day.replace(day=1)
    if first.month == 12:
        nxt = first.replace(year=first.year + 1, month=1)
    else:
        nxt = first.replace(month=first.month + 1)
    return first, nxt - timedelta(days=1)


def resolve_period(period_id, start=None, end=None, today=None):
    """Resolve a preset id (or explicit dates) into a period dict.

    Returns: {id, label, kind, start, end}
    """
    today = today or date.today()

    if period_id in (None, "", "custom"):
        if start is None or end is None:
            raise PeriodError("Custom period requires both start and end dates.")
        s, e = parse_date(start, "start date"), parse_date(end, "end date")
        if s > e:
            raise PeriodError("Start date must be on or before the end date.")
        return {
            "id": "custom",
            "label": "Custom range",
            "kind": "custom",
            "start": s,
            "end": e,
        }

    if period_id == "today":
        s = e = today
    elif period_id == "last_7_days":
        s, e = today - timedelta(days=6), today
    elif period_id == "last_30_days":
        s, e = today - timedelta(days=29), today
    elif period_id == "this_week":
        s, e = monday_of(today), sunday_of(today)
    elif period_id == "last_week":
        this_monday = monday_of(today)
        e = this_monday - timedelta(days=1)
        s = e - timedelta(days=6)
    elif period_id == "this_month":
        s, e = month_bounds(today)
    elif period_id == "last_month":
        first, _ = month_bounds(today)
        prev_last = first - timedelta(days=1)
        s, _ = month_bounds(prev_last)
        e = prev_last
    else:
        raise PeriodError(f"Unknown period: {period_id!r}.")

    preset = next((p for p in PERIOD_PRESETS if p["id"] == period_id), None)
    label = preset["label"] if preset else period_id
    kind = preset["kind"] if preset else "calendar"
    return {"id": period_id, "label": label, "kind": kind, "start": s, "end": e}


def previous_period(start, end):
    """The immediately preceding window of equal length."""
    length = (end - start).days + 1
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=length - 1)
    return prev_start, prev_end


def period_length_days(start, end):
    return (end - start).days + 1


def format_date(day, style="medium"):
    """Human friendly date formatting used in labels."""
    if day is None:
        return ""
    if style == "short":
        return f"{day.day:02d} {WEEKDAY_SHORT[day.weekday()]}"
    if style == "iso":
        return day.isoformat()
    return f"{day.strftime('%d %b %Y')}"


def format_period_label(start, end):
    """e.g. '03 Nov 2026 - 09 Nov 2026'."""
    if start == end:
        return format_date(start)
    same_month = start.month == end.month and start.year == end.year
    if same_month:
        return f"{start.day:02d} - {end.strftime('%d %b %Y')}"
    return f"{format_date(start)} - {format_date(end)}"


def iso_weeks_in_range(start, end):
    """List of (monday, sunday) ISO weeks intersecting [start, end].

    Both ends are clipped to the range, so weekly slices always sum exactly
    to the selected period (no double counting at the edges).
    """
    weeks = []
    cursor = monday_of(start)
    while cursor <= end:
        weeks.append(
            (max(cursor, start), min(cursor + timedelta(days=6), end))
        )
        cursor += timedelta(days=7)
    return weeks


def months_in_range(start, end):
    """List of (year, month, first_day, last_day) months intersecting the range."""
    months = []
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        first = date(year, month, 1)
        _, last_day = month_bounds(first)
        months.append((year, month, first, last_day))
        if month == 12:
            year, month = year + 1, 1
        else:
            month += 1
    return months


def week_label(monday):
    """Label for an ISO week, e.g. 'W45 (03 Nov)'."""
    iso = monday.isocalendar()[1]
    return f"W{iso} ({monday.strftime('%d %b')})"


def month_label(year, month):
    return date(year, month, 1).strftime("%b %Y")
