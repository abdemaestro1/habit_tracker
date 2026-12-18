"""End-to-end browser tests for the new Next.js + FastAPI stack (Playwright).

Covers the critical paths named in the project spec plus the habit
feature set:

  1. Tracker CRUD      — create a habit, record it (the amount typed decides
                         Done vs Half), change it, verify the record survives
                         a page reload, then delete it.
  2. Goal + milestone  — create a goal, add milestones, complete one, check
                         that progress is NOT auto-completed, then delete.
  3. Reminder tick     — create a due reminder, tick the scheduler, assert a
                         notification appears exactly once (dedup on re-tick).
  4. Calendar view     — the month grid renders with the expected events,
                         and the advanced controls (auto range fetch,
                         legend filter, event/day modals, list view,
                         jump-to-date) behave.
  5. Habit features    — the modal always opens empty, priority + partitions
                         persist, cards group by schedule period, and part
                         chips derive done / half / missed.
  6. Shell + status    — every nav link is reachable in the narrow-window
                         top bar, the goal status pill round-trips through
                         the API (and `Completed` stays locked behind open
                         milestones), and /milestones renders.

Design notes
------------
* Uses the *installed* Microsoft Edge (``channel="msedge"``) — no browser
  download, same approach as the legacy ``scripts/e2e_smoke.py``.
* **Non-destructive.** It never calls the global settings/reset endpoint:
  the database holds imported user data. Every entity it creates carries a
  unique ``E2E <tag> <timestamp>`` name and is removed again at the end, so
  the suite is safe to run against a populated database.
* Assertions are scoped to those uniquely-named entities, so pre-existing
  data cannot make a check pass or fail by accident.

Run (both servers must already be up):

    # terminal 1 — API on :8000, frontend on :3000
    python scripts/e2e_frontend.py

Exit codes: 0 = all checks passed, 1 = at least one failure.
"""

from __future__ import annotations

import json
import sys
import time
import urllib.request
from datetime import date, timedelta

from playwright.sync_api import sync_playwright

# `localhost` (not 127.0.0.1) is the origin the backend allowlists — see
# ACTIONLOG_FRONTEND_ORIGIN. Using the IP would trip CORS and hang every page.
WEB = "http://localhost:3000"
API = "http://127.0.0.1:8000"
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

# Unique per run so a leftover row from a crashed run never matches.
TAG = f"{int(time.time())}"

console_errors: list[str] = []
page_errors: list[str] = []
failed_requests: list[str] = []
failures: list[str] = []

# Failing requests a test *deliberately* provokes, matched by substring
# against the recorded responses. The suite asserts on them, so they must not
# also be reported as "unexpected JavaScript errors".
expected_failures: list[str] = []


def check(label: str, condition: bool, detail="") -> None:
    print(f"[{'PASS' if condition else 'FAIL'}] {label}"
          + (f" - {detail}" if detail else ""))
    if not condition:
        failures.append(label)


def http(path: str, method: str = "GET", body=None):
    """Tiny JSON client for the API (used for setup + cleanup only)."""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        API + path,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        raw = resp.read()
        try:
            return resp.status, json.loads(raw or b"{}")
        except ValueError:
            return resp.status, raw


# ---------------------------------------------------------------------------
# UI helpers
# ---------------------------------------------------------------------------
def tracker_row(page, name: str):
    """The tracker card for habit `name` (walks up from its title span)."""
    return page.locator(
        f"//span[normalize-space()={json.dumps(name)}]"
        f"/ancestor::div[contains(@class, 'rounded-xl')][1]"
    )


def card_with(page, heading: str, button: str):
    """Nearest ancestor card of a heading that also contains `button`.

    Naive `locator("div", has=heading).last` resolves to the innermost
    wrapper *around the heading*, which does not hold the action buttons —
    so walk up to the first ancestor that contains the button too.
    """
    return page.locator(
        f"//h3[normalize-space()={json.dumps(heading)}]"
        f"/ancestor::div[.//button[normalize-space()={json.dumps(button)}]][1]"
    )


def open_modal(page, trigger_text: str, aria_label: str):
    """Click a `+ New …` button and wait for the modal to open."""
    page.get_by_role("button", name=trigger_text, exact=True).first.click()
    page.wait_for_selector(f'[role="dialog"][aria-label="{aria_label}"]')
    return page.locator(f'[role="dialog"][aria-label="{aria_label}"]')


