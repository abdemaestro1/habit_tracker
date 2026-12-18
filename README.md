# ActionLog

**A local-first personal behaviour analytics & habit tracker.**

> "Don't measure how productive you feel. Measure what you actually do."

ActionLog helps you understand your behaviour objectively through recorded actions and historical data: define habits, record them every day, monitor consistency, visualise trends, compare periods, and generate factual reports.

- **100% local** — your data lives in a single SQLite file (`backend/actionlog.db`) on your machine.
- **No account, no cloud, no ads, no analytics, no AI APIs.**
- **No Docker, no database server** — install Python and Node and you are running.
- Every number shown in the UI is computed from your own records.

---

## 1. Features

| Page | What it does |
|---|---|
| **Dashboard** | Active habits, today's progress, completion rate, time invested, consistency streak, weekly overview, 30-day completion trend, 16-week calendar heatmap, recent activity. |
| **Daily Tracker** | Pick any date and record every habit: completed / half done / not completed / skipped, actual values, notes. For habits with a target (minutes, reps, km) the amount box is the record: type what you actually did and it saves itself — **at or above the target as done, below it as half done**. Saves immediately (no page reload), with per-habit history dots for quick editing of previous days. Each row shows the habit's description; `←` / `→` step a day, `T` returns to today, and a fully-completed day earns a confetti burst. |
| **Habits** | Create, edit, archive and delete habits. Four tracking types, custom categories, every-day or selected-weekday schedules, a priority (low → urgent) and optional **partitions** (e.g. PRAY → FAJR / DOHR / ASR / MA8REB / ISHA). Cards are grouped by how often they run. |
| **Calendar** | Advanced month / week / day / list grid plotting scheduled / completed / half done / missed / skipped habits, goals, milestones and reminders, with a date-range filter, click-through detail, week numbers and a jump-to-date picker. |
| **Goals** | Long-term outcomes with milestones and manual or habit-computed progress. **Progress never auto-completes a goal** — reaching 100 % or finishing every milestone never closes it; only an explicit status change does. Every card carries an in-place status control (Not started / In progress / Completed / Paused / Cancelled). |
| **Milestones** | Every milestone of every goal on one screen, grouped by goal with per-goal progress bars, status/sort/search filters and one-click tick-off. |
| **Analytics** | Today / last 7 days / this week / … / custom range. Seven interactive charts plus a per-habit performance table. |
| **Reports** | Factual report for a period: headline numbers, best & weakest habits, most active weekdays, previous-period comparison, observable trends, charts. Print / Save-as-PDF, CSV export, JSON backup. |
| **Notifications & Reminders** | One-time / daily / weekly / monthly reminders with a due-tick scheduler, snooze/dismiss/complete actions, and a notification feed. |

### Tracking types

| Type | Example | Recorded |
|---|---|---|
| **Boolean** | Practice mathematics | completed / not completed |
| **Duration** | Study Python 60 min | actual minutes vs target |
| **Count** | Solve 5 exercises | actual count vs target |
| **Quantity** | Read 20 pages | actual amount + unit vs target |

### Record statuses

| Status | Meaning | In completion rate? |
|---|---|---|
| **Completed** | You performed the whole action (a partitioned habit: every part). | ✅ numerator |
| **Half done** | Partial progress — type the amount and it is picked for you (60 of 100 → half done, 100 of 100 → completed), or it is derived from the parts ticked. | ✅ denominator only |
| **Not completed** | You confirmed it did not happen. | ✅ denominator |
| **Skipped** | Deliberately not attempted. | ❌ reported separately |
| **Not recorded** | No record stored — may just be forgotten. | ❌ reported as missing data |

Unscheduled days are never counted. **Not recording is not the same as failing.**
A *half done* record is a real decision — it counts toward coverage, never toward
the streak, and never toward the completion-rate numerator.

---

## 2. Stack

| Layer | Technology |
|---|---|
| Frontend | **Next.js 16** (App Router, React 19, TanStack Query, Tailwind + FullCalendar) |
| Backend API | **FastAPI** (Python 3.11, SQLAlchemy 2, Pydantic) |
| Database | **SQLite** (single file, `backend/actionlog.db` — created automatically on first run) |
| Migrations | **Alembic** (optional; the app also creates the schema at startup) |
| Tests | **pytest** (backend) + **Playwright** (E2E, installed Edge — no download) |
| Reminders | APScheduler tick loop (naive local datetimes, dedup via `UNIQUE(reminder_id, scheduled_for)`) |

---

## 3. Requirements

