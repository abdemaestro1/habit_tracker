"""Habit management and daily-tracker API tests (sections 5 and 6)."""

from datetime import date, datetime, timedelta

# ---------------------------------------------------------------------------
# Habit CRUD
# ---------------------------------------------------------------------------
def test_create_boolean_habit(client):
    res = client.post(
        "/api/habits",
        json={"name": "Journal", "tracking_type": "boolean",
              "schedule_type": "daily"},
    )
    assert res.status_code == 201
    habit = res.get_json()["habit"]
    assert habit["name"] == "Journal"
    assert habit["tracking_type"] == "boolean"
    assert habit["weekdays"] == [0, 1, 2, 3, 4, 5, 6]
    assert habit["is_archived"] is False


def test_create_duration_habit_with_defaults(client):
    res = client.post(
        "/api/habits",
        json={"name": "Study Python", "tracking_type": "duration",
              "target_value": 60},
    )
    assert res.status_code == 201
    habit = res.get_json()["habit"]
    assert habit["target_unit"] == "minutes"  # default unit
    assert habit["target_label"] == "60 minutes"


def test_create_weekly_habit_keeps_selected_weekdays(client):
    res = client.post(
        "/api/habits",
        json={"name": "Gym", "tracking_type": "boolean",
              "schedule_type": "weekly", "weekdays": [1, 3, 5]},
    )
    assert res.status_code == 201
    assert res.get_json()["habit"]["weekdays"] == [1, 3, 5]
    assert res.get_json()["habit"]["schedule_label"] == "Tue, Thu, Sat"


def test_weekly_habit_requires_weekdays(client):
    res = client.post(
        "/api/habits",
        json={"name": "No days", "schedule_type": "weekly", "weekdays": []},
    )
    assert res.status_code == 400
    assert any("weekday" in e.lower() for e in res.get_json()["errors"])


def test_weekday_out_of_range_rejected(client):
    res = client.post(
        "/api/habits",
        json={"name": "Bad days", "schedule_type": "weekly",
              "weekdays": [0, 9]},
    )
    assert res.status_code == 400


def test_habit_name_required(client):
    res = client.post("/api/habits", json={"name": "   "})
    assert res.status_code == 400
    assert any("name" in e.lower() for e in res.get_json()["errors"])


def test_duration_habit_requires_positive_target(client):
    res = client.post(
        "/api/habits",
        json={"name": "X", "tracking_type": "duration", "target_value": -5},
    )
    assert res.status_code == 400
    assert any("greater than zero" in e for e in res.get_json()["errors"])


def test_quantity_habit_requires_unit(client):
    res = client.post(
        "/api/habits",
        json={"name": "Read", "tracking_type": "quantity", "target_value": 20},
    )
    assert res.status_code == 400
    assert any("unit" in e.lower() for e in res.get_json()["errors"])


def test_unknown_tracking_type_rejected(client):
    res = client.post(
        "/api/habits", json={"name": "X", "tracking_type": "telepathy"}
    )
    assert res.status_code == 400


def test_custom_category_and_habit_link(client):
    cat = client.post("/api/categories", json={"name": "Music"}).get_json()[
        "category"
    ]
    res = client.post(
        "/api/habits",
        json={"name": "Practice piano", "tracking_type": "duration",
              "target_value": 20, "target_unit": "minutes",
              "category_id": cat["id"]},
    )
    assert res.status_code == 201
    assert res.get_json()["habit"]["category"] == "Music"


def test_duplicate_category_rejected(client):
    client.post("/api/categories", json={"name": "Travel"})
    res = client.post("/api/categories", json={"name": "travel"})
    assert res.status_code == 400


def test_update_habit(client, db):
    habit_id = client.post(
        "/api/habits", json={"name": "Old name", "tracking_type": "boolean"}
    ).get_json()["habit"]["id"]

    res = client.put(
        f"/api/habits/{habit_id}",
        json={"name": "New name", "tracking_type": "duration",
              "target_value": 45, "target_unit": "minutes"},
    )
    assert res.status_code == 200
    habit = res.get_json()["habit"]
    assert habit["name"] == "New name"
    assert habit["tracking_type"] == "duration"
    assert habit["target_value"] == 45.0


def test_update_habit_to_weekly(client):
    habit_id = client.post(
        "/api/habits", json={"name": "Flexible", "tracking_type": "boolean"}
    ).get_json()["habit"]["id"]

    res = client.put(
        f"/api/habits/{habit_id}",
        json={"schedule_type": "weekly", "weekdays": [0, 4]},
    )
    assert res.status_code == 200
    assert res.get_json()["habit"]["weekdays"] == [0, 4]


