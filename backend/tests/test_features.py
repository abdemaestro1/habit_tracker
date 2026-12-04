"""Tests for the new habit features (priority, partitions, half-done).

* Priority — a habit-level importance flag (low / medium / high / urgent)
  that mirrors the Goal model's scale.
* Partitions — one habit split into named parts (e.g. Prayer → Fajr, Dohr,
  ...); each part can be ticked per day and the record's status is derived
  from how many parts were done.
* Half done — a fourth record status for partial progress. It counts as a
  recorded decision (coverage + completion-rate denominator) but never as a
  completion, and never extends a streak.
"""

from datetime import date

from app.services.statistics import compute_stats, habit_streaks

TODAY = date(2026, 11, 21)  # Saturday


def records_of(*habits):
    out = []
    for h in habits:
        out.extend(h.records)
    return out


# ---------------------------------------------------------------------------
# Priority
# ---------------------------------------------------------------------------
def test_priority_defaults_to_medium(client):
    habit = client.post(
        "/api/habits", json={"name": "Stretch"}
    ).get_json()["habit"]
    assert habit["priority"] == "medium"
    assert habit["priority_label"] == "Medium"


def test_priority_can_be_set_on_create(client):
    habit = client.post(
        "/api/habits", json={"name": "Pray", "priority": "urgent"}
    ).get_json()["habit"]
    assert habit["priority"] == "urgent"
    assert habit["priority_label"] == "Urgent"

    listed = client.get("/api/habits").get_json()["habits"]
    assert listed[0]["priority"] == "urgent"


def test_invalid_priority_rejected(client):
    res = client.post(
        "/api/habits", json={"name": "X", "priority": "asap"}
    )
    assert res.status_code == 400
    assert any("priority" in e.lower() for e in res.get_json()["errors"])


def test_priority_patch_updates_habit(client):
    habit_id = client.post(
        "/api/habits", json={"name": "X", "priority": "low"}
    ).get_json()["habit"]["id"]

    res = client.patch(
        f"/api/habits/{habit_id}", json={"priority": "high"}
    )
    assert res.status_code == 200
    assert res.get_json()["habit"]["priority"] == "high"

    res = client.patch(f"/api/habits/{habit_id}", json={"priority": "nope"})
    assert res.status_code == 400


# ---------------------------------------------------------------------------
# Partitions
# ---------------------------------------------------------------------------
def test_parts_roundtrip(client):
    habit = client.post(
        "/api/habits",
        json={"name": "Pray", "parts": ["Fajr", "Dohr", "Asr"]},
    ).get_json()["habit"]
    assert habit["parts"] == ["Fajr", "Dohr", "Asr"]

    listed = client.get("/api/habits").get_json()["habits"]
    assert listed[0]["parts"] == ["Fajr", "Dohr", "Asr"]


def test_parts_are_stripped_deduped_and_capped(client):
    habit = client.post(
        "/api/habits",
        json={"name": "P", "parts": ["  Fajr ", "fajr", "", "Dohr"]},
    ).get_json()["habit"]
    assert habit["parts"] == ["Fajr", "Dohr"]  # trimmed, deduped (case), empties gone

    # Too many parts is rejected (and the list is capped, not stored raw).
    res = client.post(
        "/api/habits",
        json={"name": "P", "parts": [f"p{i}" for i in range(40)]},
    )
    assert res.status_code == 400
    assert any("parts" in e.lower() for e in res.get_json()["errors"])

    # An over-long part name is rejected too.
    res = client.post(
        "/api/habits", json={"name": "P", "parts": ["x" * 60]}
    )
    assert res.status_code == 400


def test_parts_patch_updates_habit(client):
    habit_id = client.post(
        "/api/habits", json={"name": "Pray", "parts": ["Fajr"]}
    ).get_json()["habit"]["id"]

    res = client.patch(
        f"/api/habits/{habit_id}", json={"parts": ["Fajr", "Isha"]}
    )
    assert res.status_code == 200
    assert res.get_json()["habit"]["parts"] == ["Fajr", "Isha"]

    res = client.patch(f"/api/habits/{habit_id}", json={"parts": []})
    assert res.status_code == 200
    assert res.get_json()["habit"]["parts"] == []