def fill_checked(page, selector: str, value: str) -> None:
    """Fill a field and assert the value actually landed in React state.

    A controlled input can silently miss an early fill (e.g. before
    hydration), which would otherwise show up as an inexplicable
    'form stayed open' timeout far from the real cause.
    """
    page.fill(selector, value)
    actual = page.locator(selector).input_value()
    if actual != value:
        raise AssertionError(
            f"fill({selector}) did not register: expected {value!r}, got {actual!r}"
        )


def wait_value(page, box, expected: str, timeout_ms: int = 5000) -> str:
    """Poll a controlled input until it shows `expected`.

    React re-renders (and rewrites a controlled input) asynchronously, so a
    single read can catch the value from the previous render.
    """
    deadline = time.time() + timeout_ms / 1000
    value = box.input_value()
    while value != expected and time.time() < deadline:
        page.wait_for_timeout(100)
        value = box.input_value()
    return value


def close_modal_or_explain(page, what: str) -> None:
    """Wait for the modal to close; if it stays open, report the toast."""
    try:
        page.wait_for_selector('[role="dialog"]', state="detached", timeout=15000)
    except Exception:
        toasts = page.locator('[aria-live="polite"] span.leading-snug').all_inner_texts()
        raise AssertionError(
            f"{what}: modal stayed open; toasts={toasts}"
        ) from None


def confirm_delete(page):
    """Click the confirm button inside the open ConfirmDialog."""
    dialog = page.locator('[role="dialog"]')
    dialog.get_by_role("button", name="Delete", exact=True).click()
    page.wait_for_selector('[role="dialog"]', state="detached")


# ---------------------------------------------------------------------------
# 1. Tracker CRUD
# ---------------------------------------------------------------------------
def test_tracker_crud(page) -> str:
    name = f"E2E CRUD {TAG}"
    print(f"\n--- tracker CRUD: {name} ---")

    # --- create the habit through the UI --------------------------------
    # A *count* habit (not boolean) so the row always renders its status
    # chip and a value field — boolean rows only show the chip when notes
    # exist, which would make the assertions below ambiguous.
    page.goto(f"{WEB}/habits")
    page.wait_for_load_state("networkidle")
    open_modal(page, "+ New habit", "New habit")
    fill_checked(page, "#h-name", name)
    page.locator('[role="dialog"] button').filter(
        has_text="Count occurrences"
    ).first.click()
    fill_checked(page, "#h-target", "5")
    fill_checked(page, "#h-unit", "reps")
    page.locator('[role="dialog"] button[type="submit"]').click()
    close_modal_or_explain(page, "create habit")
    page.get_by_role("heading", name=name).wait_for()
    check("habit created and listed", True)

    # --- record it in the tracker ---------------------------------------
    page.goto(f"{WEB}/tracker")
    row = tracker_row(page, name)
    row.wait_for(timeout=15000)
    row.locator('button[title="Completed"]').click()
    row.get_by_text("Completed", exact=True).wait_for(timeout=15000)
    check("tracker records completion", True)

    # --- a habit with a target always shows the amount box ---------------
    # "Done" stores the full target in it, and the amount typed there
    # decides Done vs Half when it is saved (checked further down).
    value_box = row.get_by_placeholder("of 5")
    check("target habit always shows the amount box", value_box.count() == 1)
    check("done stores the full target in the amount box",
          wait_value(page, value_box, "5") == "5",
          value_box.input_value())

    # --- it survives a reload (server-side persistence) -----------------
    page.reload()
    row = tracker_row(page, name)
    row.wait_for(timeout=15000)
    row.get_by_text("Completed", exact=True).wait_for()
    check("record persists across reload", True)

    # --- "half done" asks how much of the target -------------------------
    value_box = row.get_by_placeholder("of 5")
    row.locator('button[title="Half done"]').click()
    value_box.wait_for(timeout=15000)
    # A full target left over from "Done" is cleared: it is not a partial.
    check("half done clears the full target from the box",
          wait_value(page, value_box, "") == "", value_box.input_value())
    value_box.fill("3")
    value_box.press("Enter")
    page.wait_for_timeout(1200)
    row.get_by_text("Half done", exact=True).wait_for(timeout=15000)
    check("half done asks for the amount", True)

    _, tracker = http(f"/api/tracker?date={date.today().isoformat()}")
    rec = record_for(tracker, name)
    check("partial amount stored against the half-done status",
          bool(rec) and rec["status"] == "half_done" and rec["value"] == 3.0,
          rec and f"{rec['status']} value={rec['value']}")

    # --- the amount decides the status on save ---------------------------
    value_box.fill("7")  # over the target (5) → Done, amount kept
    value_box.press("Enter")
    row.get_by_text("Completed", exact=True).wait_for(timeout=15000)
    _, tracker = http(f"/api/tracker?date={date.today().isoformat()}")
    rec = record_for(tracker, name)
    check("amount over the target saves as Done",
          bool(rec) and rec["status"] == "completed" and rec["value"] == 7.0,
          rec and f"{rec['status']} value={rec['value']}")

    value_box.fill("3")  # under the target → Half
    value_box.press("Enter")
    row.get_by_text("Half done", exact=True).wait_for(timeout=15000)
    _, tracker = http(f"/api/tracker?date={date.today().isoformat()}")
    rec = record_for(tracker, name)
    check("amount under the target saves as Half",
          bool(rec) and rec["status"] == "half_done" and rec["value"] == 3.0,
          rec and f"{rec['status']} value={rec['value']}")

    # --- change the status ----------------------------------------------
    row.locator('button[title="Not completed"]').click()
    row.get_by_text("Not completed", exact=True).wait_for(timeout=15000)
    check("status can be changed to not completed", True)

    row.locator('button[title="Skipped"]').click()
    row.get_by_text("Skipped", exact=True).wait_for(timeout=15000)
    check("status can be changed to skipped", True)

    # --- the record really is in the API --------------------------------
    _, tracker = http(f"/api/tracker?date={date.today().isoformat()}")
    mine = [h for h in tracker["habits"] if h["habit"]["name"] == name]
    record = mine[0]["record"] if mine else None
    stored = record["status"] if record else None
    check("API returns the stored status", stored == "skipped", stored)

    # --- delete the habit (cascade removes the record) -------------------
    page.goto(f"{WEB}/habits")
    card = card_with(page, name, "Delete")
    card.get_by_role("button", name="Delete", exact=True).click()
    confirm_delete(page)
    page.wait_for_selector(f'h3:text-is("{name}")', state="detached", timeout=15000)
    check("habit deleted", True)

    _, after = http("/api/habits")
    gone = all(h["name"] != name for h in after["habits"])
    check("deleted habit gone from API", gone)
    return name


