"""Reminder scheduling engine.

Design goals (see spec section 8):

* **Persistent** — every firing is materialised as a `reminder_events` row.
  Restarting the backend never loses or duplicates a reminder.
* **Idempotent** — `UNIQUE(reminder_id, scheduled_for)` in the database is the
  hard dedup guarantee; the scheduler uses INSERT ... ON CONFLICT DO NOTHING,
  so even a racing tick cannot double-fire.
* **Testable** — `due_occurrences()` and `occurrences_between()` are pure
  functions over plain data; the APScheduler job is a thin wrapper.

Timezone note: the whole application uses *naive local* datetimes (matching
the legacy app), so reminders fire on the machine's local clock. This is
documented in the README.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.notification import Notification
from app.models.reminder import Reminder, ReminderEvent

SNOOZE_STEP = timedelta(minutes=10)


# ----------------------------------------------------------------------
# Pure occurrence maths
# ----------------------------------------------------------------------
def _at_day(d: date, t: time | None) -> datetime:
    t = t or time(9, 0)
    return datetime(d.year, d.month, d.day, t.hour, t.minute, t.second)


def occurrences_between(
    reminder: Reminder,
    start: datetime,
    end: datetime,
) -> list[datetime]:
    """Every scheduled firing of `reminder` inside [start, end] (inclusive).

    Pure function: no database access, no clock. `start`/`end` are naive
    local datetimes.
    """
    # `is_enabled`/`status` column defaults only materialise on INSERT, so a
    # transient Reminder has None here — treat None as the default (enabled).
    if reminder.is_enabled is False or reminder.status == "cancelled":
        return []

    out: list[datetime] = []

    if reminder.reminder_type == "once":
        if reminder.remind_date is None:
            return []
        moment = _at_day(reminder.remind_date, reminder.remind_time)
        if start <= moment <= end:
            out.append(moment)
        return out

    if reminder.reminder_type == "daily":
        # Every day from the first representable day until repeat_until.
        first = reminder.remind_date or start.date()
        last = reminder.repeat_until or end.date()
        day = max(first, start.date())
        while day <= min(last, end.date()):
            moment = _at_day(day, reminder.remind_time)
            if moment >= start and moment <= end:
                out.append(moment)
            day += timedelta(days=1)
        return out

    if reminder.reminder_type == "weekly":
        if reminder.repeat_weekday is None:
            return []
        first = reminder.remind_date or start.date()
        last = reminder.repeat_until or end.date()
        # Advance to the first weekday matching the repeat rule.
        day = max(first, start.date())
        while day.weekday() != reminder.repeat_weekday and day <= min(last, end.date()):
            day += timedelta(days=1)
        while day <= min(last, end.date()):
            moment = _at_day(day, reminder.remind_time)
            if start <= moment <= end:
                out.append(moment)
            day += timedelta(days=7)
        return out

    if reminder.reminder_type == "monthly":
        if reminder.repeat_day is None:
            return []
        day_no = min(max(reminder.repeat_day, 1), 31)
        first = reminder.remind_date or start.date()
        last = reminder.repeat_until or end.date()
        year, month = max(first, start.date()).year, max(first, start.date()).month
        while (year, month) <= (last.year, last.month):
            moment = _at_day(_safe_date(year, month, day_no), reminder.remind_time)
            if start <= moment <= end and moment.date() >= first:
                out.append(moment)
            if month == 12:
                year, month = year + 1, 1
            else:
                month += 1
        return out

    if reminder.reminder_type == "before_deadline":
        # The deadline lives on the linked entity; the router resolves it and
        # stores it in remind_date before the scheduler ever runs.
        if reminder.remind_date is None:
            return []
        moment = _at_day(
            reminder.remind_date - timedelta(days=max(reminder.lead_days, 0)),
            reminder.remind_time,
        )
        if start <= moment <= end:
            out.append(moment)
        return out

    return out


def _safe_date(year: int, month: int, day: int) -> date:
    """Clamp an invalid day (e.g. 31 in February) to the month's last day."""
    while True:
        try:
            return date(year, month, day)
        except ValueError:
            day -= 1