def test_archive_habit_hides_from_active_list(client):
    habit_id = client.post(
        "/api/habits", json={"name": "Temp", "tracking_type": "boolean"}
    ).get_json()["habit"]["id"]

    res = client.post(f"/api/habits/{habit_id}/archive", json={"archived": True})
    assert res.status_code == 200
    assert res.get_json()["habit"]["is_archived"] is True

    active = client.get("/api/habits").get_json()["habits"]
    assert all(h["id"] != habit_id for h in active)

    everything = client.get("/api/habits?include_archived=1").get_json()["habits"]
    assert any(h["id"] == habit_id for h in everything)

    # Restore
    client.post(f"/api/habits/{habit_id}/archive", json={"archived": False})
    active = client.get("/api/habits").get_json()["habits"]
    assert any(h["id"] == habit_id for h in active)


def test_delete_requires_confirmation(client, db):
    habit_id = client.post(
        "/api/habits", json={"name": "Temp", "tracking_type": "boolean"}
    ).get_json()["habit"]["id"]

    res = client.delete(f"/api/habits/{habit_id}")
    assert res.status_code == 400

    res = client.delete(f"/api/habits/{habit_id}", json={"confirm": True})
    assert res.status_code == 200
    assert client.get("/api/habits").get_json()["habits"] == []


def test_delete_habit_removes_its_records(client, db):
    db_session = db  # per-test session from the conftest fixture
    from app.models.habit_record import HabitRecord

    habit_id = client.post(
        "/api/habits", json={"name": "Doomed", "tracking_type": "boolean"}
    ).get_json()["habit"]["id"]
    today = date.today().isoformat()
    client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": today, "status": "completed"},
    )
    assert db_session.query(HabitRecord).count() == 1

    client.delete(f"/api/habits/{habit_id}", json={"confirm": True})
    assert db_session.query(HabitRecord).count() == 0


def test_404_for_unknown_habit(client):
    assert client.put("/api/habits/9999", json={"name": "x"}).status_code == 404
    assert client.delete("/api/habits/9999", json={"confirm": True}).status_code == 404


# ---------------------------------------------------------------------------
# Daily tracker / records
# ---------------------------------------------------------------------------
def test_tracker_page_and_api(client):
    # NOTE: HTML pages are served by the Next.js frontend in v2; the API
    # backend only owns the data endpoints.
    res = client.get("/api/tracker")
    assert res.status_code == 200
    payload = res.get_json()
    assert payload["date"] == date.today().isoformat()
    assert payload["is_today"] is True
    assert payload["habits"] == []


def test_tracker_lists_habits_with_records(client):
    habit_id = client.post(
        "/api/habits", json={"name": "Water", "tracking_type": "boolean"}
    ).get_json()["habit"]["id"]
    today = date.today().isoformat()
    client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": today, "status": "completed"},
    )

    day = client.get(f"/api/tracker?date={today}").get_json()
    assert len(day["habits"]) == 1
    item = day["habits"][0]
    assert item["scheduled"] is True
    assert item["record"]["status"] == "completed"
    assert item["history"][-1]["status"] == "completed"


def test_record_upsert_updates_same_row(client, db):
    db_session = db  # per-test session from the conftest fixture
    from app.models.habit_record import HabitRecord

    habit_id = client.post(
        "/api/habits",
        json={"name": "Run", "tracking_type": "duration",
              "target_value": 30, "target_unit": "minutes"},
    ).get_json()["habit"]["id"]
    today = date.today().isoformat()

    first = client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": today, "status": "not_completed",
              "value": 10},
    ).get_json()["record"]

    second = client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": today, "status": "completed",
              "value": 35},
    ).get_json()["record"]

    assert first["id"] == second["id"]  # updated in place, not duplicated
    assert second["status"] == "completed"
    assert second["value"] == 35.0
    assert db_session.query(HabitRecord).count() == 1


def test_record_preserves_created_at_on_update(client, db):
    db_session = db  # per-test session from the conftest fixture

    habit_id = client.post(
        "/api/habits", json={"name": "X", "tracking_type": "boolean"}
    ).get_json()["habit"]["id"]
    today = date.today().isoformat()

    first = client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": today, "status": "not_completed"},
    ).get_json()["record"]
    created_before = first["created_at"]

    updated = client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": today, "status": "completed"},
    ).get_json()["record"]
    assert updated["created_at"] == created_before


def test_future_record_rejected(client):
    habit_id = client.post(
        "/api/habits", json={"name": "X", "tracking_type": "boolean"}
    ).get_json()["habit"]["id"]
    future = (date.today() + timedelta(days=3)).isoformat()

    res = client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": future, "status": "completed"},
    )
    assert res.status_code == 400
    assert any("future" in e.lower() for e in res.get_json()["errors"])