# ---------------------------------------------------------------------------
# 2. Habit features — modal reset, priority, partitions, grouping
# ---------------------------------------------------------------------------
def record_for(tracker: dict, name: str):
    """The tracker record for habit `name`, or None."""
    mine = [h for h in tracker["habits"] if h["habit"]["name"] == name]
    return mine[0]["record"] if mine else None


def test_habit_features(page) -> str:
    name = f"E2E HABIT {TAG}"
    parts = ("FAJR", "DOHR", "ASR", "MA8REB", "ISHA")
    today = date.today().isoformat()
    print(f"\n--- habit features: {name} ---")

    page.goto(f"{WEB}/habits")
    page.wait_for_load_state("networkidle")

    # --- the modal always opens empty (no stale draft from last time) ---
    open_modal(page, "+ New habit", "New habit")
    page.fill("#h-name", "stale draft that must not survive")
    page.locator('[role="dialog"] button', has_text="Cancel").first.click()
    page.wait_for_selector('[role="dialog"]', state="detached")
    open_modal(page, "+ New habit", "New habit")
    stale = page.locator("#h-name").input_value()
    check("new habit modal opens empty", stale == "", repr(stale))
    page.locator('[role="dialog"] button', has_text="Cancel").first.click()
    page.wait_for_selector('[role="dialog"]', state="detached")

    # --- create with a priority and five partitions ---------------------
    open_modal(page, "+ New habit", "New habit")
    fill_checked(page, "#h-name", name)
    page.select_option("#h-priority", "urgent")
    for i, part in enumerate(parts, start=1):
        page.get_by_role("button", name="+ Add part").click()
        page.locator(f'[aria-label="Part {i}"]').fill(part)
    page.locator('[role="dialog"] button[type="submit"]').click()
    close_modal_or_explain(page, "create habit")
    page.get_by_role("heading", name=name).wait_for(timeout=15000)
    check("habit with priority + partitions created", True)

    _, habits = http("/api/habits")
    mine = [h for h in habits["habits"] if h["name"] == name]
    check("priority persisted", bool(mine) and mine[0]["priority"] == "urgent",
          mine and mine[0].get("priority"))
    check("partitions persisted", bool(mine) and mine[0]["parts"] == list(parts),
          mine and mine[0].get("parts"))

    # --- card shows the badge + chips, grouped under "Every day" ---------
    card = card_with(page, name, "Edit")
    check("priority badge on the card",
          card.get_by_text("Urgent", exact=True).count() > 0)
    check("partition chips on the card",
          card.get_by_text("FAJR", exact=True).count() > 0)
    check("cards grouped by schedule period",
          page.get_by_role("heading", name="Every day").count() > 0)

    # --- editing prefills, and the next "new" is still empty -------------
    card.get_by_role("button", name="Edit").click()
    page.wait_for_selector('[role="dialog"][aria-label="Edit habit"]')
    check("edit modal prefills the name",
          page.locator("#h-name").input_value() == name)
    check("edit modal prefills the priority",
          page.locator("#h-priority").input_value() == "urgent")
    page.locator('[role="dialog"] button', has_text="Cancel").first.click()
    page.wait_for_selector('[role="dialog"]', state="detached")
    open_modal(page, "+ New habit", "New habit")
    check("new habit modal empty after editing",
          page.locator("#h-name").input_value() == "")
    page.locator('[role="dialog"] button', has_text="Cancel").first.click()
    page.wait_for_selector('[role="dialog"]', state="detached")

    # --- parts derive done / half / missed ------------------------------
    page.goto(f"{WEB}/tracker")
    row = tracker_row(page, name)
    row.wait_for(timeout=15000)
    check("half-done button hidden for partitioned habits",
          row.locator('button[title="Half done"]').count() == 0)

    row.locator('button[title="Not done: FAJR"]').click()
    row.locator('button[title="Done: FAJR"]').wait_for(timeout=15000)
    page.wait_for_timeout(900)
    _, tracker = http(f"/api/tracker?date={today}")
    rec = record_for(tracker, name)
    check("one of five parts -> half done at 20%",
          bool(rec) and rec["status"] == "half_done" and rec["value"] == 20.0,
          rec and f"{rec['status']} value={rec['value']}")

    for part in parts[1:]:
        row.locator(f'button[title="Not done: {part}"]').click()
        row.locator(f'button[title="Done: {part}"]').wait_for(timeout=15000)
    page.wait_for_timeout(900)
    _, tracker = http(f"/api/tracker?date={today}")
    rec = record_for(tracker, name)
    check("all five parts -> completed at 100%",
          bool(rec) and rec["status"] == "completed" and rec["value"] == 100.0,
          rec and f"{rec['status']} value={rec['value']}")

    for part in parts:
        row.locator(f'button[title="Done: {part}"]').click()
        row.locator(f'button[title="Not done: {part}"]').wait_for(timeout=15000)
    page.wait_for_timeout(900)
    _, tracker = http(f"/api/tracker?date={today}")
    rec = record_for(tracker, name)
    check("no parts -> not completed",
          bool(rec) and rec["status"] == "not_completed",
          rec and rec["status"])

    # --- the Done button fills in every part ----------------------------
    row.locator('button[title="Completed"]').click()
    row.get_by_text("Completed", exact=True).wait_for(timeout=15000)
    page.wait_for_timeout(900)
    _, tracker = http(f"/api/tracker?date={today}")
    rec = record_for(tracker, name)
    check("Done ticks every partition",
          bool(rec) and rec["status"] == "completed"
          and rec["parts_done"] == list(parts),
          rec and f"{rec['status']} parts={rec['parts_done']}")

    # --- cleanup: delete the habit (cascades its record) ----------------
    page.goto(f"{WEB}/habits")
    card = card_with(page, name, "Delete")
    card.get_by_role("button", name="Delete", exact=True).click()
    confirm_delete(page)
    page.wait_for_selector(f'h3:text-is("{name}")', state="detached", timeout=15000)
    _, after = http("/api/habits")
    check("habit features cleanup complete",
          all(h["name"] != name for h in after["habits"]))
    return name


