"""Goals & milestones workflow tests (spec sections 5, 6, 16)."""

from datetime import date, timedelta

TODAY = date.today()


def _create_goal(client, **overrides):
    payload = {
        "title": "Learn Python",
        "description": "Long-term goal",
        "start_date": (TODAY - timedelta(days=10)).isoformat(),
        "deadline": (TODAY + timedelta(days=30)).isoformat(),
        "priority": "high",
        "progress_mode": "manual",
        "manual_progress": 0,
    }
    payload.update(overrides)
    res = client.post("/api/goals", json=payload)
    assert res.status_code == 201, res.get_json()
    return res.get_json()["goal"]


# ---------------------------------------------------------------------------
# Goal CRUD
# ---------------------------------------------------------------------------
def test_create_goal_defaults(client):
    goal = _create_goal(client)
    assert goal["title"] == "Learn Python"
    assert goal["status"] == "not_started"
    assert goal["effective_status"] == "not_started"
    assert goal["progress"] == 0.0
    assert goal["is_overdue"] is False
    assert goal["milestones"]["total"] == 0


def test_goal_requires_title(client):
    res = client.post("/api/goals", json={"title": ""})
    assert res.status_code == 400
    assert "errors" in res.get_json()


def test_goal_rejects_bad_priority(client):
    res = client.post("/api/goals", json={"title": "X", "priority": "asap"})
    assert res.status_code == 400


def test_goal_start_after_deadline_rejected(client):
    res = client.post(
        "/api/goals",
        json={
            "title": "X",
            "start_date": "2026-12-01",
            "deadline": "2026-11-01",
        },
    )
    assert res.status_code == 400
    assert any("start date" in e.lower() for e in res.get_json()["errors"])


def test_update_goal(client):
    goal = _create_goal(client)
    res = client.patch(
        f"/api/goals/{goal['id']}",
        json={
            "title": "Learn Python well",
            "description": "updated",
            "start_date": goal["start_date"],
            "deadline": goal["deadline"],
            "priority": "urgent",
            "progress_mode": "manual",
            "manual_progress": goal["progress"],
            "status": "in_progress",
        },
    )
    assert res.status_code == 200
    updated = res.get_json()["goal"]
    assert updated["title"] == "Learn Python well"
    assert updated["priority"] == "urgent"
    assert updated["status"] == "in_progress"


def test_delete_goal_requires_confirmation(client):
    goal = _create_goal(client)
    res = client.request("DELETE", f"/api/goals/{goal['id']}", json={})
    assert res.status_code == 400
    res = client.request("DELETE", f"/api/goals/{goal['id']}", json={"confirm": True})
    assert res.status_code == 200
    assert client.get("/api/goals").get_json()["goals"] == []


def test_archived_goals_hidden_by_default(client):
    goal = _create_goal(client)
    client.post(f"/api/goals/{goal['id']}/archive", json={})
    assert client.get("/api/goals").get_json()["goals"] == []
    listed = client.get("/api/goals?include_archived=true").get_json()["goals"]
    assert len(listed) == 1
    assert listed[0]["is_archived"] is True


def test_overdue_status_is_derived_not_stored(client):
    goal = _create_goal(client, deadline=(TODAY - timedelta(days=1)).isoformat())
    fresh = client.get("/api/goals").get_json()["goals"][0]
    assert fresh["status"] == "not_started"  # stored status unchanged
    assert fresh["effective_status"] == "overdue"
    assert fresh["is_overdue"] is True


# ---------------------------------------------------------------------------
# Progress
# ---------------------------------------------------------------------------
def test_manual_progress_update(client):
    goal = _create_goal(client)
    res = client.post(f"/api/goals/{goal['id']}/progress", json={"progress": 42})
    assert res.status_code == 200
    assert res.get_json()["goal"]["progress"] == 42.0
    # Progress > 0 promotes not_started -> in_progress.
    assert res.get_json()["goal"]["status"] == "in_progress"


def test_progress_clamped_to_100(client):
    goal = _create_goal(client)
    res = client.post(f"/api/goals/{goal['id']}/progress", json={"progress": 150})
    assert res.status_code == 400  # Pydantic ge/le validation