def test_record_before_creation_rejected(client):
    created = date.today() - timedelta(days=2)
    habit_id = client.post(
        "/api/habits", json={"name": "New", "tracking_type": "boolean"}
    ).get_json()["habit"]["id"]
    # Force the creation date to "today" (as created) and try the past.
    res = client.post(
        "/api/records",
        json={"habit_id": habit_id,
              "date": (created).isoformat(),
              "status": "completed"},
    )
    assert res.status_code == 400
    assert any("created on" in e for e in res.get_json()["errors"])


def test_invalid_status_rejected(client):
    habit_id = client.post(
        "/api/habits", json={"name": "X", "tracking_type": "boolean"}
    ).get_json()["habit"]["id"]
    res = client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": date.today().isoformat(),
              "status": "kinda"},
    )
    assert res.status_code == 400


def test_negative_value_rejected(client):
    habit_id = client.post(
        "/api/habits",
        json={"name": "X", "tracking_type": "duration", "target_value": 30,
              "target_unit": "minutes"},
    ).get_json()["habit"]["id"]
    res = client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": date.today().isoformat(),
              "status": "completed", "value": -10},
    )
    assert res.status_code == 400
    assert any("Value" in e for e in res.get_json()["errors"])


def test_delete_record_returns_to_not_recorded(client, db):
    db_session = db  # per-test session from the conftest fixture
    from app.models.habit_record import HabitRecord

    habit_id = client.post(
        "/api/habits", json={"name": "X", "tracking_type": "boolean"}
    ).get_json()["habit"]["id"]
    today = date.today().isoformat()

    record = client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": today, "status": "completed"},
    ).get_json()["record"]

    res = client.delete(f"/api/records/{record['id']}")
    assert res.status_code == 200
    assert db_session.query(HabitRecord).count() == 0

    day = client.get(f"/api/tracker?date={today}").get_json()
    assert day["habits"][0]["record"] is None


def test_notes_saved_and_limited(client):
    habit_id = client.post(
        "/api/habits", json={"name": "X", "tracking_type": "boolean"}
    ).get_json()["habit"]["id"]
    today = date.today().isoformat()

    res = client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": today, "status": "completed",
              "notes": "  felt focused  "},
    )
    assert res.status_code == 200
    assert res.get_json()["record"]["notes"] == "felt focused"

    res = client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": today, "status": "completed",
              "notes": "x" * 2000},
    )
    assert res.status_code == 400


def test_bulk_save(client, db):
    db_session = db  # per-test session from the conftest fixture
    from app.models.habit_record import HabitRecord

    a = client.post(
        "/api/habits", json={"name": "A", "tracking_type": "boolean"}
    ).get_json()["habit"]["id"]
    b = client.post(
        "/api/habits", json={"name": "B", "tracking_type": "boolean"}
    ).get_json()["habit"]["id"]
    today = date.today().isoformat()

    res = client.post(
        "/api/records/bulk",
        json={"records": [
            {"habit_id": a, "date": today, "status": "completed"},
            {"habit_id": b, "date": today, "status": "completed"},
            {"habit_id": 9999, "date": today, "status": "completed"},
        ]},
    )
    assert res.status_code == 200
    payload = res.get_json()
    assert len(payload["saved"]) == 2
    assert len(payload["errors"]) == 1
    assert db_session.query(HabitRecord).count() == 2


def test_archived_habit_cannot_be_recorded(client):
    habit_id = client.post(
        "/api/habits", json={"name": "Old", "tracking_type": "boolean"}
    ).get_json()["habit"]["id"]
    client.post(f"/api/habits/{habit_id}/archive", json={"archived": True})

    res = client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": date.today().isoformat(),
              "status": "completed"},
    )
    assert res.status_code == 400


def test_habit_stats_endpoint(client):
    habit_id = client.post(
        "/api/habits", json={"name": "X", "tracking_type": "boolean"}
    ).get_json()["habit"]["id"]
    client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": date.today().isoformat(),
              "status": "completed"},
    )

    res = client.get(f"/api/habits/{habit_id}/stats?period=today")
    assert res.status_code == 200
    stats = res.get_json()["stats"]
    assert stats["totals"]["completed"] == 1
    assert stats["totals"]["completion_rate"] == 100.0

    assert client.get(
        f"/api/habits/{habit_id}/stats?period=nonsense"
    ).status_code == 400


# ---------------------------------------------------------------------------
# Dashboard / analytics / reports smoke tests with real records
# ---------------------------------------------------------------------------
def test_dashboard_with_records(client, db):
    habit_id = client.post(
        "/api/habits", json={"name": "X", "tracking_type": "boolean"}
    ).get_json()["habit"]["id"]
    today = date.today().isoformat()
    client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": today, "status": "completed"},
    )

    dash = client.get("/api/dashboard").get_json()
    assert dash["has_habits"] is True
    assert dash["has_data"] is True
    assert dash["stats"]["today_completed"] == 1
    assert dash["stats"]["today_scheduled"] == 1
    assert dash["stats"]["completion_rate"] == 100.0
    assert len(dash["trend"]) >= 1
    assert len(dash["recent"]) == 1


