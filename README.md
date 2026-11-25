# ActionLog

**A local-first personal behaviour analytics & habit tracker.**

> "Don't measure how productive you feel. Measure what you actually do."

ActionLog helps you understand your behaviour objectively through recorded
actions and historical data: define habits, record them every day, monitor
consistency, visualise trends, compare periods, and generate factual reports.

- **100% local** — data lives in a SQLite file on your computer.
- **No account, no cloud, no ads, no analytics, no AI APIs.**
- Every number shown in the UI is computed from your own records.

---

## 1. Features

| Page | What it does |
|---|---|
| **Dashboard** | Active habits, today's progress, completion rate, time invested, consistency streak, weekly overview, 30-day completion trend, 16-week calendar heatmap, recent activity. |
| **Daily Tracker** | Pick any date and record every habit: completed / not completed / skipped, actual values, notes. Saves immediately (no page reload), with per-habit history dots for quick editing of previous days. |
| **Habits** | Create, edit, archive and delete habits. Four tracking types, custom categories, daily or selected-weekday schedules. |
| **Analytics** | Today / last 7 days / this week / last week / this month / last month / last 30 days / custom range. Seven interactive charts plus a per-habit performance table. |
| **Reports** | Factual report for a period: headline numbers, best & weakest habits, most active weekdays, previous-period comparison, observable trends, charts. Print / Save-as-PDF, CSV export, JSON backup. |
| **Settings** | Light/dark theme, sample data generator (clearly flagged as demo), JSON backup & restore, category management, full reset, privacy notes. |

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
| **Completed** | You performed the action. | ✅ numerator |
| **Not completed** | You confirmed it did not happen (includes partial progress). | ✅ denominator |
| **Skipped** | Deliberately not attempted. | ❌ reported separately |
| **Not recorded** | No record stored — may just be forgotten. | ❌ reported as missing data |

Unscheduled days are never counted. **Not recording is not the same as failing.**

---

## 2. Requirements

- Python **3.10+** (tested on 3.11)
- Flask, SQLAlchemy, pytest (see `requirements.txt`)

No Node.js, no build step, no Docker, no external services.

---

## 3. Installation & execution

```bash
# 1. (optional but recommended) create a virtual environment
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate

# 2. install dependencies
pip install -r requirements.txt

# 3. run the application
python app.py
```

Then open **http://127.0.0.1:5000/** in your browser.

The database file `actionlog.db` is created automatically on first run,
next to `app.py`. To put it somewhere else:

```bash
set ACTIONLOG_DATABASE=D:\backups\actionlog.db     # Windows
export ACTIONLOG_DATABASE=~/actionlog.db           # macOS / Linux
```

### Running the tests

```bash
python -m pytest
```

The suite covers the statistics engine (completion rate, coverage, streaks,
attainment, aggregation consistency), period/date math, and the habit +
tracker APIs (87 tests).

Optional browser end-to-end test (requires `pip install playwright` and a
running app — uses your installed Edge, no browser download):

```bash
python app.py                # in one terminal
python scripts/e2e_smoke.py  # in another
```

It drives the real UI: creates a habit, records it, and verifies that the
Dashboard, Analytics and Reports all pick up the change (21 checks).

---

## 4. How statistics are calculated

All pages use the same engine (`services/statistics.py`), so the Dashboard,
Analytics and Reports always agree.

**Completion rate**

```
completed / (completed + not_completed) × 100
```

- Skipped records are **excluded from the denominator** and reported separately.
- Not-recorded scheduled days are **never** counted as failures; they appear as
  *not recorded* and feed the **logging coverage** metric:

```
coverage = (completed + not_completed + skipped) / scheduled × 100
```

**Other rules**

- Only **scheduled** days participate (weekday schedules and creation date are
  respected); a record stored on an unscheduled day is ignored.
- Each record is counted **exactly once** per habit (aggregates are the sum of
  per-habit summaries — verified by tests).
- `rate` is `null` (shown as “—”, chart gap) when there are no confirmed
  decisions — a day with zero recorded decisions is *unknown*, not 0 %.
- **Target attainment** = Σ actual / Σ target over recorded values, e.g.
  target 60 min, recorded 45 → 75 %.
- **Time invested** sums `duration`-type values only; *average per session* =
  total / number of recorded sessions.
- **Streaks** count consecutive *scheduled* days with a completed record.
  An incomplete **today** does not end the current streak (it may still be
  pending); unscheduled days are neutral. The overall streak requires every
  habit due that day to be completed.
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

## 5. Data backup & privacy

- Everything is stored in **`actionlog.db`** (SQLite). Copy that file for a
  complete backup, or use **Settings → Download JSON backup**.
- **Restore** supports two modes:
  - *Merge* — adds habits/records from the backup and **never overwrites**
    existing records.
  - *Replace* — wipes current habits/records first (asks for confirmation).
