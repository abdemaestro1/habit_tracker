"""Reminder & notification tests (spec sections 8, 16).

Focus: scheduling maths, deduplication, persistence across "restarts",
snooze/dismiss/complete behaviour.
"""

from datetime import date, datetime, timedelta

from app.models.reminder import Reminder
from app.services.reminder_scheduler import (
    due_occurrences,
    occurrences_between,
    process_due,
)


def _create(client, **overrides):
    payload = {
        "title": "Take vitamins",
        "reminder_type": "once",
        "remind_date": date.today().isoformat(),
        "remind_time": "09:00",
    }
    payload.update(overrides)
    res = client.post("/api/reminders", json=payload)
    assert res.status_code == 201, res.get_json()
    return res.get_json()["reminder"]


# ---------------------------------------------------------------------------
# Occurrence maths (pure)
# ---------------------------------------------------------------------------
def test_once_reminder_single_occurrence():
    r = Reminder(
        title="x",
        reminder_type="once",
        remind_date=date(2026, 11, 25),
        remind_time=datetime.strptime("09:00", "%H:%M").time(),
    )
    window = (datetime(2026, 11, 20), datetime(2026, 11, 30))
    assert occurrences_between(r, *window) == [datetime(2026, 11, 25, 9, 0)]
    # Outside the window -> nothing.
    assert occurrences_between(r, datetime(2026, 11, 26),
                               datetime(2026, 11, 30)) == []


def test_daily_reminder_every_day_until_repeat_until():
    r = Reminder(
        title="x",
        reminder_type="daily",
        remind_time=datetime.strptime("21:00", "%H:%M").time(),
        repeat_until=date(2026, 11, 28),
    )
    out = occurrences_between(r, datetime(2026, 11, 25),
                              datetime(2026, 12, 10))
    assert [m.day for m in out] == [25, 26, 27, 28]


def test_weekly_reminder_only_on_selected_weekday():
    # 2026-11-25 is a Wednesday (weekday 2).
    r = Reminder(
        title="x",
        reminder_type="weekly",
        remind_time=datetime.strptime("08:00", "%H:%M").time(),
        repeat_weekday=2,
    )
    out = occurrences_between(r, datetime(2026, 11, 23),
                              datetime(2026, 12, 7))
    assert all(m.weekday() == 2 for m in out)
    # Window 23 Nov - 7 Dec contains Wed 25 Nov and Wed 2 Dec only.
    assert [m.isoformat() for m in out] == [
        "2026-11-25T08:00:00",
        "2026-12-02T08:00:00",
    ]


def test_monthly_reminder_clamps_invalid_days():
    r = Reminder(
        title="x",
        reminder_type="monthly",
        remind_time=datetime.strptime("10:00", "%H:%M").time(),
        repeat_day=31,
    )
    out = occurrences_between(r, datetime(2026, 1, 1), datetime(2026, 3, 31, 23, 59))
    # February clamps to the 28th instead of crashing.
    assert [m.isoformat() for m in out] == [
        "2026-01-31T10:00:00",
        "2026-02-28T10:00:00",
        "2026-03-31T10:00:00",
    ]


def test_disabled_or_cancelled_reminder_never_fires():
    r = Reminder(title="x", reminder_type="once",
                 remind_date=date(2026, 11, 25), is_enabled=False)
    assert occurrences_between(r, datetime(2026, 11, 20),
                               datetime(2026, 11, 30)) == []
    r.is_enabled = True
    r.status = "cancelled"
    assert occurrences_between(r, datetime(2026, 11, 20),
                               datetime(2026, 11, 30)) == []


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------
def test_create_reminder_requires_date_for_once(client):
    res = client.post("/api/reminders", json={"title": "x", "reminder_type": "once"})
    assert res.status_code == 400
    assert any("date" in e.lower() for e in res.get_json()["errors"])


def test_weekly_reminder_requires_weekday(client):
    res = client.post("/api/reminders", json={"title": "x", "reminder_type": "weekly"})
    assert res.status_code == 400


def test_before_deadline_requires_entity(client):
    res = client.post(
        "/api/reminders",
        json={"title": "x", "reminder_type": "before_deadline"},
    )
    assert res.status_code == 400


def test_unknown_reminder_type_rejected(client):
    res = client.post("/api/reminders", json={"title": "x", "reminder_type": "often"})
    assert res.status_code == 400


# ---------------------------------------------------------------------------
# Firing / dedup / persistence
# ---------------------------------------------------------------------------
def test_due_reminder_fires_once_and_never_duplicates(client, db):
    _create(client, remind_time="00:00")  # already past today

    first = client.post("/api/reminders/tick").get_json()
    assert first["fired"] >= 1

    # Second tick must not re-fire the same occurrence.
    second = client.post("/api/reminders/tick").get_json()
    assert second["fired"] == 0

    # Database-level guarantee: unique(reminder_id, scheduled_for).
    from sqlalchemy import func, select

    from app.models.reminder import ReminderEvent

    count = db.scalar(select(func.count(ReminderEvent.id)))
    assert count == first["fired"]