# ---------------------------------------------------------------------------
# 3. Goal + milestone flow
# ---------------------------------------------------------------------------
def test_goal_milestones(page) -> str:
    title = f"E2E Goal {TAG}"
    print(f"\n--- goal + milestones: {title} ---")

    page.goto(f"{WEB}/goals")
    page.wait_for_load_state("networkidle")
    open_modal(page, "+ New goal", "New goal")
    fill_checked(page, "#g-title", title)
    page.fill("#g-desc", "Created by the E2E suite")
    page.locator('[role="dialog"] button[type="submit"]').click()
    close_modal_or_explain(page, "create goal")
    page.get_by_role("heading", name=title).wait_for(timeout=15000)
    check("goal created and listed", True)

    # --- add two milestones --------------------------------------------
    # Anchor on "Edit" (its label never changes); "Milestones" relabels to
    # "Hide details" once expanded, which would break a lazy locator.
    card = card_with(page, title, "Edit")
    card.get_by_role("button", name="Milestones", exact=True).click()

    add = card.get_by_placeholder("New milestone title")
    add.wait_for(timeout=15000)
    for step in ("First step", "Second step"):
        add.fill(step)
        card.get_by_role("button", name="Add", exact=True).click()
        card.get_by_text(step, exact=True).wait_for(timeout=15000)
    check("two milestones added", card.locator('li').count() >= 2,
          f"{card.locator('li').count()} listed")

    # --- complete the first one -----------------------------------------
    first = card.locator("li", has=page.get_by_text("First step", exact=True)).first
    first.get_by_role("button", name="Mark complete").click()
    page.wait_for_timeout(800)
    # Milestone count on the goal card should read 1/2.
    card.get_by_text("1/2").wait_for(timeout=15000)
    check("milestone completion reflected as 1/2", True)

    # --- completion must NOT auto-close the goal -------------------------
    _, goals = http("/api/goals")
    mine = [g for g in goals["goals"] if g["title"] == title]
    status = mine[0]["status"] if mine else None
    progress = mine[0]["progress"] if mine else None
    check("goal not auto-completed at partial progress",
          status == "not_started", f"status={status} progress={progress}")

    # --- manual progress still works, but never completes by itself ------
    card.get_by_role("button", name="Edit").click()
    page.wait_for_selector('[role="dialog"][aria-label="Edit goal"]')
    page.fill("#g-progress", "100")
    page.locator('[role="dialog"] button[type="submit"]').click()
    close_modal_or_explain(page, "edit goal")
    _, goals = http("/api/goals")
    mine = [g for g in goals["goals"] if g["title"] == title]
    check("100% progress does not auto-complete",
          mine and mine[0]["status"] == "not_started",
          mine[0]["status"] if mine else "missing")

    # --- delete the goal (cascades to its milestones) --------------------
    card.get_by_role("button", name="Delete", exact=True).click()
    confirm_delete(page)
    page.wait_for_selector(f'h3:text-is("{title}")', state="detached", timeout=15000)
    check("goal deleted", True)

    _, after = http("/api/goals")
    check("deleted goal gone from API",
          all(g["title"] != title for g in after["goals"]))
    return title


