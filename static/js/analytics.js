/* Analytics: period filters, statistics, seven interactive charts. */

"use strict";

const AN = { data: null, period: null, start: null, end: null };

// ---------------------------------------------------------------------------
// Load
// ---------------------------------------------------------------------------
async function loadAnalytics() {
  const params = new URLSearchParams(window.location.search);
  const period = params.get("period") || "last_30_days";
  const start = params.get("start");
  const end = params.get("end");

  let url = `/api/analytics?period=${encodeURIComponent(period)}`;
  if (period === "custom" || start || end) {
    url = `/api/analytics?period=custom&start=${encodeURIComponent(start || "")}&end=${encodeURIComponent(end || "")}`;
  }

  try {
    const data = await api(url);
    AN.data = data;
    AN.period = data.period;
    renderAll(data);
  } catch (err) {
    toastErrors(err);
    document.getElementById("periodLabel").textContent = "Invalid period";
  }
}

// ---------------------------------------------------------------------------
// Master render
// ---------------------------------------------------------------------------
function renderAll(data) {
  const p = data.period;

  document.getElementById("periodLabel").textContent =
    `${p.label} · ${p.display}`;
  document.getElementById("periodRange").textContent = p.display;
  document.getElementById("prevRange").textContent = data.previous_period.display;

  const kindBadge = document.getElementById("kindBadge");
  kindBadge.textContent = p.kind === "rolling" ? "rolling period" : p.kind === "calendar" ? "calendar period" : "custom range";
  kindBadge.className = "badge " + (p.kind === "rolling" ? "accent" : "completed");

  document.querySelectorAll("#periodTabs button").forEach((b) =>
    b.classList.toggle("active", b.dataset.period === p.id)
  );

  const cs = document.getElementById("customStart");
  const ce = document.getElementById("customEnd");
  if (cs) cs.value = p.start;
  if (ce) ce.value = p.end;

  renderStats(data);
  renderTrend(data);
  renderDistribution(data);
  renderTime(data);
  renderWeekday(data);
  renderHeatmap(data);
  renderWeekly(data);
  renderMonthly(data);
  renderHabitPerformance(data);
}

// ---------------------------------------------------------------------------
// Stats + deltas vs previous period
// ---------------------------------------------------------------------------
function deltaChip(value, suffix = "") {
  if (value === null || value === undefined)
    return '<span class="delta">no comparison</span>';
  if (value === 0) return `<span class="delta">±0${suffix}</span>`;
  const cls = value > 0 ? "up" : "down";
  const sign = value > 0 ? "+" : "";
  return `<span class="delta ${cls}">${sign}${fmtNumber(value, 1)}${suffix}</span>`;
}

function renderStats(data) {
  const t = data.totals;
  const d = data.deltas;
  const host = document.getElementById("statGrid");

  host.innerHTML = `
    <div class="stat accent">
      <div class="label">Completion rate</div>
      <div class="value">${t.completion_rate === null ? "—" : fmtRate(t.completion_rate)}</div>
      <div class="hint">${deltaChip(d.completion_rate, " pts")} vs previous period</div>
    </div>
    <div class="stat">
      <div class="label">Completed actions</div>
      <div class="value">${fmtNumber(t.completed)}</div>
      <div class="hint">${deltaChip(d.completed)} vs previous</div>
    </div>
    <div class="stat">
      <div class="label">Not completed</div>
      <div class="value">${fmtNumber(t.not_completed)}</div>
      <div class="hint">${deltaChip(d.not_completed)} vs previous</div>
    </div>
    <div class="stat">
      <div class="label">Skipped</div>
      <div class="value">${fmtNumber(t.skipped)}</div>
      <div class="hint">excluded from rate denominator</div>
    </div>
    <div class="stat">
      <div class="label">Not recorded</div>
      <div class="value">${fmtNumber(t.not_recorded)}</div>
      <div class="hint">missing data, not failures</div>
    </div>
    <div class="stat">
      <div class="label">Logging coverage</div>
      <div class="value">${t.coverage === null ? "—" : fmtRate(t.coverage)}</div>
      <div class="hint">${fmtNumber(t.recorded)} of ${fmtNumber(t.scheduled)} scheduled</div>
    </div>
    <div class="stat">
      <div class="label">Time invested</div>
      <div class="value">${fmtMinutes(t.duration_minutes)}</div>
      <div class="hint">${t.avg_duration_minutes !== null ? "avg " + fmtMinutes(t.avg_duration_minutes) + " / session" : "no duration records"}</div>
    </div>
    <div class="stat">
      <div class="label">Streak in period</div>
      <div class="value">${fmtNumber(t.streaks.current)}<small> days</small></div>
      <div class="hint">longest overall: ${fmtNumber(t.streaks.longest)} days</div>
    </div>`;
}