def test_notifications_have_unique_dedupe_keys(client, db):
    _create(client, remind_time="00:00")
    client.post("/api/reminders/tick")

    from sqlalchemy import func, select

    from app.models.notification import Notification

    total = db.scalar(select(func.count(Notification.id)))
    distinct = db.scalar(
        select(func.count(func.distinct(Notification.dedupe_key)))
    )
    assert total == distinct


def test_survives_restart(db, make_habit):
    """A pending due reminder fires after a 'restart' (new session/tick)."""
    from datetime import time as dtime

    reminder = Reminder(
        title="Persist me",
        reminder_type="once",
        remind_date=date.today(),
        remind_time=dtime(0, 0),
    )
    db.add(reminder)
    db.commit()

    created = process_due(db)
    assert len(created) == 1

    # "Restart": brand-new pass over the same database.
    created_again = process_due(db)
    assert created_again == []


def test_recurring_reminder_does_not_spam_stale_days(db):
    """Daily reminders only fire today's occurrence after downtime."""
    from datetime import time as dtime

    reminder = Reminder(
        title="Daily",
        reminder_type="daily",
        remind_time=dtime(0, 0),
    )
    db.add(reminder)
    db.commit()

    now = datetime.now().replace(hour=12, minute=0, second=0, microsecond=0)
    due = due_occurrences([reminder], now)
    # Exactly one (today's) — not yesterday's/two days ago.
    assert len(due) == 1
    assert due[0][1].date() == now.date()


def test_once_reminder_recovers_after_downtime(db):
    """One-time reminders use a lookback so they are never lost."""
    from datetime import time as dtime

    reminder = Reminder(
        title="Missed",
        reminder_type="once",
        remind_date=date.today() - timedelta(days=1),
        remind_time=dtime(9, 0),
    )
    db.add(reminder)
    db.commit()

    now = datetime.now()
    due = due_occurrences([reminder], now, lookback=timedelta(days=2))
    assert len(due) == 1


def test_snooze_delays_firing(client):
    reminder = _create(client, remind_time="00:00")
    res = client.post(
        f"/api/reminders/{reminder['id']}/snooze", json={"minutes": 60}
    )
    assert res.status_code == 200
    assert res.get_json()["reminder"]["snooze_until"] is not None

    # While snoozed, ticking must not fire it.
    fired = client.post("/api/reminders/tick").get_json()["fired"]
    assert fired == 0


def test_dismiss_and_complete_stop_future_firing(client):
    reminder = _create(client, remind_time="00:00")
    client.post(f"/api/reminders/{reminder['id']}/dismiss")
    assert client.post("/api/reminders/tick").get_json()["fired"] == 0

    reminder2 = _create(client, title="Another", remind_time="00:00")
    client.post(f"/api/reminders/{reminder2['id']}/complete")
    assert client.post("/api/reminders/tick").get_json()["fired"] == 0


def test_delete_reminder_cascades_events(client, db):
    from sqlalchemy import select

    from app.models.reminder import ReminderEvent

    reminder = _create(client, remind_time="00:00")
    client.post("/api/reminders/tick")
    assert list(db.scalars(select(ReminderEvent))) != []

    client.request(
        "DELETE", f"/api/reminders/{reminder['id']}", json={"confirm": True}
    )
    assert list(db.scalars(select(ReminderEvent))) == []


def test_reminder_list_includes_next_run(client):
    _create(client, remind_time="23:59")
    reminders = client.get("/api/reminders").get_json()["reminders"]
    assert len(reminders) == 1
    assert reminders[0]["next_run"] is not None


# ---------------------------------------------------------------------------
# Notification centre
# ---------------------------------------------------------------------------
def test_notification_read_dismiss_flow(client):
    _create(client, remind_time="00:00")
    client.post("/api/reminders/tick")

    listed = client.get("/api/notifications").get_json()
    assert listed["unread"] >= 1
    first_id = listed["notifications"][0]["id"]

    res = client.post(f"/api/notifications/{first_id}/read").get_json()
    assert res["unread"] == listed["unread"] - 1

    res = client.post(f"/api/notifications/read", json={}).get_json()
    assert res["unread"] == 0

    res = client.post(f"/api/notifications/{first_id}/dismiss").get_json()
    assert res["notification"]["dismissed_at"] is not None


def test_delete_notification(client):
    _create(client, remind_time="00:00")
    client.post("/api/reminders/tick")
    first = client.get("/api/notifications").get_json()["notifications"][0]
    res = client.request(
        "DELETE", f"/api/notifications/{first['id']}", json={}
    )
    assert res.status_code == 200
    remaining = client.get("/api/notifications").get_json()["notifications"]
    assert first["id"] not in [n["id"] for n in remaining]


def test_deadline_indicators(client):
    goal = client.post(
        "/api/goals",
        json={
            "title": "Deadline goal",
            "deadline": (date.today() + timedelta(days=3)).isoformat(),
            "start_date": date.today().isoformat(),
        },
    ).get_json()["goal"]
    client.post(
        f"/api/goals/{goal['id']}/milestones",
        json={"title": "Soon", "deadline": (date.today() + timedelta(days=2)).isoformat()},
    )

    indicators = client.get("/api/notifications/deadlines").get_json()
    assert indicators["upcoming_count"] >= 2
    types = {e["entity_type"] for e in indicators["upcoming"]}
    assert "goal" in types
    assert "milestone" in types