- **Node.js 20+** (frontend)
- **Python 3.10+** (tested on 3.11) (backend)

That is all — no Docker, no PostgreSQL, no database server.

---

## 4. Installation & running

### 4.0 Quick start (Windows)

Double-click **`start.bat`** in the project root (or run `npm run dev`).
It starts the API and the web app, then opens
**http://localhost:3000** in your browser.

> **Not the old app.** The legacy Flask app (`python app.py`) still runs on
> port **5000** and is kept only for data comparison. The real app is the
> Next.js one on port **3000** — always use `start.bat`, or the two windows
> it opens ("ActionLog API" / "ActionLog web").

### 4.1 Database

Nothing to install. The database is a single SQLite file at
**`backend/actionlog.db`**, created automatically the first time the API
starts. To back up, copy that file; to reset, delete it (the schema is
rebuilt on the next start).

Point it somewhere else with an env var if you prefer:

```bash
ACTIONLOG_DATABASE_URL=sqlite:///D:/data/actionlog.db
```

### 4.2 Backend

```bash
cd backend
python -m venv .venv
# Windows:  .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

# copy the example env and adjust if needed (optional — sensible defaults)
cp .env.example .env          # Windows: copy .env.example .env

# run the API (port 8000) — the schema is created automatically
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The API is reachable at **http://127.0.0.1:8000** (docs at `/docs`).

### 4.3 Frontend

```bash
cd frontend
npm install
npm run dev                   # http://localhost:3000
```

The frontend talks to the API at `http://localhost:8000` by default. The backend
CORS allowlist is `ACTIONLOG_FRONTEND_ORIGIN=http://localhost:3000` — use
`localhost` (not `127.0.0.1`) in the browser or every API call will be blocked.

### 4.4 Migrating from the old PostgreSQL/Docker setup (optional)

If you ran ActionLog before it dropped Docker, your data is in PostgreSQL.
Copy it into SQLite once, then you can remove the container entirely:

```bash
# while the old PostgreSQL container is still running:
python -m scripts.migrate_postgres_to_sqlite
```

The script opens PostgreSQL **read-only**, copies every table into
`backend/actionlog.db` (primary keys preserved, idempotent) and verifies row
counts plus checksums before reporting success. It exits non-zero on any
mismatch, so re-running it is safe.

```bash
# explicit source/target:
python -m scripts.migrate_postgres_to_sqlite \
  --source postgresql+psycopg://actionlog:actionlog_local_dev@127.0.0.1:5432/actionlog \
  --target sqlite:///C:/path/to/actionlog.db
```

Importing the **legacy Flask** SQLite file instead:

```bash
python scripts/import_sqlite.py     # idempotent; verify with scripts/verify_parity.py
```

### 4.5 Running the tests

```bash
cd backend
pytest                              # 172 tests, SQLite by default
```

### 4.6 End-to-end (browser) tests

Requires both servers running (API on `:8000`, frontend on `:3000`):

```bash
pip install playwright
python scripts/e2e_frontend.py
```

Uses your installed **Edge** (`channel="msedge"`, no browser download) and covers:
tracker CRUD (create → record → reload → half-done amount → status change → delete),
habit features (empty modal, priority, partitions, schedule grouping, part-derived
status), goal + milestone flow (including "progress never auto-completes"),
reminder tick (dedup on re-tick), and the calendar view.
It is non-destructive — it creates uniquely named `E2E <tag>` entities and
removes them afterwards, so it is safe against a populated database.

---

## 5. How statistics are calculated

All pages use the same engine (`backend/app/services/statistics.py`), so the
Dashboard, Analytics and Reports always agree.

**Completion rate**

```
completed / (completed + half_done + not_completed) × 100
```

- *Half done* records are *decisions*: they belong to the denominator but never
  to the numerator, so partial progress lowers the rate honestly instead of
  being silently ignored (or mistaken for a completion).
- Skipped records are **excluded from the denominator** and reported separately.
- Not-recorded scheduled days are **never** counted as failures; they appear as
  *not recorded* and feed the **logging coverage** metric:

```
coverage = (completed + half_done + not_completed + skipped) / scheduled × 100
```

**Other rules**

- Only **scheduled** days participate (weekday schedules and creation date are
  respected); a record stored on an unscheduled day is ignored.
- Each record is counted **exactly once** per habit (aggregates are the sum of
  per-habit summaries — verified by tests).
- `rate` is `null` (shown as "—", chart gap) when there are no confirmed
  decisions — a day with zero recorded decisions is *unknown*, not 0 %.