# ---------------------------------------------------------------------------
# 4. Reminder tick
# ---------------------------------------------------------------------------
def test_reminder_tick(page) -> str:
    title = f"E2E Reminder {TAG}"
    today = date.today().isoformat()
    print(f"\n--- reminder tick: {title} ---")

    page.goto(f"{WEB}/notifications")
    page.wait_for_load_state("networkidle")
    open_modal(page, "+ New reminder", "New reminder")
    fill_checked(page, "#r-title", title)
    page.fill("#r-date", today)   # one-time reminder: date is required
    page.fill("#r-time", "00:00")  # already past -> due on the next tick
    page.locator('[role="dialog"] button[type="submit"]').click()
    close_modal_or_explain(page, "create reminder")
    page.get_by_text(title, exact=True).first.wait_for(timeout=15000)
    check("reminder created and listed", True)

    # --- tick the scheduler ---------------------------------------------
    page.get_by_role("button", name="Check now").click()
    page.wait_for_timeout(1200)

    _, notes = http("/api/notifications")
    hits = [n for n in notes["notifications"] if n["title"] == title]
    check("tick produces a notification", len(hits) == 1, f"{len(hits)} found")

    # --- the feed shows it -----------------------------------------------
    page.reload()
    page.get_by_text(title, exact=True).first.wait_for(timeout=15000)
    check("notification appears in the feed", True)

    # --- a one-time reminder completes after firing ----------------------
    _, rems = http("/api/reminders")
    mine = [r for r in rems["reminders"] if r["title"] == title]
    check("one-time reminder marked completed",
          mine and mine[0]["status"] == "completed",
          mine[0]["status"] if mine else "missing")

    # --- re-tick must not duplicate (UNIQUE reminder_id+scheduled_for) ---
    page.get_by_role("button", name="Check now").click()
    page.wait_for_timeout(1200)
    _, notes = http("/api/notifications")
    hits = [n for n in notes["notifications"] if n["title"] == title]
    check("re-tick does not duplicate the notification", len(hits) == 1,
          f"{len(hits)} found")

    # --- cleanup: drop reminder + its notification ------------------------
    for r in mine:
        http(f"/api/reminders/{r['id']}", "DELETE", {"confirm": True})
    for n in hits:
        http(f"/api/notifications/{n['id']}", "DELETE", {"confirm": True})
    _, rems = http("/api/reminders")
    check("reminder cleaned up",
          all(r["title"] != title for r in rems["reminders"]))
    return title