def test_auto_progress_from_linked_habits(client, db, make_habit, make_record):
    habit = make_habit(
        name="Practice",
        created=TODAY - timedelta(days=7),
        tracking_type="boolean",
    )
    # 4 completed of 7 scheduled days (no not_completed -> decisions = 4).
    for offset in range(7):
        make_record(habit, TODAY - timedelta(days=offset), "completed")

    goal = _create_goal(
        client, progress_mode="auto_habits", habit_ids=[habit.id]
    )
    # decisions = recorded scheduled days = 4, all completed -> 100%.
    assert goal["progress"] == 100.0


def test_auto_progress_partial(client, db, make_habit, make_record):
    habit = make_habit(name="P", created=TODAY - timedelta(days=4))
    make_record(habit, TODAY - timedelta(days=3), "completed")
    make_record(habit, TODAY - timedelta(days=2), "not_completed")
    make_record(habit, TODAY - timedelta(days=1), "completed")
    # One day unrecorded: never counts as a failure.

    goal = _create_goal(client, progress_mode="auto_habits", habit_ids=[habit.id])
    # decisions = 3 (2 completed + 1 not_completed) -> 66.67%.
    assert goal["progress"] == 66.67


def test_manual_mode_rejects_habit_computed_progress(client):
    goal = _create_goal(client, progress_mode="manual")
    # Manual goal accepts manual progress (auto endpoint would refuse).
    res = client.post(f"/api/goals/{goal['id']}/progress", json={"progress": 10})
    assert res.status_code == 200


def test_auto_mode_progress_endpoint_rejected(client, make_habit):
    habit = make_habit(name="H")
    goal = _create_goal(client, progress_mode="auto_habits", habit_ids=[habit.id])
    res = client.post(f"/api/goals/{goal['id']}/progress", json={"progress": 50})
    assert res.status_code == 400
    assert any("linked habits" in e for e in res.get_json()["errors"])


# ---------------------------------------------------------------------------
# Milestones
# ---------------------------------------------------------------------------
def _goal_with_milestones(client, count=2):
    goal = _create_goal(client)
    ids = []
    for i in range(count):
        res = client.post(
            f"/api/goals/{goal['id']}/milestones",
            json={"title": f"Step {i + 1}"},
        )
        assert res.status_code == 201
        ids.append(res.get_json()["milestone"]["id"])
    return goal, ids


def test_create_milestone_assigns_positions(client):
    goal, ids = _goal_with_milestones(client, 3)
    milestones = client.get(
        f"/api/goals/{goal['id']}/milestones"
    ).get_json()["milestones"]
    assert [m["position"] for m in milestones] == [0, 1, 2]


def test_complete_milestone_sets_completed_at(client):
    goal, ids = _goal_with_milestones(client, 1)
    res = client.post(f"/api/goals/{goal['id']}/milestones/{ids[0]}/complete")
    assert res.status_code == 200
    ms = res.get_json()["milestone"]
    assert ms["is_completed"] is True
    assert ms["completed_at"] is not None

    # Toggling back clears it.
    res = client.post(f"/api/goals/{goal['id']}/milestones/{ids[0]}/complete")
    assert res.get_json()["milestone"]["is_completed"] is False
    assert res.get_json()["milestone"]["completed_at"] is None


def test_goal_completion_blocked_by_open_milestone(client):
    goal, ids = _goal_with_milestones(client, 2)
    client.post(f"/api/goals/{goal['id']}/milestones/{ids[0]}/complete")

    res = client.patch(
        f"/api/goals/{goal['id']}",
        json={
            "title": goal["title"],
            "start_date": goal["start_date"],
            "deadline": goal["deadline"],
            "priority": "high",
            "progress_mode": "manual",
            "manual_progress": 100,
            "status": "completed",
        },
    )
    assert res.status_code == 400
    assert any("milestone" in e.lower() for e in res.get_json()["errors"])

    # Complete the second one -> now completion is allowed.
    client.post(f"/api/goals/{goal['id']}/milestones/{ids[1]}/complete")
    res = client.patch(
        f"/api/goals/{goal['id']}",
        json={
            "title": goal["title"],
            "start_date": goal["start_date"],
            "deadline": goal["deadline"],
            "priority": "high",
            "progress_mode": "manual",
            "manual_progress": 100,
            "status": "completed",
        },
    )
    assert res.status_code == 200
    assert res.get_json()["goal"]["status"] == "completed"