- **Target attainment** = Σ actual / Σ target over recorded values, e.g.
  target 60 min, recorded 45 → 75 %.
- **Time invested** sums `duration`-type values only; *average per session* =
  total / number of recorded sessions.
- **Streaks** count consecutive *scheduled* days with a completed record.
  An incomplete **today** does not end the current streak (it may still be
  pending); unscheduled days are neutral. The overall streak requires every
  habit due that day to be completed. **Half-done days never extend a streak.**
- Habits **archived** are excluded from statistics; their records remain.
- A record may not be dated before the habit's creation date — otherwise it
  would silently drop out of every calculation.

**Calendar conventions**

- ISO weeks: **Monday → Sunday**.
- *Calendar periods* (this week, last week, this month …) follow the calendar;
  *rolling periods* (last 7 / 30 days) always include today. The Analytics page
  labels each preset as `calendar` or `rolling`.
- Weekly slices are clipped to the selected range, so weekly totals sum exactly
  to the period (no double counting at the edges).

---

## 6. Data backup & privacy

- Everything is stored in **`backend/actionlog.db`** (SQLite). Use **Settings → Download JSON backup**
  for a portable copy, or simply copy the `.db` file while the API is stopped.
- **Restore** supports two modes:
  - *Merge* — adds habits/records from the backup and **never overwrites**
    existing records.
  - *Replace* — wipes current habits/records first (asks for confirmation).
- Habit records are updated **in place** (same row, same id, creation time
  preserved) so history stays stable.
- The app never contacts the network beyond your own API. Fonts are system
  fonts; charts are rendered locally.
- ActionLog **describes** recorded behaviour. It never diagnoses personality
  traits or mental health conditions, and reports never invent explanations
  for why you behaved a certain way.

---

## 7. Sample (demonstration) data

Optional, for exploring the charts before you have real data:

**Settings → Generate 90 days of sample data** creates habits and records that
are flagged `is_demo` everywhere (badge in the UI, banner on every page) and can
be removed with one click: **Settings → Remove all sample data**.

Demo rows are mixed into statistics while present — the banner reminds you.
Deleting them never touches your own data.

---

## 8. Project structure

```
ActionLog/
├── README.md
├── start.bat                     # starts API + web app (no Docker)
│
├── backend/
│   ├── actionlog.db              # SQLite database (created on first run)
│   ├── app/
│   │   ├── main.py             # FastAPI app + CORS + scheduler startup
│   │   ├── core/config.py      # settings (ACTIONLOG_* env vars)
│   │   ├── models/             # SQLAlchemy models (habit, record, goal,
│   │   │                       #   milestone, reminder, notification, …)
│   │   ├── api/                # routers: habits, tracker, goals, milestones,
│   │   │                       #   reminders, notifications, calendar,
│   │   │                       #   analytics, reports, settings
│   │   ├── services/           # statistics engine, date utils, validation,
│   │   │                       #   reminder scheduler, sample data
│   │   └── schemas/            # Pydantic request/response models
│   ├── alembic/                # migrations (optional — schema is created at startup)
│   │   └── versions/2dc4741c2349_initial_schema_mirroring_legacy_sqlite_.py
│   ├── alembic.ini
│   ├── scripts/
│   │   ├── migrate_postgres_to_sqlite.py  # one-time PG → SQLite cutover
│   │   ├── import_sqlite.py    # legacy Flask SQLite → current DB (idempotent)
│   │   └── verify_parity.py    # row-for-row parity gate vs legacy SQLite
│   ├── tests/                  # conftest.py honours ACTIONLOG_TEST_DATABASE_URL
│   └── requirements.txt
│
├── frontend/
│   ├── src/app/                # App Router pages: dashboard, tracker, habits,
│   │                           #   goals, milestones, calendar, analytics,
│   │                           #   insights, reports, notifications, settings
│   ├── src/components/         # Sidebar, Toast, Confetti, ui primitives
│   ├── src/lib/                # api client, TanStack Query hooks, types
│   └── package.json
│
├── scripts/
│   ├── e2e_frontend.py         # Playwright E2E (tracker CRUD, goals, reminder
│   │                           #   tick, calendar) — non-destructive
│   └── e2e_smoke.py            # legacy smoke test (kept for reference)
│
└── legacy/                     # the original Flask/SQLite app (reference)
```

**Design notes**

- Routes are thin; all maths lives in `services/`, so the same numbers reach
  every page and can be tested without HTTP.
- Statistics functions are pure (habits + records + dates in, dicts out).
- The tracker upserts by `(habit_id, date)` — editing a record never creates a
  duplicate row.
