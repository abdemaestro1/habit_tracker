/* Dashboard: live statistics, trend chart, weekly overview, heatmap, feed. */

"use strict";

const DASH = { data: null };

// ---------------------------------------------------------------------------
// Load
// ---------------------------------------------------------------------------
async function loadDashboard() {
  try {
    const data = await api("/api/dashboard");
    DASH.data = data;
    renderDashboard(data);
  } catch (err) {
    toastErrors(err);
    const root = document.getElementById("statGrid");
    if (root) root.innerHTML = '<div class="stat"><div class="value">—</div><div class="hint">Could not load data</div></div>';
  }
}

function renderDashboard(data) {
  const dateEl = document.getElementById("dashDate");
  if (dateEl && data.today) dateEl.textContent = fmtDateLong(data.today);

  // #statGrid lives inside #dashRoot, and the empty-state branch below
  // replaces #dashRoot's contents — destroying it. Any later re-render
  // (theme toggle -> __rerenderCharts, or window refocus -> loadDashboard)
  // would then crash on a null root, so rebuild the skeleton first.
  let root = document.getElementById("statGrid");
  if (!root) {
    const dashRoot = document.getElementById("dashRoot");
    if (!dashRoot) return;
    dashRoot.innerHTML = '<div class="stat-grid" id="statGrid"></div>';
    root = document.getElementById("statGrid");
  }

  // No habits yet: onboarding empty state.
  if (!data.has_habits) {
    root.innerHTML = "";
    document.getElementById("dashRoot").innerHTML = `
      <div class="card">
        <div class="empty">
          <div class="empty-icon">✓</div>
          <h3>Welcome to ActionLog</h3>
          <p>Define your first habit to start recording what you actually do.
             Statistics will appear here as soon as there is real data.</p>
          <a class="btn btn-primary" href="/habits">Create your first habit</a>
        </div>
      </div>`;
    renderEmptyExtras();
    return;
  }

  const s = data.stats;

  // Habits exist but no records yet: show structure, not fake numbers.
  if (!data.has_data || !s) {
    root.innerHTML = `
      <div class="stat"><div class="label">Active habits</div><div class="value">${fmtNumber(s ? s.active_habits : 0)}</div></div>
      <div class="stat"><div class="label">Scheduled today</div><div class="value">${fmtNumber(s ? s.today_scheduled : 0)}</div></div>
      <div class="stat"><div class="label">Completion rate</div><div class="value">—</div><div class="hint">No records yet</div></div>
      <div class="stat"><div class="label">Streak</div><div class="value">—</div><div class="hint">Start recording to build it</div></div>`;
    renderTrend(data.trend, true);
    renderWeek(data.week, true);
    renderHeatmap(data.heatmap, data.week || []);
    renderRecent(data.recent, false);
    const hint = document.getElementById("emptyHint");
    if (!hint) {
      const div = document.createElement("div");
      div.className = "card mt-2";
      div.id = "emptyHint";
      div.innerHTML = `
        <div class="empty" style="padding:26px 18px">
          <h3>No records yet</h3>
          <p>Open the Daily Tracker and record your first day. Every statistic on this
             page is computed from your records — nothing here is estimated.</p>
          <a class="btn btn-primary" href="/tracker">Open Daily Tracker</a>
          <button class="btn" id="genDemoBtn" type="button" style="margin-left:8px">Load sample data</button>
        </div>`;
      document.querySelector(".content").appendChild(div);
      const btn = div.querySelector("#genDemoBtn");
      btn.addEventListener("click", async () => {
        btn.disabled = true;
        try {
          await api("/api/settings/sample-data", { method: "POST", body: { action: "generate", days: 90 } });
          toast("Sample data loaded (marked as demo).");
          window.location.reload();
        } catch (err) {
          toastErrors(err);
          btn.disabled = false;
        }
      });
    }
    return;
  }

  const rate = s.completion_rate;
  root.innerHTML = `
    <div class="stat">
      <div class="label">Active habits</div>
      <div class="value">${fmtNumber(s.active_habits)}</div>
      <div class="hint">${fmtNumber(s.total_completed)} completed of ${fmtNumber(s.total_scheduled)} scheduled (all time)</div>
    </div>
    <div class="stat accent">
      <div class="label">Today</div>
      <div class="value">${fmtNumber(s.today_completed)}<small> / ${fmtNumber(s.today_scheduled)}</small></div>
      <div class="hint">${s.today_remaining > 0 ? fmtNumber(s.today_remaining) + " remaining" : s.today_scheduled === 0 ? "Nothing scheduled today" : "All done for today"}</div>
    </div>
    <div class="stat">
      <div class="label">Completion rate</div>
      <div class="value">${rate === null ? "—" : fmtRate(rate)}</div>
      <div class="hint">All time · skipped &amp; unrecorded excluded</div>
    </div>
    <div class="stat">
      <div class="label">Consistency streak</div>
      <div class="value">${fmtNumber(s.streak_current)}<small> days</small></div>
      <div class="hint">Longest: ${fmtNumber(s.streak_longest)} days</div>
    </div>
    <div class="stat">
      <div class="label">Time invested</div>
      <div class="value">${fmtMinutes(s.total_duration_minutes)}</div>
      <div class="hint">${s.avg_duration_minutes !== null ? "Avg " + fmtMinutes(s.avg_duration_minutes) + " per session" : "Duration habits"}</div>
    </div>
    <div class="stat">
      <div class="label">Logging coverage</div>
      <div class="value">${s.coverage === null ? "—" : fmtRate(s.coverage)}</div>
      <div class="hint">${fmtNumber(s.total_not_recorded)} scheduled days unrecorded</div>
    </div>`;

  renderTrend(data.trend, false);
  renderWeek(data.week, false);
  renderHeatmap(data.heatmap, data.week || []);
  renderRecent(data.recent, true);
}