# ---------------------------------------------------------------------------
# 5. Calendar view
# ---------------------------------------------------------------------------
def test_calendar(page) -> str:
    print("\n--- calendar view ---")
    page.goto(f"{WEB}/calendar")
    page.wait_for_load_state("networkidle")

    # FullCalendar must render its month grid.
    page.wait_for_selector(".fc-daygrid-day", timeout=20000)
    cells = page.locator(".fc-daygrid-day").count()
    check("month grid rendered", cells >= 28, f"{cells} day cells")

    # The legend documents all seven event types from the spec.
    legend = page.locator("body").inner_text()
    for kind in ("scheduled", "completed", "missed", "skipped",
                 "goal", "milestone", "reminder"):
        check(f"legend lists '{kind}'", kind in legend)

    # An event must actually be plotted (habit schedules come from the API).
    events = page.locator(".fc-event").count()
    check("calendar shows at least one event", events > 0, f"{events} events")

    # Month navigation works. Anchor on FullCalendar's own class: the
    # accessible name "next" also matches the Next.js dev-tools button.
    before = page.locator(".fc-toolbar-title").inner_text()
    page.locator("button.fc-next-button").click()
    page.wait_for_timeout(900)
    after = page.locator(".fc-toolbar-title").inner_text()
    check("month navigation changes the title", before != after,
          f"{before} -> {after}")

    # The date-range inputs drive /api/calendar.
    page.get_by_label("Range start").fill((date.today() - timedelta(days=10)).isoformat())
    page.wait_for_timeout(900)
    check("range input accepted", True)

    # Panning re-fetches the new range — events must survive the change
    # (the query keeps the previous range's data while the next loads).
    page.locator("button.fc-next-button").click()
    page.wait_for_timeout(1200)
    panned = page.locator(".fc-event").count()
    check("panned month still has events", panned > 0, f"{panned} events")

    # The legend doubles as a type filter (click to hide / show a category).
    group = page.get_by_role("group", name="Filter event types")
    scheduled = group.get_by_role("button", name="scheduled", exact=True)
    before_n = page.locator(".fc-event").count()
    scheduled.click()
    page.wait_for_timeout(600)
    after_n = page.locator(".fc-event").count()
    check("legend entry filters its type", after_n != before_n,
          f"{before_n} -> {after_n}")
    scheduled.click()
    page.wait_for_timeout(400)

    # Clicking an event opens its detail modal.
    page.locator(".fc-event").first.click()
    page.wait_for_timeout(700)
    check("event click opens details",
          page.locator('[role="dialog"][aria-label="Event details"]').count() == 1)
    page.locator(
        '[role="dialog"][aria-label="Event details"] button[aria-label="Close"]'
    ).click()
    page.wait_for_timeout(400)

    # Clicking a bare corner of a day opens that day's summary. FullCalendar
    # suppresses dateClick when the click lands on an event chip, so aim at
    # the cell's edge rather than its middle.
    day_cells = page.locator(".fc-daygrid-day:not(.fc-day-other)")
    box = day_cells.nth(10).bounding_box()
    day_cells.nth(10).click(position={"x": box["width"] - 6, "y": box["height"] - 6})
    page.wait_for_timeout(700)
    check("day click opens a day summary",
          page.locator('[role="dialog"][aria-label^="Day summary"]').count() == 1)
    page.locator(
        '[role="dialog"][aria-label^="Day summary"] button[aria-label="Close"]'
    ).click()
    page.wait_for_timeout(400)

    # The list view and the jump-to-date picker are both reachable.
    page.get_by_role("button", name="list").first.click()
    page.wait_for_timeout(900)
    check("list view renders", page.locator(".fc-list").count() > 0)

    page.get_by_role("button", name="Jump to date").click()
    page.wait_for_timeout(600)
    check("jump-to-date picker opens",
          page.locator('[role="dialog"][aria-label="Jump to date"]').count() == 1)
    page.keyboard.press("Escape")
    page.wait_for_timeout(300)
    return ""