- Reminders are persistent and idempotent: every firing is a `reminder_events`
  row, deduplicated by `UNIQUE(reminder_id, scheduled_for)`.

---

## 9. Extending: personal experiments

The architecture already supports a future experiment module:

1. Add a model, e.g. `Experiment(name, baseline_start, baseline_end,
   experiment_start, experiment_end, habit_ids)`.
2. Reuse `compute_stats()` for each window — it already returns completed
   actions, total duration, completion rate and consistency (streaks/active
   days) for any date range.
3. Add an API route that returns the two `totals` dicts and the delta helper.
4. Render both periods side by side with the existing chart helpers.

The report layer already avoids causal language, which the experiment view must
keep doing: present differences as observations, never as proof that a change
*caused* them.

---

## 10. Troubleshooting

| Problem | Solution |
|---|---|
| `Address already in use` (8000/3000) | Stop the other instance, or run on different ports. |
| Charts do not appear | Hard-refresh the page (`Ctrl+Shift+R`); check the browser console. |
| Every API call fails in the browser | You opened the frontend via `127.0.0.1` — CORS only allows `http://localhost:3000`. |
| Want a clean slate | Settings → *Delete ALL habits and records*, or stop the API and delete `backend/actionlog.db` (it is recreated on the next start). |
| Reminder never fires | Reminders use the machine's **local clock** and need the scheduler tick (`ACTIONLOG_SCHEDULER_TICK_SECONDS`, default 30 s). |
| Browser console errors unrelated to the app | Filter out favicon misses, network aborts, and the dev-server HMR socket (Next.js `next dev` speaks a WebSocket the headless profile rejects — tooling noise, not an application error). |
| E2E fails on `+ New …` button not found | Use the `localhost` origin and make sure both servers are up. |

---

## 11. Web Push notifications (honest limits)

Reminders and calendar-based alerts are delivered by the app while it runs.
The E2E suite drives **installed Edge via Playwright** to exercise the real UI.

**Limitations to be up-front about:**

- **Closed-browser delivery needs a Web Push worker.** Push messages cannot be
  delivered to a closed browser without a background service-worker that
  subscribes to a push endpoint and listens for events. ActionLog does **not**
  yet include such a worker — delivery happens through the running app, not an
  always-on background process. Adding closed-browser delivery would mean
  implementing a Web Push subscription worker on top of this stack.
- **Push depends on device permission.** If permission is denied, alerts are
  silently dropped rather than raising an error.
- **Local-clock semantics.** The whole application uses naive local datetimes
  (matching the legacy app), so reminders fire on the machine's local clock —
  there is no timezone conversion.
- **Dedup.** Re-ticking the scheduler never duplicates a notification: each
  firing is guarded by `UNIQUE(reminder_id, scheduled_for)`.

---

## 12. Migration summary (legacy Flask/SQLite → Next.js 16 + FastAPI)

- **Database**: SQLite single file (`backend/actionlog.db`) — the Postgres/Docker
  dependency was removed; `scripts/migrate_postgres_to_sqlite.py` copies an
  existing PostgreSQL database across (read-only source, idempotent, verified).
- **172 backend tests** pass.
- **Alembic** initial revision (`2dc4741c2349`) mirrors the legacy SQLite DDL;
  `alembic upgrade head` applies cleanly and `alembic check` reports no pending
  operations. A follow-up revision (`9f3c1d2a4b7e`) adds habit `priority` /
  `parts`, record `parts_done` and the `half_done` status constraint. Alembic is
  optional — `Base.metadata.create_all()` builds the schema at startup.
- **Parity gates**: `verify_parity.py` compares columns, indexes, FKs
  (incl. `ON DELETE CASCADE`), the unique constraint and every row against the
  legacy `actionlog.db` — proven to pass on clean data and to fail (exit 1) on
  injected corruption.
- **Importer**: idempotent (`run1 +7/+1/+0`, re-run `+0/+0/+0`).
- **E2E**: `scripts/e2e_frontend.py` covers tracker CRUD, habit features
  (modal reset / priority / partitions / grouping), goal + milestone
  flow, reminder tick (with dedup), and the calendar view; uses installed Edge.

---

## 13. Final cutover & commit

```bash
git add backend/.env.example frontend/ \
      backend/alembic/ backend/scripts/verify_parity.py \
      backend/tests/conftest.py
git commit -m "cutover: SQLite backend (Docker removed) + Alembic + parity gates + E2E"
```

---

*Last updated: 2026-12-10*