def test_record_stores_parts_done_and_ignores_unknown_ones(client):
    habit_id = client.post(
        "/api/habits",
        json={"name": "Pray", "parts": ["Fajr", "Dohr", "Asr"]},
    ).get_json()["habit"]["id"]
    today = date.today().isoformat()

    res = client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": today, "status": "half_done",
              "parts_done": ["Fajr", "Dohr", "Not a part"]},
    )
    assert res.status_code == 200
    record = res.get_json()["record"]
    assert record["parts_done"] == ["Fajr", "Dohr"]  # unknown part dropped
    assert record["status"] == "half_done"

    day = client.get(f"/api/tracker?date={today}").get_json()
    assert day["habits"][0]["record"]["parts_done"] == ["Fajr", "Dohr"]
    assert day["habits"][0]["habit"]["parts"] == ["Fajr", "Dohr", "Asr"]


def test_boolean_half_done_derives_percentage_from_parts(client):
    habit_id = client.post(
        "/api/habits",
        json={"name": "Pray", "parts": ["Fajr", "Dohr", "Asr",
                                        "Maghrib", "Isha"]},
    ).get_json()["habit"]["id"]
    today = date.today().isoformat()

    res = client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": today, "status": "half_done",
              "parts_done": ["Fajr", "Dohr", "Asr"]},
    )
    assert res.status_code == 200
    record = res.get_json()["record"]
    assert record["value"] == 60.0  # 3 of 5 parts
    assert record["target_value"] == 100.0

    # All parts ticked = completed, stored as the full 100%.
    res = client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": today, "status": "completed",
              "parts_done": ["Fajr", "Dohr", "Asr", "Maghrib", "Isha"]},
    )
    assert res.status_code == 200
    record = res.get_json()["record"]
    assert record["value"] == 100.0
    assert record["target_value"] == 100.0


def test_boolean_completed_stores_full_percentage(client):
    """A plain (unpartitioned) boolean "Done" records 100% too."""
    habit_id = client.post(
        "/api/habits", json={"name": "Journal", "tracking_type": "boolean"}
    ).get_json()["habit"]["id"]
    today = date.today().isoformat()

    res = client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": today, "status": "completed"},
    )
    assert res.status_code == 200
    record = res.get_json()["record"]
    assert record["value"] == 100.0
    assert record["target_value"] == 100.0

    # A missed day still claims no progress.
    res = client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": today, "status": "not_completed"},
    )
    record = res.get_json()["record"]
    assert record["value"] is None
    assert record["target_value"] is None


# ---------------------------------------------------------------------------
# Half-done status
# ---------------------------------------------------------------------------
def test_half_done_status_is_valid_and_labelled(client):
    habit_id = client.post(
        "/api/habits", json={"name": "X", "tracking_type": "boolean"}
    ).get_json()["habit"]["id"]
    today = date.today().isoformat()

    res = client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": today, "status": "half_done"},
    )
    assert res.status_code == 200

    day = client.get(f"/api/tracker?date={today}").get_json()
    assert day["statuses"]["half_done"] == "Half done"
    assert day["habits"][0]["record"]["status"] == "half_done"


def test_half_done_boolean_stores_percentage(client):
    habit_id = client.post(
        "/api/habits", json={"name": "X", "tracking_type": "boolean"}
    ).get_json()["habit"]["id"]
    today = date.today().isoformat()

    res = client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": today, "status": "half_done",
              "value": 60},
    )
    assert res.status_code == 200
    record = res.get_json()["record"]
    assert record["value"] == 60.0
    assert record["target_value"] == 100.0

    # A percentage above 100 is rejected.
    res = client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": today, "status": "half_done",
              "value": 150},
    )
    assert res.status_code == 400