# ---------------------------------------------------------------------------
# 6. Shell + goal status control
# ---------------------------------------------------------------------------
NAV_LABELS = [
    "Dashboard", "Tracker", "Calendar", "Habits", "Goals", "Milestones",
    "Analytics", "Insights", "Reports", "Notifications", "Settings",
]


def test_shell_and_status(page) -> str:
    """Narrow-window top nav, the goal status pill, and the /milestones page.

    These are the three behaviours the regression suite would otherwise not
    cover: the responsive shell (item 2), the in-place status control
    (item 6) and the cross-goal milestones view (item 4).
    """
    print("\n--- shell, goal status, milestones ---")

    # -- responsive shell: every nav link must be reachable when narrow ----
    page.set_viewport_size({"width": 800, "height": 900})
    page.goto(f"{WEB}/tracker")
    page.wait_for_load_state("networkidle")

    top_nav = page.locator('nav[aria-label="Pages"]')
    check("narrow window shows the top nav", top_nav.is_visible())
    missing = [
        label for label in NAV_LABELS
        if top_nav.get_by_role("link", name=label, exact=True).count() == 0
    ]
    check("top nav lists every page", not missing, f"missing: {missing}")

    nav_y = top_nav.bounding_box()["y"]
    main_y = page.locator("main").first.bounding_box()["y"]
    check("top nav sits above the content", nav_y < main_y,
          f"nav y={nav_y}, main y={main_y}")
    check("desktop sidebar hidden when narrow",
          not page.locator('nav[aria-label="Main"]').first.is_visible())

    # -- back to desktop for the rest --------------------------------------
    page.set_viewport_size({"width": 1440, "height": 900})
    page.goto(f"{WEB}/goals")
    page.wait_for_load_state("networkidle")
    check("desktop sidebar visible when wide",
          page.locator('nav[aria-label="Main"]').first.is_visible())

    # -- status control: change it on the card, confirm it reached the API -
    title = f"E2E status {TAG}"
    status, payload = http(
        "/api/goals", "POST",
        {"title": title, "description": "created by the E2E suite",
         "start_date": date.today().isoformat(),
         "deadline": (date.today() + timedelta(days=30)).isoformat()},
    )
    check("status fixture created", status == 201, str(payload))
    goal_id = payload["goal"]["id"]
    try:
        # A milestone makes `completed` legitimately unreachable until it is
        # done — that is the rule this control must not be able to bypass.
        status, ms_payload = http(
            f"/api/goals/{goal_id}/milestones", "POST", {"title": "Step 1"},
        )
        check("status fixture has a milestone", status == 201, str(ms_payload))
        milestone_id = ms_payload["milestone"]["id"]

        page.reload()
        page.wait_for_load_state("networkidle")
        page.wait_for_selector(f'h3:text-is("{title}")', timeout=15000)

        sel = page.get_by_label(f"Status of {title}")
        check("goal card exposes a status control", sel.count() == 1)
        options = sel.locator("option").all_text_contents()
        check("status offers all five states",
              all(o in options for o in
                  ("Not started", "In progress", "Completed", "Paused",
                   "Cancelled")),
              str(options))

        def current_status() -> str | None:
            _, listed = http("/api/goals")
            return next((g["status"] for g in listed["goals"]
                         if g["id"] == goal_id), None)

        sel.select_option("paused")
        page.wait_for_timeout(1500)
        check("status change persisted",
              current_status() == "paused", f"status={current_status()}")

        # An open milestone must keep `completed` out of reach, even from
        # the card control. The API answers 400 — that rejection is the
        # behaviour under test, so register it as expected.
        expected_failures.append(f"/api/goals/{goal_id}/status")
        sel.select_option("completed")
        page.wait_for_timeout(1500)
        check("completed stays locked behind open milestones",
              current_status() == "paused", f"status={current_status()}")

        # Finish the milestone and the same click now goes through.
        http(f"/api/goals/{goal_id}/milestones/{milestone_id}/complete", "POST")
        page.reload()
        page.wait_for_load_state("networkidle")
        page.wait_for_selector(f'h3:text-is("{title}")', timeout=15000)
        page.get_by_label(f"Status of {title}").select_option("completed")
        page.wait_for_timeout(1500)
        check("completed accepted once every milestone is done",
              current_status() == "completed", f"status={current_status()}")
    finally:
        http(f"/api/goals/{goal_id}", "DELETE", {"confirm": True})

    # -- /milestones renders its summary and filters ------------------------
    page.goto(f"{WEB}/milestones")
    page.wait_for_load_state("networkidle")
    body = page.locator("body").inner_text()
    check("milestones summary tiles",
          all(t in body for t in
              ("Milestones", "Open", "Completed", "Overdue", "Due in 7 days",
               "Goals with steps")))
    check("milestones filters present",
          page.get_by_label("Filter by status").count() > 0
          and page.get_by_label("Search milestones").count() > 0
          and page.get_by_label("Sort milestones").count() > 0)
    check("milestones empty state or grouped cards",
          "No milestones yet" in body or "goal" in body.lower())

    return ""