def test_milestone_stats_in_goal_payload(client):
    goal, ids = _goal_with_milestones(client, 4)
    client.post(f"/api/goals/{goal['id']}/milestones/{ids[0]}/complete")
    client.post(f"/api/goals/{goal['id']}/milestones/{ids[1]}/complete")
    fresh = client.get("/api/goals").get_json()["goals"][0]
    stats = fresh["milestones"]
    assert stats["total"] == 4
    assert stats["completed"] == 2
    assert stats["percent"] == 50.0


def test_reorder_milestones(client):
    goal, ids = _goal_with_milestones(client, 3)
    res = client.post(
        f"/api/goals/{goal['id']}/milestones/reorder",
        json={"ordered_ids": [ids[2], ids[0], ids[1]]},
    )
    assert res.status_code == 200
    milestones = res.get_json()["milestones"]
    assert [m["id"] for m in milestones] == [ids[2], ids[0], ids[1]]
    assert [m["position"] for m in milestones] == [0, 1, 2]


def test_reorder_rejects_foreign_ids(client):
    goal_a, _ = _goal_with_milestones(client, 1)
    goal_b, ids_b = _goal_with_milestones(client, 1)
    res = client.post(
        f"/api/goals/{goal_a['id']}/milestones/reorder",
        json={"ordered_ids": ids_b},
    )
    assert res.status_code == 400


def test_delete_milestone(client):
    goal, ids = _goal_with_milestones(client, 2)
    res = client.request(
        "DELETE", f"/api/goals/{goal['id']}/milestones/{ids[0]}", json={}
    )
    assert res.status_code == 200
    remaining = client.get(
        f"/api/goals/{goal['id']}/milestones"
    ).get_json()["milestones"]
    assert len(remaining) == 1


def test_milestone_overdue_derived(client):
    goal = _create_goal(client)
    res = client.post(
        f"/api/goals/{goal['id']}/milestones",
        json={"title": "Late", "deadline": (TODAY - timedelta(days=2)).isoformat()},
    )
    assert res.get_json()["milestone"]["is_overdue"] is True


def test_goal_history_lists_milestone_completions(client):
    goal, ids = _goal_with_milestones(client, 2)
    client.post(f"/api/goals/{goal['id']}/milestones/{ids[0]}/complete")
    history = client.get(f"/api/goals/{goal['id']}/history").get_json()["history"]
    kinds = [h["kind"] for h in history]
    assert "created" in kinds
    assert "milestone_completed" in kinds


def test_cascading_delete_removes_milestones(client, db):
    from sqlalchemy import select

    from app.models.milestone import Milestone

    goal, ids = _goal_with_milestones(client, 2)
    client.request("DELETE", f"/api/goals/{goal['id']}", json={"confirm": True})
    remaining = list(db.scalars(select(Milestone)))
    assert remaining == []


# ---------------------------------------------------------------------------
# Cross-goal listing (GET /api/milestones) — powers the /milestones page
# ---------------------------------------------------------------------------
def test_list_all_milestones_groups_by_goal(client):
    goal_a, ids_a = _goal_with_milestones(client, 2)
    goal_b, ids_b = _goal_with_milestones(client, 1)

    res = client.get("/api/milestones")
    assert res.status_code == 200
    payload = res.get_json()
    assert payload["summary"] == {
        "total": 3,
        "completed": 0,
        "open": 3,
        "overdue": 0,
        "due_soon": 0,
        "goals": 2,
    }
    # Every row carries its goal's context for grouping without a 2nd request.
    assert {m["goal_id"] for m in payload["milestones"]} == {
        goal_a["id"],
        goal_b["id"],
    }
    assert all(m["goal_title"] for m in payload["milestones"])
    assert all(m["goal_status"] in ("not_started", "in_progress", "completed",
                                    "paused", "cancelled")
               for m in payload["milestones"])
    assert all("goal_is_archived" in m for m in payload["milestones"])


def test_list_all_milestones_status_filters(client):
    goal, ids = _goal_with_milestones(client, 3)
    client.post(f"/api/goals/{goal['id']}/milestones/{ids[0]}/complete")

    def _titles(status):
        return {
            m["title"]
            for m in client.get(f"/api/milestones?status={status}").get_json()[
                "milestones"
            ]
        }

    assert _titles("all") == {"Step 1", "Step 2", "Step 3"}
    assert _titles("completed") == {"Step 1"}
    assert _titles("open") == {"Step 2", "Step 3"}