function renderEmptyExtras() {
  // Replace the chart BOXES (stable ids), not the canvases' parents: a
  // canvas may already be gone, and the boxes survive every re-render.
  ["trendBox", "weekBox"].forEach((id) => {
    const box = document.getElementById(id);
    if (box) {
      box.innerHTML =
        '<div class="empty" style="padding:34px 16px"><p>No data yet. Charts appear once you record activity.</p></div>';
    }
  });
  const hm = document.getElementById("heatmap");
  if (hm) hm.innerHTML = '<div class="empty" style="padding:26px"><p>The heatmap fills in as days are recorded.</p></div>';
  const recent = document.getElementById("recentList");
  if (recent) recent.innerHTML = '<div class="empty" style="padding:26px"><p>No activity yet.</p></div>';
}

// ---------------------------------------------------------------------------
// Trend line chart
// ---------------------------------------------------------------------------
function renderTrend(trend, empty) {
  // Key off the chart BOX (always present) rather than the canvas: the
  // empty-state render replaces the canvas, and looking it up first made the
  // rebuild below unreachable (the `if (!canvas) return` fired first).
  const host = document.getElementById("trendBox");
  if (!host) return;
  if (empty || !trend || trend.length === 0) {
    host.innerHTML =
      '<div class="empty" style="padding:34px 16px"><p>No daily data yet.</p></div>';
    return;
  }
  const c = chartColors();
  // Rebuild the canvas if a previous render replaced the box content.
  if (!host.querySelector("canvas")) {
    host.innerHTML = '<canvas id="trendChart"></canvas>';
  }

  mountChart("trendChart", {
    type: "line",
    data: {
      labels: trend.map((p) => p.label),
      datasets: [
        {
          label: "Completion rate (%)",
          data: trend.map((p) => (p.rate === null ? null : p.rate)),
          borderColor: c.accent,
          backgroundColor: c.accent + "22",
          fill: true,
          tension: 0.25,
          spanGaps: false, // gaps = days without confirmed data
          pointRadius: trend.length > 40 ? 0 : 3,
          pointHoverRadius: 5,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            title: (items) => {
              const p = trend[items[0].dataIndex];
              return fmtDateLong(p.date);
            },
            label: (item) => {
              const p = trend[item.dataIndex];
              if (p.rate === null) return "No confirmed data";
              return `Rate: ${fmtRate(p.rate)} (${p.completed}/${p.completed + (p.scheduled - p.completed)} scheduled)`;
            },
            afterLabel: (item) => {
              const p = trend[item.dataIndex];
              return `Scheduled: ${p.scheduled} · Completed: ${p.completed}`;
            },
          },
        },
      },
      scales: {
        ...baseScales(true),
        y: {
          beginAtZero: true,
          max: 100,
          grid: { color: c.grid },
          ticks: { color: c.text, callback: (v) => v + "%" },
          border: { display: false },
        },
      },
    },
  });
}