# ---------------------------------------------------------------------------
def main() -> int:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.on(
            "console",
            lambda m: console_errors.append(m.text) if m.type == "error" else None,
        )
        page.on("pageerror", lambda e: page_errors.append(str(e)))
        # Record which URL produced a failing response, so a bare
        # "Failed to load resource … 404" console line can be attributed
        # (and favicon noise filtered) instead of guessed at.
        page.on(
            "response",
            lambda r: failed_requests.append(f"{r.status} {r.url}")
            if r.status >= 400
            else None,
        )

        # Smoke: the app shell and API are reachable.
        page.goto(WEB)
        page.wait_for_load_state("networkidle")
        check("frontend loads", page.locator("nav").count() > 0)
        status, _ = http("/api/health")
        check("backend health endpoint", status == 200)

        try:
            test_tracker_crud(page)
            test_habit_features(page)
            test_goal_milestones(page)
            test_reminder_tick(page)
            test_calendar(page)
            test_shell_and_status(page)
        finally:
            browser.close()

    # Ignore favicon misses, network aborts, and the dev-server HMR socket
    # (Next.js `next dev` speaks a WebSocket the headless profile rejects —
    # that is tooling noise, not an application error).
    def ignorable(e: str) -> bool:
        low = e.lower()
        return (
            "favicon" in low
            or "net::err" in low
            or "_next/hmr" in low
            or "websocket" in low
            or "err_invalid_http_response" in low
        )

    real_errors = [
        e for e in console_errors + page_errors if not ignorable(e)
    ]
    # A bare "Failed to load resource" console line carries no URL; pair it
    # with the recorded failing responses (favicon misses filtered out).
    all_requests = [
        r for r in failed_requests if "favicon" not in r.lower()
    ]
    expected_reqs = [
        r for r in all_requests if any(p in r for p in expected_failures)
    ]
    real_requests = [r for r in all_requests if r not in expected_reqs]

    # Each "Failed to load resource" line maps to one failing request but
    # carries no URL. Treat them as errors unless every failing request was
    # one a test provoked on purpose (and therefore asserted on) — an
    # unexpected failure still shows up in `real_requests` and is reported.
    resource_lines = [e for e in real_errors if "Failed to load resource" in e]
    other_errors = [e for e in real_errors if "Failed to load resource" not in e]
    if resource_lines and real_requests:
        resource_lines_kept: list[str] = resource_lines
    elif resource_lines and expected_reqs:
        resource_lines_kept = []  # all failures were deliberate
    else:
        resource_lines_kept = resource_lines

    attributed = (
        other_errors
        + resource_lines_kept
        + [f"HTTP {r}" for r in real_requests]
    )
    check("no JavaScript errors in console", not attributed, attributed[:5])

    print()
    if failures:
        print(f"{len(failures)} check(s) FAILED:")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("All end-to-end checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