- Habit records are updated **in place** (same row, same id, creation time
  preserved) so history stays stable.
- The app never contacts the network. Chart.js is vendored in
  `static/js/chart.umd.js`; fonts are system fonts.
- ActionLog **describes** recorded behaviour. It never diagnoses personality
  traits or mental health conditions, and reports never invent explanations
  for why you behaved a certain way.

---

## 6. Sample (demonstration) data

Optional, for exploring the charts before you have real data:

**Settings → Generate 90 days of sample data** creates habits and records that
are flagged `is_demo` everywhere (badge in the UI, banner on every page) and can
be removed with one click: **Settings → Remove all sample data**.

Demo rows are mixed into statistics while present — the banner reminds you.
Deleting them never touches your own data.

---

## 7. Project structure

```
ActionLog/
├── app.py                  # application factory + entry point
├── config.py               # configuration (DB path, limits)
├── requirements.txt
├── pytest.ini
│
├── models/
│   ├── __init__.py         # engine, scoped session, category seeding
│   ├── habit.py            # Habit + Category
│   └── habit_record.py     # HabitRecord (one row per habit per day)
│
├── routes/
│   ├── dashboard.py        # / and /api/dashboard
│   ├── tracker.py          # /tracker, /api/tracker, /api/records*
│   ├── habits.py           # /habits, /api/habits*, /api/categories*
│   ├── analytics.py        # /analytics, /api/analytics
│   ├── reports.py          # /reports, /api/report, CSV export, JSON backup
│   └── settings.py         # /settings, sample data, restore, reset
│
├── services/
│   ├── statistics.py       # THE calculation engine (pure, unit-tested)
│   ├── reports.py          # factual report builder
│   ├── date_utils.py       # periods, ISO weeks, month math
│   ├── validation.py       # input validation for all payloads
│   └── sample_data.py      # optional demo generator (is_demo = True)
│
├── templates/              # Jinja2: base, dashboard, tracker, habits,
│   └── …                   #   analytics, reports, settings, error
│
├── static/
│   ├── css/style.css       # design system (light + dark theme)
│   └── js/
│       ├── chart.umd.js    # Chart.js 4.4.7 (vendored, MIT)
│       ├── common.js       # API helper, toasts, theme, chart defaults
│       ├── dashboard.js    ├── tracker.js
│       ├── habits.js       ├── analytics.js
│       ├── reports.js      └── settings.js
│
├── tests/
│   ├── conftest.py         # isolated temp-database fixtures
│   ├── test_statistics.py  # exact numbers for known sample records
│   ├── test_habits.py      # CRUD, tracker APIs, exports, restore
│   └── test_date_ranges.py # every period preset + calendar math
│
├── scripts/                # developer checks (not needed to run the app)
│   ├── e2e_smoke.py        # Playwright UI test against a running app
│   └── check_dom_ids.py    # static check: JS DOM references resolve
│
└── README.md
```

**Design notes**

- Routes are thin; all maths lives in `services/`, so the same numbers reach
  every page and can be tested without HTTP.
- Statistics functions are pure (habits + records + dates in, dicts out).
- The tracker upserts by `(habit_id, date)` — editing a record never creates a
  duplicate row.

---

## 8. Extending: personal experiments (v2)

The architecture already supports the planned experiment module:

1. Add a model, e.g. `Experiment(name, baseline_start, baseline_end,
   experiment_start, experiment_end, habit_ids)`.
2. Reuse `compute_stats()` for each window — it already returns completed
   actions, total duration, completion rate and consistency (streaks/active
   days) for any date range.
3. Add a route `/api/experiments/<id>` that returns the two `totals` dicts and
   `compare_totals()` (the delta helper used by Analytics/Reports).
4. Render both periods side by side with the existing chart helpers.

The report layer already avoids causal language, which the experiment view must
keep doing: present differences as observations, never as proof that a change
*caused* them.

---

## 9. Troubleshooting

| Problem | Solution |
|---|---|
| `Address already in use` | Another instance is running: stop it, or run `set PORT=5001` (edit `app.run(...)` port). |
| Charts do not appear | Hard-refresh the page (`Ctrl+Shift+R`); check the browser console. |
| Want a clean slate | Settings → *Delete ALL habits and records*, or stop the app and delete `actionlog.db`. |
| Database locked | Make sure only one instance of `app.py` is running. |
| Test failures after pulling changes | `pip install -r requirements.txt` then `python -m pytest`. |

---

## 10. Tech stack

**Python · Flask · SQLAlchemy · SQLite · HTML5 · CSS3 · Vanilla JS ·
Jinja2 · Chart.js · Pytest**

Deliberately simple: no React, no Next.js, no Docker, no cloud.