def test_dashboard_empty_state(client):
    dash = client.get("/api/dashboard").get_json()
    assert dash["has_habits"] is False
    assert dash["has_data"] is False
    assert dash["stats"] is None


def test_analytics_period_filter(client):
    client.post(
        "/api/habits",
        json={"name": "X", "tracking_type": "boolean",
              "schedule_type": "daily"},
    )
    res = client.get("/api/analytics?period=last_7_days")
    assert res.status_code == 200
    payload = res.get_json()
    assert payload["period"]["id"] == "last_7_days"
    assert payload["period"]["kind"] == "rolling"
    assert len(payload["daily"]) == 7
    assert payload["weekly"]  # ISO weeks are produced
    assert payload["weekday"] and len(payload["weekday"]) == 7

    assert client.get("/api/analytics?period=bogus").status_code == 400
    assert client.get(
        "/api/analytics?period=custom&start=2026-11-10&end=2026-11-01"
    ).status_code == 400


def test_report_and_csv_export(client):
    habit_id = client.post(
        "/api/habits",
        json={"name": "Read", "tracking_type": "quantity",
              "target_value": 10, "target_unit": "pages"},
    ).get_json()["habit"]["id"]
    today = date.today().isoformat()
    client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": today, "status": "completed",
              "value": 12},
    )

    report = client.get("/api/report?period=today").get_json()
    assert report["totals"]["completed"] == 1
    assert report["totals"]["completion_rate"] == 100.0
    assert report["habits"][0]["actual_sum"] == 12.0
    assert report["habits"][0]["attainment_rate"] == 120.0

    csv_res = client.get("/reports/export.csv?period=today")
    assert csv_res.status_code == 200
    body = csv_res.get_data(as_text=True)
    assert "date,habit,category" in body
    assert "Read" in body

    backup = client.get("/api/backup")
    assert backup.status_code == 200
    assert b"actionlog-backup" in backup.data


def test_settings_sample_data_roundtrip(client, db):
    db_session = db  # per-test session from the conftest fixture
    from app.models.habit import Habit
    from app.models.habit_record import HabitRecord

    res = client.post(
        "/api/settings/sample-data", json={"action": "generate", "days": 30}
    )
    assert res.status_code == 200
    assert res.get_json()["generated"] is True
    assert db_session.query(Habit).count() > 0
    assert db_session.query(HabitRecord).count() > 0
    # Everything generated is flagged as demo.
    assert db_session.query(Habit).filter_by(is_demo=False).count() == 0

    status = client.get("/api/settings/status").get_json()
    assert status["demo"] is True

    res = client.post(
        "/api/settings/sample-data", json={"action": "clear"}
    )
    assert res.status_code == 200
    assert db_session.query(Habit).count() == 0
    assert db_session.query(HabitRecord).count() == 0

    assert client.post(
        "/api/settings/sample-data", json={"action": "explode"}
    ).status_code == 400


def test_reset_requires_confirmation(client):
    client.post("/api/habits", json={"name": "X", "tracking_type": "boolean"})
    assert client.post("/api/settings/reset", json={}).status_code == 400
    assert client.post(
        "/api/settings/reset", json={"confirm": True}
    ).status_code == 200
    assert client.get("/api/habits").get_json()["habits"] == []


def test_backup_restore_merge_never_overwrites(client, db):
    db_session = db  # per-test session from the conftest fixture
    from app.models.habit import Habit

    # Existing habit with a record.
    habit_id = client.post(
        "/api/habits", json={"name": "Keep me", "tracking_type": "boolean"}
    ).get_json()["habit"]["id"]
    client.post(
        "/api/records",
        json={"habit_id": habit_id, "date": date.today().isoformat(),
              "status": "not_completed"},
    )

    backup = client.get("/api/backup").get_json()
    # Flip the record status inside the backup: merge must NOT overwrite it.
    for rec in backup["records"]:
        rec["status"] = "completed"

    res = client.post(
        "/api/settings/restore", json={"backup": backup, "mode": "merge"}
    )
    assert res.status_code == 200

    from app.models.habit_record import HabitRecord

    rec = db_session.query(HabitRecord).first()
    assert rec.status == "not_completed"  # original preserved

    # Invalid payload rejected.
    res = client.post("/api/settings/restore", json={"backup": {"format": "nope"}})
    assert res.status_code == 400
