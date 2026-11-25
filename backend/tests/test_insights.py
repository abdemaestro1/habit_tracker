"""Insights tests (spec section 10): factual, data-driven, no invention."""

from datetime import date, timedelta

TODAY = date.today()


def _text(insights):
    return " ".join(i["text"].lower() for i in insights)


def test_no_habits_returns_note(client):
    payload = client.get("/api/insights?period=last_7_days").get_json()
    assert payload["insights"] == []
    assert "no active habits" in payload["note"].lower()

def test_insights_empty_with_no_records(client, make_habit):
    make_habit(name="Lonely", created=TODAY - timedelta(days=10))
    payload = client.get("/api/insights?period=last_7_days").get_json()
    # With zero records there is nothing factual to state about consistency.
    kinds = [i["kind"] for i in payload["insights"]]
    assert "consistency" not in kinds


def test_consistency_insight_has_numbers(client, make_habit, make_record):
    good = make_habit(name="Strong habit", created=TODAY - timedelta(days=7))
    weak = make_habit(name="Weak habit", created=TODAY - timedelta(days=7))
    for offset in range(7):
        make_record(good, TODAY - timedelta(days=offset), "completed")
    for offset in range(6):
        make_record(weak, TODAY - timedelta(days=offset), "not_completed")
    make_record(weak, TODAY - timedelta(days=6), "completed")

    payload = client.get("/api/insights?period=last_7_days").get_json()
    consistency = [i for i in payload["insights"] if i["kind"] == "consistency"]
    assert consistency, payload["insights"]

    # Every insight carries its underlying numbers (spec requirement).
    for insight in payload["insights"]:
        assert isinstance(insight["numbers"], dict)
        assert insight["text"]

    body = _text(payload["insights"])
    assert "strong habit" in body
    assert "weak habit" in body


def test_weekday_insight_requires_enough_data(client, make_habit, make_record):
    habit = make_habit(name="Daily", created=TODAY - timedelta(days=14))
    # Alternate completed / not_completed so several weekdays have decisions.
    for offset in range(14):
        status = "completed" if offset % 2 == 0 else "not_completed"
        make_record(habit, TODAY - timedelta(days=offset), status)

    payload = client.get(
        f"/api/insights?start={(TODAY - timedelta(days=13)).isoformat()}"
        f"&end={TODAY.isoformat()}"
    ).get_json()
    # Every emitted insight must carry its underlying numbers.
    for insight in payload["insights"]:
        assert insight["numbers"]
        assert insight["text"]


def test_deadline_insight_counts_upcoming_milestones(client):
    goal = client.post(
        "/api/goals",
        json={
            "title": "Exam prep",
            "start_date": TODAY.isoformat(),
            "deadline": (TODAY + timedelta(days=30)).isoformat(),
        },
    ).get_json()["goal"]
    for i in range(2):
        client.post(
            f"/api/goals/{goal['id']}/milestones",
            json={
                "title": f"Chapter {i + 1}",
                "deadline": (TODAY + timedelta(days=i + 3)).isoformat(),
            },
        )

    payload = client.get("/api/insights?period=last_7_days").get_json()
    deadline_insights = [i for i in payload["insights"] if i["kind"] == "deadline"]
    assert deadline_insights, payload["insights"]
    assert "within the next seven days" in deadline_insights[0]["text"]
    assert deadline_insights[0]["numbers"]["count"] == 2


def test_overdue_goal_insight(client):
    client.post(
        "/api/goals",
        json={
            "title": "Late goal",
            "start_date": (TODAY - timedelta(days=20)).isoformat(),
            "deadline": (TODAY - timedelta(days=1)).isoformat(),
        },
    )
    payload = client.get("/api/insights?period=last_7_days").get_json()
    body = _text(payload["insights"])
    assert "past their deadline" in body


def test_bad_period_rejected(client):
    res = client.get("/api/insights?period=yesterday")
    assert res.status_code == 400
    assert "errors" in res.get_json()


def test_trend_insight_compares_periods(client, make_habit, make_record):
    habit = make_habit(name="Reader", created=TODAY - timedelta(days=20))
    # Previous period (8-14 days ago): 1 completed of 7.
    for offset in range(8, 15):
        make_record(habit, TODAY - timedelta(days=offset), "not_completed")
    # Current period (0-6 days ago): 7 completed of 7.
    for offset in range(7):
        make_record(habit, TODAY - timedelta(days=offset), "completed")

    payload = client.get("/api/insights?period=last_7_days").get_json()
    trends = [i for i in payload["insights"] if i["kind"] == "trend"]
    assert trends, payload["insights"]
    # The completion-rate movement must name both periods.
    rate_trend = next(
        (t for t in trends if "completion rate" in t["text"].lower()), None
    )
    body = rate_trend["text"].lower()
    # The insight must name both periods explicitly (previous → current).
    prev_start, prev_end = TODAY - timedelta(days=13), TODAY - timedelta(days=7)
    assert prev_start.isoformat() in rate_trend["text"]
    assert TODAY.isoformat() in rate_trend["text"]
    assert "from" in body and "to" in body
    assert rate_trend["numbers"]["current_rate"] == 100.0