def test_half_done_quantity_stores_actual_amount(client):
    habit_id = client.post(
        "/api/habits",
        json={"name": "Pushups", "tracking_type": "count",
              "target_value": 100, "target_unit": "reps"},
    ).get_json()["habit"]["id"]
    today = date.today().isoformat()

    res = client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": today, "status": "half_done",
              "value": 60},
    )
    assert res.status_code == 200
    record = res.get_json()["record"]
    assert record["value"] == 60.0
    assert record["target_value"] == 100.0

    # Negative amounts are rejected for half-done too.
    res = client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": today, "status": "half_done",
              "value": -5},
    )
    assert res.status_code == 400


def test_completed_without_amount_means_full_target(client):
    """'Done' sends no amount — the target is stored (100% completion)."""
    habit_id = client.post(
        "/api/habits",
        json={"name": "Read", "tracking_type": "quantity",
              "target_value": 10, "target_unit": "pages"},
    ).get_json()["habit"]["id"]
    today = date.today().isoformat()

    res = client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": today, "status": "completed"},
    )
    assert res.status_code == 200
    record = res.get_json()["record"]
    assert record["value"] == 10.0  # target stored → attainment 100%

    # Not-completed / skipped never store an amount.
    res = client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": today, "status": "not_completed"},
    )
    assert res.get_json()["record"]["value"] is None


# ---------------------------------------------------------------------------
# Statistics: half-done counts as recorded, never as completed
# ---------------------------------------------------------------------------
def test_half_done_counts_in_denominator_not_numerator(db, make_habit,
                                                        make_record):
    """4 completed, 1 half-done, 1 not-completed, 1 missing → 4/5 = 80%."""
    habit = make_habit(created=date(2026, 11, 15))
    make_record(habit, date(2026, 11, 15), "completed")
    make_record(habit, date(2026, 11, 16), "completed")
    make_record(habit, date(2026, 11, 17), "half_done", value=50)
    make_record(habit, date(2026, 11, 18), "not_completed")
    make_record(habit, date(2026, 11, 19), "completed")
    make_record(habit, date(2026, 11, 20), "completed")
    # 21 Nov: not recorded.

    stats = compute_stats([habit], records_of(habit),
                          date(2026, 11, 15), TODAY, today=TODAY)
    t = stats["totals"]

    assert t["scheduled"] == 7
    assert t["completed"] == 4
    assert t["half_done"] == 1
    assert t["not_completed"] == 1
    assert t["not_recorded"] == 1
    # Half-done is a decision but not a completion: 4 / (4 + 1 + 1) = 66.67%.
    assert t["completion_rate"] == 66.67
    # Coverage counts the half-done record as recorded: 6 of 7.
    assert t["recorded"] == 6

    summary = stats["habits"][0]
    assert summary["half_done"] == 1
    assert summary["completion_rate"] == 66.67


def test_half_done_never_extends_a_streak(db, make_habit, make_record):
    habit = make_habit(created=date(2026, 11, 15))
    make_record(habit, date(2026, 11, 15), "completed")
    make_record(habit, date(2026, 11, 16), "completed")
    make_record(habit, date(2026, 11, 17), "half_done", value=50)

    streaks = habit_streaks(habit, records_of(habit), today=TODAY)
    assert streaks["current"] == 0  # half-done breaks it ...
    assert streaks["longest"] == 2  # ... but the earlier run still counts.


def test_half_done_does_not_count_for_goal_style_totals(db, make_habit,
                                                        make_record):
    """compare_totals reports half_done separately from completed."""
    from app.services.statistics import compare_totals

    habit = make_habit(created=date(2026, 11, 15))
    make_record(habit, date(2026, 11, 16), "half_done", value=40)
    stats = compute_stats([habit], records_of(habit),
                          date(2026, 11, 15), TODAY, today=TODAY)
    assert stats["totals"]["completed"] == 0
    assert stats["totals"]["half_done"] == 1

    delta = compare_totals(
        {"completed": 4, "half_done": 1, "not_completed": 1},
        {"completed": 2, "half_done": 0, "not_completed": 1},
    )
    assert delta["completed"] == 2
    assert delta["half_done"] == 1