// ---------------------------------------------------------------------------
// Weekly overview (Mon-Sun)
// ---------------------------------------------------------------------------
function renderWeek(week, empty) {
  // Same pattern as renderTrend: the box id survives every re-render.
  const host = document.getElementById("weekBox");
  if (!host) return;
  if (empty || !week || week.length === 0) return;
  if (!host.querySelector("canvas")) {
    host.innerHTML = '<canvas id="weekChart"></canvas>';
  }
  const c = chartColors();

  mountChart("weekChart", {
    type: "bar",
    data: {
      labels: week.map((d) => d.label),
      datasets: [
        {
          label: "Completed",
          data: week.map((d) => d.completed),
          backgroundColor: c.green,
          borderRadius: 5,
        },
        {
          label: "Scheduled, not completed",
          data: week.map((d) => Math.max(0, d.scheduled - d.completed)),
          backgroundColor: c.grid,
          borderRadius: 5,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        tooltip: {
          callbacks: {
            label: (item) => `${item.dataset.label}: ${item.raw}`,
            footer: (items) => {
              const d = week[items[0].dataIndex];
              return d.rate === null
                ? "No confirmed decisions today"
                : `Rate: ${fmtRate(d.rate)}`;
            },
          },
        },
      },
      scales: {
        x: { stacked: true, grid: { display: false }, border: { color: c.grid } },
        y: {
          stacked: true,
          beginAtZero: true,
          ticks: { color: c.text, precision: 0 },
          grid: { color: c.grid },
          border: { display: false },
        },
      },
    },
  });
}

// ---------------------------------------------------------------------------
// Heatmap (trailing 16 weeks, GitHub-style columns)
// ---------------------------------------------------------------------------
function heatLevel(completed) {
  if (!completed) return 0;
  if (completed <= 1) return 1;
  if (completed <= 3) return 2;
  if (completed <= 5) return 3;
  return 4;
}

function renderHeatmap(days) {
  const host = document.getElementById("heatmap");
  if (!host) return;
  if (!days || days.length === 0) {
    host.innerHTML = '<div class="empty" style="padding:26px"><p>No days to show yet.</p></div>';
    return;
  }

  const byDate = {};
  days.forEach((d) => (byDate[d.date] = d));
  const today = new Date();
  const todayIso = new Date(today.getTime() - today.getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 10);

  // First day = the earliest Monday covered by the payload.
  const first = new Date(days[0].date + "T00:00:00");
  const offset = (first.getDay() + 6) % 7; // Monday = 0
  first.setDate(first.getDate() - offset);

  const columns = [];
  const monthLabels = [];
  const cursor = new Date(first);
  let lastMonth = -1;
  while (cursor.toISOString().slice(0, 10) <= days[days.length - 1].date) {
    const col = [];
    for (let i = 0; i < 7; i++) {
      const iso = new Date(cursor.getTime() + i * 86400000)
        .toISOString()
        .slice(0, 10);
      col.push(iso);
    }
    columns.push(col);
    const m = cursor.getMonth();
    monthLabels.push(m !== lastMonth ? cursor.toLocaleDateString(undefined, { month: "short" }) : "");
    lastMonth = m;
    cursor.setDate(cursor.getDate() + 7);
  }

  const tip = document.getElementById("hmTip");
  let html = `<div class="hm-months">${monthLabels
    .map((m) => `<span>${m}</span>`)
    .join("")}</div><div class="heatmap">`;

  columns.forEach((col, ci) => {
    html += `<div class="hm-week">`;
    col.forEach((iso) => {
      const rec = byDate[iso];
      const level = rec ? heatLevel(rec.completed) : 0;
      const future = iso > todayIso ? " future" : "";
      const label = rec
        ? `${fmtDateLong(iso)}: ${rec.completed} completed / ${rec.scheduled} scheduled${rec.rate !== null ? " · " + fmtRate(rec.rate) : " · no confirmed data"}`
        : `${fmtDateLong(iso)}: no data`;
      html += `<button class="hm-cell l${level}${future}" data-iso="${iso}" data-label="${escapeHtml(label)}" type="button"></button>`;
    });
    html += `</div>`;
  });
  html += "</div>";
  host.innerHTML = html;

  host.querySelectorAll(".hm-cell").forEach((cell) => {
    cell.addEventListener("mouseenter", (e) => {
      if (!tip) return;
      tip.textContent = cell.dataset.label;
      tip.classList.add("show");
      const r = cell.getBoundingClientRect();
      tip.style.left = Math.min(window.innerWidth - 250, r.left) + "px";
      tip.style.top = r.top - 42 + "px";
    });
    cell.addEventListener("mouseleave", () => tip && tip.classList.remove("show"));
  });
}

// ---------------------------------------------------------------------------
// Recent activity feed
// ---------------------------------------------------------------------------
function renderRecent(recent, hasData) {
  const host = document.getElementById("recentList");
  if (!host) return;
  if (!recent || recent.length === 0) {
    host.innerHTML = hasData
      ? '<div class="empty" style="padding:24px"><p>No records yet.</p></div>'
      : '<div class="empty" style="padding:24px"><p>Nothing recorded yet.</p></div>';
    return;
  }
  host.innerHTML = `
    <div class="table-wrap">
      <table class="data">
        <thead>
          <tr><th>Habit</th><th>Date</th><th>Status</th><th>Value</th></tr>
        </thead>
        <tbody>
          ${recent
            .map(
              (r) => `<tr>
                <td>${escapeHtml(r.habit_name)}${r.is_demo ? ' <span class="badge demo">demo</span>' : ""}</td>
                <td class="muted">${escapeHtml(r.date_label)}</td>
                <td><span class="badge ${r.status}">${escapeHtml(r.status_label)}</span></td>
                <td class="num">${r.value !== null ? fmtNumber(r.value, 1) + " " + escapeHtml(r.unit) : "—"}</td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>
    </div>`;
}

// ---------------------------------------------------------------------------
// Init
// ---------------------------------------------------------------------------
document.addEventListener("DOMContentLoaded", () => {
  loadDashboard();
  const btn = document.getElementById("refreshBtn");
  if (btn) btn.addEventListener("click", loadDashboard);

  // Auto-refresh when returning from the tracker (keeps the page live).
  window.addEventListener("focus", () => {
    if (document.visibilityState === "visible") loadDashboard();
  });

  window.__rerenderCharts = () => {
    if (DASH.data) renderDashboard(DASH.data);
  };

  // Bootstrap the soft SPA navigation.
  loadPage(window.getActivePageFromURL() || "dashboard");
});