// ---------------------------------------------------------------------------
// A · Completion trend
// ---------------------------------------------------------------------------
function renderTrend(data) {
  const trend = data.charts.trend;
  if (!trend.length) {
    mountChart("trendChart", { type: "line", data: { labels: [], datasets: [] } });
    return;
  }
  const c = chartColors();
  mountChart("trendChart", {
    type: "line",
    data: {
      labels: trend.map((p) => p.label),
      datasets: [
        {
          label: "Completion rate (%)",
          data: trend.map((p) => (p.rate === null ? null : p.rate)),
          borderColor: c.accent,
          backgroundColor: c.accent + "1f",
          fill: true,
          tension: 0.25,
          spanGaps: false, // never bridge missing data
          pointRadius: trend.length > 45 ? 0 : 2.5,
          pointHoverRadius: 5,
        },
        {
          label: "Completed actions",
          data: trend.map((p) => p.completed),
          borderColor: c.green,
          backgroundColor: c.green,
          tension: 0.25,
          pointRadius: 0,
          yAxisID: "y1",
          borderWidth: 1.5,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      plugins: {
        tooltip: {
          callbacks: {
            title: (items) => fmtDateLong(trend[items[0].dataIndex].date),
            label: (item) => {
              const p = trend[item.dataIndex];
              if (item.datasetIndex === 0)
                return p.rate === null
                  ? "Rate: no confirmed data"
                  : `Rate: ${fmtRate(p.rate)}`;
              return `Completed: ${p.completed} of ${p.scheduled} scheduled`;
            },
          },
        },
      },
      scales: {
        ...baseScales(true),
        y: {
          beginAtZero: true,
          max: 100,
          position: "left",
          grid: { color: c.grid },
          ticks: { color: c.text, callback: (v) => v + "%" },
          border: { display: false },
        },
        y1: {
          beginAtZero: true,
          position: "right",
          grid: { display: false },
          ticks: { color: c.text, precision: 0 },
          border: { display: false },
        },
      },
    },
  });
}

// ---------------------------------------------------------------------------
// B · Activity distribution
// ---------------------------------------------------------------------------
function renderDistribution(data) {
  const dist = data.distribution;
  const c = chartColors();
  mountChart("distChart", {
    type: "bar",
    data: {
      labels: dist.map((d) => d.name),
      datasets: [
        { label: "Completed", data: dist.map((d) => d.completed), backgroundColor: c.green, borderRadius: 4 },
        { label: "Not completed", data: dist.map((d) => d.not_completed), backgroundColor: c.amber, borderRadius: 4 },
        { label: "Skipped", data: dist.map((d) => d.skipped), backgroundColor: c.slate, borderRadius: 4 },
        { label: "Not recorded", data: dist.map((d) => d.not_recorded), backgroundColor: c.grid, borderRadius: 4 },
      ],
    },
    options: {
      indexAxis: "y",
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        tooltip: {
          callbacks: {
            afterBody: (items) => {
              const d = dist[items[0].dataIndex];
              return d.rate === null ? "Rate: no confirmed decisions" : `Rate: ${fmtRate(d.rate)}`;
            },
          },
        },
      },
      scales: {
        x: {
          stacked: true,
          beginAtZero: true,
          grid: { color: c.grid },
          ticks: { color: c.text, precision: 0 },
          border: { display: false },
        },
        y: { stacked: true, grid: { display: false }, ticks: { color: c.text }, border: { color: c.grid } },
      },
    },
  });
}

// ---------------------------------------------------------------------------
// C · Time investment
// ---------------------------------------------------------------------------
function renderTime(data) {
  const time = data.time_investment;
  const c = chartColors();
  const total = data.totals.duration_minutes;

  if (!time.length) {
    mountChart("timeChart", {
      type: "bar",
      data: { labels: ["No duration records"], datasets: [{ data: [0], backgroundColor: c.grid }] },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: baseScales(true),
      },
    });
    return;
  }

  mountChart("timeChart", {
    type: "bar",
    data: {
      labels: time.map((t) => `${t.name} (${t.sessions} sessions)`),
      datasets: [
        {
          label: "Minutes",
          data: time.map((t) => t.minutes),
          backgroundColor: c.accent,
          borderRadius: 5,
        },
      ],
    },
    options: {
      indexAxis: "y",
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label: (item) => {
              const t = time[item.dataIndex];
              return `${fmtMinutes(t.minutes)} total · avg ${t.avg !== null ? fmtMinutes(t.avg) : "—"} / session`;
            },
          },
        },
      },
      scales: {
        x: {
          beginAtZero: true,
          grid: { color: c.grid },
          ticks: { color: c.text, callback: (v) => `${v}m` },
          border: { display: false },
        },
        y: { grid: { display: false }, ticks: { color: c.text }, border: { color: c.grid } },
      },
    },
  });
}