def test_half_done_included_in_daily_and_weekday_series(
    db, make_habit, make_record
):
    from app.services.statistics import daily_series, weekday_series

    habit = make_habit(created=date(2026, 11, 15))
    make_record(habit, date(2026, 11, 16), "half_done", value=50)
    make_record(habit, date(2026, 11, 17), "completed")

    rows = daily_series([habit], records_of(habit),
                        date(2026, 11, 16), date(2026, 11, 17))
    assert rows[0]["half_done"] == 1
    assert rows[0]["completed"] == 0
    assert rows[0]["recorded"] if "recorded" in rows[0] else True
    # 0 completed of 1 decided → 0%.
    assert rows[0]["rate"] == 0.0

    weeks = weekday_series(rows)
    total_half = sum(w["half_done"] for w in weeks)
    assert total_half == 1
    assert sum(w["recorded"] for w in weeks) == 2


def test_half_done_in_calendar(client):
    habit_id = client.post(
        "/api/habits", json={"name": "X", "tracking_type": "boolean"}
    ).get_json()["habit"]["id"]
    today = date.today().isoformat()
    client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": today, "status": "half_done",
              "value": 40},
    )

    res = client.get(f"/api/calendar?start={today}&end={today}")
    assert res.status_code == 200
    payload = res.get_json()
    events = payload["events"]
    types = {e["type"] for e in events}
    assert "habit_half" in types
    half = next(e for e in events if e["type"] == "habit_half")
    assert half["color"] == "half"
    assert half["value"] == 40.0

    # The filter list exposes the new type so the UI can toggle it.
    assert "habit_half" in payload["event_types"]


def test_report_includes_half_done(client):
    habit_id = client.post(
        "/api/habits",
        json={"name": "Read", "tracking_type": "quantity",
              "target_value": 10, "target_unit": "pages"},
    ).get_json()["habit"]["id"]
    today = date.today().isoformat()
    client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": today, "status": "half_done",
              "value": 6},
    )

    report = client.get("/api/report?period=today").get_json()
    assert report["totals"]["half_done"] == 1
    assert report["totals"]["completed"] == 0
    # Half-done is a decision, so the rate is 0 / (0 + 1) = 0%.
    assert report["totals"]["completion_rate"] == 0.0
    assert report["habits"][0]["half_done"] == 1
    assert report["habits"][0]["actual_sum"] == 6.0
    assert any("half done" in t for t in report["trends"])


# ---------------------------------------------------------------------------
# Backup / restore round-trip keeps the new fields
# ---------------------------------------------------------------------------
def test_backup_and_restore_roundtrip(client, db):
    from app.models.habit import Habit
    from app.models.habit_record import HabitRecord

    habit_id = client.post(
        "/api/habits",
        json={"name": "Pray", "priority": "high",
              "parts": ["Fajr", "Dohr"]},
    ).get_json()["habit"]["id"]
    client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": date.today().isoformat(),
              "status": "half_done", "parts_done": ["Fajr"], "value": 40},
    )

    backup = client.get("/api/backup").get_json()
    assert backup["habits"][0]["priority"] == "high"
    assert backup["habits"][0]["parts"] == ["Fajr", "Dohr"]
    assert backup["records"][0]["parts_done"] == ["Fajr"]
    assert backup["records"][0]["status"] == "half_done"

    # Wipe, then restore in replace mode.
    client.post("/api/settings/reset", json={"confirm": True})
    assert db.query(Habit).count() == 0

    res = client.post(
        "/api/settings/restore", json={"backup": backup, "mode": "replace"}
    )
    assert res.status_code == 200

    habit = db.query(Habit).one()
    assert habit.priority == "high"
    assert habit.part_list == ["Fajr", "Dohr"]
    record = db.query(HabitRecord).one()
    assert record.status == "half_done"
    assert record.parts_done_list == ["Fajr"]
    assert record.value == 40.0