def test_list_all_milestones_overdue_and_due_soon(client):
    goal = _create_goal(client)
    past = (TODAY - timedelta(days=2)).isoformat()
    soon = (TODAY + timedelta(days=3)).isoformat()
    far = (TODAY + timedelta(days=60)).isoformat()
    for title, deadline in (("late", past), ("soon", soon), ("later", far)):
        res = client.post(
            f"/api/goals/{goal['id']}/milestones",
            json={"title": title, "deadline": deadline},
        )
        assert res.status_code == 201, res.get_json()

    def _titles(status):
        return {
            m["title"]
            for m in client.get(f"/api/milestones?status={status}").get_json()[
                "milestones"
            ]
        }

    assert _titles("overdue") == {"late"}
    assert _titles("due_soon") == {"soon"}
    summary = client.get("/api/milestones").get_json()["summary"]
    assert summary["overdue"] == 1
    assert summary["due_soon"] == 1


def test_list_all_milestones_hides_archived_goals(client):
    goal, ids = _goal_with_milestones(client, 1)
    client.post(f"/api/goals/{goal['id']}/archive", json={})

    assert client.get("/api/milestones").get_json()["milestones"] == []
    res = client.get("/api/milestones?include_archived=true")
    assert len(res.get_json()["milestones"]) == 1


def test_list_all_milestones_sorts_and_rejects_bad_params(client):
    goal, ids = _goal_with_milestones(client, 2)

    by_title = client.get("/api/milestones?sort=title").get_json()["milestones"]
    assert [m["title"] for m in by_title] == ["Step 1", "Step 2"]

    assert client.get("/api/milestones?status=nope").status_code == 400
    assert client.get("/api/milestones?sort=nope").status_code == 400

    only = client.get(f"/api/milestones?goal_id={goal['id']}").get_json()[
        "milestones"
    ]
    assert len(only) == 2


# ---------------------------------------------------------------------------
# In-place status control (POST /api/goals/{id}/status) — powers the pill on
# every goal card and the status select in the edit modal.
# ---------------------------------------------------------------------------
def test_status_endpoint_changes_status(client):
    goal = _create_goal(client)

    res = client.post(f"/api/goals/{goal['id']}/status", json={"status": "paused"})
    assert res.status_code == 200, res.get_json()
    assert res.get_json()["goal"]["status"] == "paused"

    listed = client.get("/api/goals").get_json()["goals"]
    assert next(g for g in listed if g["id"] == goal["id"])["status"] == "paused"


def test_status_endpoint_accepts_every_documented_status(client):
    goal = _create_goal(client)
    for status in ("in_progress", "paused", "cancelled", "not_started",
                   "completed"):
        res = client.post(
            f"/api/goals/{goal['id']}/status", json={"status": status}
        )
        assert res.status_code == 200, res.get_json()
        assert res.get_json()["goal"]["status"] == status


def test_status_endpoint_rejects_unknown_status(client):
    goal = _create_goal(client)
    res = client.post(f"/api/goals/{goal['id']}/status", json={"status": "done"})
    assert res.status_code == 400
    assert "errors" in res.get_json()


def test_status_endpoint_missing_body_is_rejected(client):
    goal = _create_goal(client)
    res = client.post(f"/api/goals/{goal['id']}/status", json={})
    assert res.status_code == 400
    assert "errors" in res.get_json()


def test_status_completed_requires_every_milestone(client):
    goal, ids = _goal_with_milestones(client, 2)

    res = client.post(
        f"/api/goals/{goal['id']}/status", json={"status": "completed"}
    )
    assert res.status_code == 400
    assert "milestone" in res.get_json()["errors"][0].lower()
    # The failed attempt must not have changed anything.
    assert client.get("/api/goals").get_json()["goals"][0]["status"] == (
        "not_started"
    )

    for mid in ids:
        assert client.post(
            f"/api/goals/{goal['id']}/milestones/{mid}/complete"
        ).status_code == 200

    res = client.post(
        f"/api/goals/{goal['id']}/status", json={"status": "completed"}
    )
    assert res.status_code == 200, res.get_json()
    assert res.get_json()["goal"]["status"] == "completed"


def test_status_endpoint_unknown_goal(client):
    res = client.post("/api/goals/999999/status", json={"status": "paused"})
    assert res.status_code == 404