// ---------------------------------------------------------------------------
// Weekday performance
// ---------------------------------------------------------------------------
function renderWeekday(data) {
  const rows = data.weekday;
  const c = chartColors();
  mountChart("weekdayChart", {
    type: "bar",
    data: {
      labels: rows.map((w) => w.name.slice(0, 3)),
      datasets: [
        {
          label: "Completion rate (%)",
          data: rows.map((w) => (w.rate === null ? null : w.rate)),
          backgroundColor: rows.map((w) => (w.rate === null ? c.grid : c.accent)),
          borderRadius: 5,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label: (item) => {
              const w = rows[item.dataIndex];
              if (w.rate === null) return "No confirmed decisions";
              return `Rate: ${fmtRate(w.rate)}`;
            },
            afterLabel: (item) => {
              const w = rows[item.dataIndex];
              return `${w.completed} completed · ${w.scheduled} scheduled · ${w.skipped} skipped`;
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
// D · Heatmap
// ---------------------------------------------------------------------------
function heatLevel(completed) {
  if (!completed) return 0;
  if (completed <= 1) return 1;
  if (completed <= 3) return 2;
  if (completed <= 5) return 3;
  return 4;
}

function renderHeatmap(data) {
  const host = document.getElementById("heatmap");
  const days = data.charts.heatmap;
  if (!host) return;
  if (!days.length) {
    host.innerHTML = '<div class="empty" style="padding:24px"><p>No days in this period.</p></div>';
    return;
  }

  const byDate = {};
  days.forEach((d) => (byDate[d.date] = d));

  // Align the first column to a Monday.
  const first = new Date(days[0].date + "T00:00:00");
  first.setDate(first.getDate() - ((first.getDay() + 6) % 7));

  const columns = [];
  const months = [];
  const cursor = new Date(first);
  let lastMonth = -1;
  const lastIso = days[days.length - 1].date;
  while (true) {
    const col = [];
    for (let i = 0; i < 7; i++) {
      col.push(
        new Date(cursor.getTime() + i * 86400000).toISOString().slice(0, 10)
      );
    }
    if (col[0] > lastIso) break;
    columns.push(col);
    const m = cursor.getMonth();
    months.push(m !== lastMonth ? cursor.toLocaleDateString(undefined, { month: "short" }) : "");
    lastMonth = m;
    cursor.setDate(cursor.getDate() + 7);
  }

  const tip = document.getElementById("hmTip");
  let html = `<div class="hm-months">${months.map((m) => `<span>${m}</span>`).join("")}</div><div class="heatmap">`;
  columns.forEach((col) => {
    html += "<div class='hm-week'>";
    col.forEach((iso) => {
      const rec = byDate[iso];
      const inRange = iso >= days[0].date && iso <= lastIso;
      const level = rec ? heatLevel(rec.completed) : 0;
      const label = rec
        ? `${fmtDateLong(iso)}: ${rec.completed} completed / ${rec.scheduled} scheduled${rec.rate !== null ? " · " + fmtRate(rec.rate) : ""}`
        : `${fmtDateLong(iso)}: no data`;
      html += `<button type="button" class="hm-cell l${level}${inRange ? "" : " future"}" data-label="${escapeHtml(label)}"></button>`;
    });
    html += "</div>";
  });
  html += "</div>";
  host.innerHTML = html;

  host.querySelectorAll(".hm-cell").forEach((cell) => {
    cell.addEventListener("mouseenter", () => {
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
// E · Weekly comparison
// ---------------------------------------------------------------------------
function renderWeekly(data) {
  const weeks = data.weekly;
  const c = chartColors();
  mountChart("weekChart", {
    type: "bar",
    data: {
      labels: weeks.map((w) => w.label),
      datasets: [
        { label: "Completion rate (%)", data: weeks.map((w) => w.rate), backgroundColor: c.accent, borderRadius: 4, order: 2 },
        {
          label: "Recorded entries",
          data: weeks.map((w) => w.recorded),
          type: "line",
          borderColor: c.green,
          backgroundColor: c.green,
          tension: 0.3,
          pointRadius: 3,
          yAxisID: "y1",
          order: 1,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      plugins: {
        tooltip: {
          callbacks: {
            afterBody: (items) => {
              const w = weeks[items[0].dataIndex];
              return `Completed ${w.completed} · Not completed ${w.not_completed} · Skipped ${w.skipped} · Not recorded ${w.not_recorded}`;
            },
            label: (item) =>
              item.datasetIndex === 0
                ? item.raw === null
                  ? "Rate: no confirmed data"
                  : `Rate: ${fmtRate(item.raw)}`
                : `Recorded: ${item.raw}`,
          },
        },
      },
      scales: {
        x: { grid: { display: false }, ticks: { color: c.text, maxRotation: 40 }, border: { color: c.grid } },
        y: {
          beginAtZero: true,
          max: 100,
          position: "left",
          grid: { color: c.grid },
          ticks: { color: c.text, callback: (v) => v + "%" },
          border: { display: false },
        },
        y1: {
          beginAtZero: true,
          position: "right",
          grid: { display: false },
          ticks: { color: c.text, precision: 0 },
          border: { display: false },
        },
      },
    },
  });
}

// ---------------------------------------------------------------------------
// F · Monthly comparison (current vs previous month in the range)
// ---------------------------------------------------------------------------
function renderMonthly(data) {
  const months = data.monthly;
  const c = chartColors();

  const last = months[months.length - 1];
  const prev = months.length >= 2 ? months[months.length - 2] : null;
  const labels = prev ? [prev.label, last.label] : [last.label];
  const series = prev ? [prev, last] : [last];

  mountChart("monthChart", {
    type: "bar",
    data: {
      labels,
      datasets: [
        { label: "Completed", data: series.map((m) => m.completed), backgroundColor: c.green, borderRadius: 4 },
        { label: "Not completed", data: series.map((m) => m.not_completed), backgroundColor: c.amber, borderRadius: 4 },
        { label: "Skipped", data: series.map((m) => m.skipped), backgroundColor: c.slate, borderRadius: 4 },
        { label: "Not recorded", data: series.map((m) => m.not_recorded), backgroundColor: c.grid, borderRadius: 4 },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        tooltip: {
          callbacks: {
            afterBody: (items) => {
              const m = series[items[0].dataIndex];
              const rate = m.rate === null ? "no confirmed data" : fmtRate(m.rate);
              const cov = m.coverage === null ? "—" : fmtRate(m.coverage);
              return [`Rate: ${rate}`, `Coverage: ${cov}`, `Duration: ${fmtMinutes(m.duration_minutes)}`];
            },
          },
        },
      },
      scales: {
        x: { grid: { display: false }, ticks: { color: c.text }, border: { color: c.grid } },
        y: {
          beginAtZero: true,
          grid: { color: c.grid },
          ticks: { color: c.text, precision: 0 },
          border: { display: false },
        },
      },
    },
  });
}

// ---------------------------------------------------------------------------
// G · Habit performance (table + individual trend)
// ---------------------------------------------------------------------------
function renderHabitPerformance(data) {
  const habits = data.habits;
  const tbody = document.querySelector("#habitTable tbody");
  const select = document.getElementById("habitSelect");

  if (!habits.length) {
    tbody.innerHTML = '<tr><td colspan="10" class="muted">No habits in this period.</td></tr>';
    select.innerHTML = "";
    return;
  }

  // Rebuild the habit selector on every load, preserving the selection.
  const previousId = select.value;
  select.innerHTML = habits
    .map((h) => `<option value="${h.habit_id}">${escapeHtml(h.habit.name)}</option>`)
    .join("");
  const ids = habits.map((h) => h.habit_id);
  select.value = ids.includes(Number(previousId)) ? previousId : ids[0];
  if (!select.dataset.wired) {
    select.dataset.wired = "1";
    select.addEventListener("change", () =>
      renderHabitTrend(AN.data, Number(select.value))
    );
  }

  tbody.innerHTML = habits
    .map((h) => {
      const rateTxt = h.completion_rate === null ? "—" : fmtRate(h.completion_rate);
      const covTxt = h.coverage === null ? "—" : fmtRate(h.coverage);
      const attain =
        h.attainment_rate === null
          ? "—"
          : `${fmtRate(h.attainment_rate)} <span class="muted small">(${fmtNumber(h.actual_sum, 0)}/${fmtNumber(h.target_sum, 0)})</span>`;
      return `
        <tr data-habit="${h.habit_id}" style="cursor:pointer">
          <td><strong>${escapeHtml(h.habit.name)}</strong><br><span class="small muted">${escapeHtml(h.habit.category)} · ${escapeHtml(h.habit.schedule_label)}</span></td>
          <td class="num">${h.scheduled}</td>
          <td class="num" style="color:var(--green);font-weight:600">${h.completed}</td>
          <td class="num">${h.not_completed}</td>
          <td class="num">${h.skipped}</td>
          <td class="num muted">${h.not_recorded}</td>
          <td class="num"><strong>${rateTxt}</strong></td>
          <td class="num">${covTxt}</td>
          <td class="num">${attain}</td>
          <td class="num">${h.streak_current} <span class="muted small">/ ${h.streak_longest}</span></td>
        </tr>`;
    })
    .join("");

  tbody.querySelectorAll("tr[data-habit]").forEach((row) => {
    row.addEventListener("click", () => {
      select.value = row.dataset.habit;
      renderHabitTrend(data, Number(row.dataset.habit));
      document.getElementById("habitChart").scrollIntoView({ behavior: "smooth", block: "center" });
    });
  });

  renderHabitTrend(data, Number(select.value));
}

function renderHabitTrend(data, habitId) {
  const summary = data.habits.find((h) => h.habit_id === habitId);
  if (!summary) return;

  // Use the habit's own day-by-day records (not the cross-habit aggregate).
  const rows = summary.daily || [];
  const c = chartColors();
  const isValued = summary.habit.tracking_type !== "boolean";

  const statusColor = {
    completed: c.green,
    not_completed: c.amber,
    skipped: c.slate,
    not_recorded: c.grid,
  };

  const datasets = isValued
    ? [
        {
          label: "Recorded value",
          data: rows.map((r) => r.value),
          backgroundColor: rows.map((r) => statusColor[r.status]),
          borderRadius: 3,
          order: 2,
        },
        {
          label: `Target (${fmtNumber(summary.habit.target_value, 0)} ${summary.habit.target_unit})`,
          data: rows.map(() => summary.habit.target_value),
          type: "line",
          borderColor: c.accent,
          borderDash: [6, 4],
          pointRadius: 0,
          borderWidth: 1.5,
          order: 1,
        },
      ]
    : [
        {
          label: "Status",
          data: rows.map((r) => (r.status === "completed" ? 1 : 0)),
          backgroundColor: rows.map((r) => statusColor[r.status]),
          borderRadius: 3,
        },
      ];

  mountChart("habitChart", {
    type: "bar",
    data: {
      labels: rows.map((r) => fmtDateShort(r.date)),
      datasets,
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: isValued },
        tooltip: {
          callbacks: {
            title: (items) => fmtDateLong(rows[items[0].dataIndex].date),
            label: (item) => {
              const r = rows[item.dataIndex];
              const label = statusLabelFor(r.status);
              if (r.status === "not_recorded") return `Not recorded (${label})`;
              if (isValued && item.datasetIndex === 0)
                return `${label} · recorded ${
                  r.value !== null && r.value !== undefined
                    ? fmtNumber(r.value, 1) + " " + (summary.habit.target_unit || "")
                    : "—"
                }`;
              return label;
            },
          },
        },
      },
      scales: {
        x: {
          grid: { display: false },
          ticks: { color: c.text, maxRotation: 0, autoSkipPadding: 12 },
          border: { color: c.grid },
        },
        y: isValued
          ? {
              beginAtZero: true,
              grid: { color: c.grid },
              ticks: { color: c.text },
              border: { display: false },
            }
          : {
              display: false,
              min: 0,
              max: 1.4,
            },
      },
    },
  });
}

function statusLabelFor(status) {
  return (
    {
      completed: "Completed",
      not_completed: "Not completed",
      skipped: "Skipped",
      not_recorded: "Not recorded",
    }[status] || status
  );
}

// ---------------------------------------------------------------------------
// Period switching
// ---------------------------------------------------------------------------
function setPeriod(periodId, start, end) {
  const params = new URLSearchParams();
  params.set("period", periodId);
  if (periodId === "custom") {
    params.set("start", start);
    params.set("end", end);
  }
  window.history.replaceState({}, "", `${window.location.pathname}?${params}`);
  loadAnalytics();
}

document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("#periodTabs button").forEach((btn) =>
    btn.addEventListener("click", () => setPeriod(btn.dataset.period))
  );

  document.getElementById("applyCustom").addEventListener("click", () => {
    const start = document.getElementById("customStart").value;
    const end = document.getElementById("customEnd").value;
    if (!start || !end) {
      toast("Pick both a start and an end date.", "error");
      return;
    }
    if (start > end) {
      toast("Start date must be before the end date.", "error");
      return;
    }
    setPeriod("custom", start, end);
  });

  window.__rerenderCharts = () => {
    if (AN.data) renderAll(AN.data);
  };

  loadAnalytics();
  loadPage(window.getActivePageFromURL() || "analytics");
});