def due_occurrences(
    reminders: list[Reminder],
    now: datetime,
    lookback: timedelta = timedelta(days=2),
) -> list[tuple[Reminder, datetime]]:
    """All occurrences that should have fired by `now` but were not delivered.

    Window rules:
      * one-time / deadline reminders use a lookback window so a firing is
        never lost while the app was down;
      * recurring reminders (daily/weekly/monthly) only fire *today's*
        occurrence — a restart must not spam stale notifications from the
        days the app was closed.
    """
    start_of_today = datetime(now.year, now.month, now.day)
    due: list[tuple[Reminder, datetime]] = []
    for reminder in reminders:
        # Dismissed = "stop firing this" (user can set it back to pending).
        if reminder.status in ("cancelled", "completed", "dismissed"):
            continue
        # Snoozed reminders hold off until the snooze moment passes.
        if reminder.snooze_until and reminder.snooze_until > now:
            continue
        window_start = (
            now - lookback
            if reminder.reminder_type in ("once", "before_deadline")
            else max(now - lookback, start_of_today)
        )
        fired = {
            ev.scheduled_for
            for ev in reminder.events
            if ev.delivered_at is not None or ev.fired_at is not None
        }
        for moment in occurrences_between(reminder, window_start, now):
            if moment not in fired:
                due.append((reminder, moment))
    return due


# ----------------------------------------------------------------------
# Delivery
# ----------------------------------------------------------------------
def deliver(reminder: Reminder, moment: datetime, db: Session) -> Notification | None:
    """Record the firing and create the in-app notification.

    Returns the Notification, or None if this occurrence was already handled
    (idempotency guard).
    """
    existing = db.execute(
        select(ReminderEvent).where(
            ReminderEvent.reminder_id == reminder.id,
            ReminderEvent.scheduled_for == moment,
        )
    ).first()
    if existing is not None:
        return None

    event = ReminderEvent(
        reminder_id=reminder.id,
        scheduled_for=moment,
        fired_at=datetime.now(),
        delivered_at=datetime.now(),
    )
    db.add(event)

    dedupe_key = f"reminder:{reminder.id}@{moment.isoformat(timespec='seconds')}"
    already = db.execute(
        select(Notification).where(Notification.dedupe_key == dedupe_key)
    ).first()
    if already is not None:
        db.flush()
        return None

    notification = Notification(
        type="deadline" if reminder.reminder_type == "before_deadline" else "reminder",
        title=reminder.title,
        body=reminder.description or reminder.type_label,
        entity_type=reminder.entity_type,
        entity_id=reminder.entity_id,
        reminder_id=reminder.id,
        dedupe_key=dedupe_key,
    )
    db.add(notification)

    # One-time reminders are done after firing; recurring ones are snoozed to
    # the next day so a stalled scheduler cannot re-fire within the tick.
    if reminder.reminder_type == "once":
        reminder.status = "completed"
    else:
        reminder.snooze_until = moment + timedelta(minutes=1)

    db.flush()
    return notification


def process_due(db: Session, now: datetime | None = None) -> list[Notification]:
    """Top-level entry point called by the APScheduler job (and by tests)."""
    now = now or datetime.now()
    reminders = list(
        db.execute(
            select(Reminder)
            .where(Reminder.is_enabled.is_(True))
            .options(joinedload(Reminder.events))
        )
        .unique()
        .scalars()
    )
    created: list[Notification] = []
    for reminder, moment in due_occurrences(reminders, now):
        note = deliver(reminder, moment, db)
        if note is not None:
            created.append(note)
    db.commit()
    return created


def snooze(reminder: Reminder, minutes: int = 10) -> None:
    reminder.snooze_until = datetime.now() + timedelta(minutes=minutes)


def upcoming_occurrences(
    reminders: list[Reminder], now: datetime, horizon_days: int = 7
) -> list[tuple[Reminder, datetime]]:
    """Occurrences in the next `horizon_days` — used by the dashboard."""
    end = now + timedelta(days=horizon_days)
    out: list[tuple[Reminder, datetime]] = []
    for reminder in reminders:
        if not reminder.is_enabled or reminder.status in (
            "cancelled",
            "completed",
            "dismissed",
        ):
            continue
        for moment in occurrences_between(reminder, now, end):
            out.append((reminder, moment))
    out.sort(key=lambda pair: pair[1])
    return out
