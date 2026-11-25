/* Reports: build, render, print, CSV export. */

"use strict";

const REPORT = { data: null, period: null, start: null, end: null };

async function loadReport() {
  const params = new URLSearchParams(window.location.search);
  const period = params.get("period") || "last_30_days";
  const start = params.get("start");
  const end = params.get("end");

  let url = `/api/report?period=${encodeURIComponent(period)}`;
  if (period === "custom") {
    url = `/api/report?period=custom&start=${encodeURIComponent(start || "")}&end=${encodeURIComponent(end || "")}`;
  }

  try {
    const data = await api(url);
    REPORT.data = data;
    REPORT.period = data.period;
    renderReport(data);
    updateExportLinks(data.period);
  } catch (err) {
    toastErrors(err);
    document.getElementById("reportRoot").innerHTML = `
      <div class="card"><div class="empty">
        <h3>Could not build the report</h3>
        <p>${escapeHtml((err.errors || [String(err)]).join(" "))}</p>
      </div></div>`;
  }
}

function updateExportLinks(period) {
  const csv = document.getElementById("csvBtn");
  const qs =
    period.id === "custom"
      ? `period=custom&start=${period.start}&end=${period.end}`
      : `period=${period.id}`;
  csv.href = `/reports/export.csv?${qs}`;
}

// ---------------------------------------------------------------------------
// Render
// ---------------------------------------------------------------------------
function renderReport(r) {
  const t = r.totals;
  const d = r.deltas;
  const host = document.getElementById("reportRoot");

  const rateTxt = t.completion_rate === null ? "—" : fmtRate(t.completion_rate);
  const covTxt = t.coverage === null ? "—" : fmtRate(t.coverage);

  const best = r.best_habits.length
    ? r.best_habits
        .map(
          (h) => `<tr>
            <td><strong>${escapeHtml(h.name)}</strong></td>
            <td class="muted">${escapeHtml(h.category)}</td>
            <td class="num">${h.completed}/${h.completed + h.not_completed}</td>
            <td class="num"><strong>${h.completion_rate === null ? "—" : fmtRate(h.completion_rate)}</strong></td>
            <td class="num">${h.coverage === null ? "—" : fmtRate(h.coverage)}</td>
            <td class="num">${fmtNumber(h.duration_minutes, 0)} min</td>
          </tr>`
        )
        .join("")
    : '<tr><td colspan="6" class="muted">No habit had a confirmed completion decision in this period.</td></tr>';

  const worst = r.lowest_habits.length
    ? r.lowest_habits
        .map(
          (h) => `<tr>
            <td><strong>${escapeHtml(h.name)}</strong></td>
            <td class="muted">${escapeHtml(h.category)}</td>
            <td class="num">${h.completed}/${h.completed + h.not_completed}</td>
            <td class="num"><strong>${h.completion_rate === null ? "—" : fmtRate(h.completion_rate)}</strong></td>
            <td class="num">${h.not_recorded} not recorded</td>
            <td class="num">${h.skipped} skipped</td>
          </tr>`
        )
        .join("")
    : '<tr><td colspan="6" class="muted">No data to rank.</td></tr>';

  const weekdays = r.most_active_weekdays.length
    ? r.most_active_weekdays
        .map(
          (w) => `<li><strong>${escapeHtml(w.name)}</strong> — ${fmtRate(w.rate)} completion rate (${w.completed} completed of ${w.scheduled} scheduled)</li>`
        )
        .join("")
    : "<li>No weekday data in this period.</li>";

  const deltasHtml = `
    <span class="delta ${d.completed > 0 ? "up" : d.completed < 0 ? "down" : ""}">
      completed ${d.completed >= 0 ? "+" : ""}${fmtNumber(d.completed)}
    </span>
    <span class="delta ${d.not_completed < 0 ? "up" : d.not_completed > 0 ? "down" : ""}">
      not completed ${d.not_completed >= 0 ? "+" : ""}${fmtNumber(d.not_completed)}
    </span>
    <span class="delta ${d.skipped === 0 ? "" : ""}">skipped ${d.skipped >= 0 ? "+" : ""}${fmtNumber(d.skipped)}</span>
    <span class="delta ${d.recorded > 0 ? "up" : d.recorded < 0 ? "down" : ""}">
      recorded ${d.recorded >= 0 ? "+" : ""}${fmtNumber(d.recorded)}
    </span>
    ${
      d.completion_rate === null
        ? '<span class="delta">rate: no comparison</span>'
        : `<span class="delta ${d.completion_rate > 0 ? "up" : d.completion_rate < 0 ? "down" : ""}">rate ${d.completion_rate >= 0 ? "+" : ""}${fmtNumber(d.completion_rate, 1)} pts</span>`
    }`;

  host.innerHTML = `
    <div class="card">
      <div class="report-header">
        <div>
          <h2>ActionLog report</h2>
          <div class="report-meta mt-1">
            Period: <strong>${escapeHtml(r.period.display)}</strong>
            (${escapeHtml(r.period.id)})<br>
            Compared with: <strong>${escapeHtml(r.previous_period.display)}</strong><br>
            Generated: ${escapeHtml(r.generated_at)} · all values computed from stored records
          </div>
        </div>
        <div class="deltas">${deltasHtml}</div>
      </div>

      <div class="divider"></div>

      <div class="stat-grid">
        <div class="stat">
          <div class="label">Completion rate</div>
          <div class="value">${rateTxt}</div>
          <div class="hint">completed ÷ (completed + not completed)</div>
        </div>
        <div class="stat">
          <div class="label">Completed</div>
          <div class="value">${fmtNumber(t.completed)}</div>
          <div class="hint">of ${fmtNumber(t.scheduled)} scheduled</div>
        </div>
        <div class="stat">
          <div class="label">Not completed</div>
          <div class="value">${fmtNumber(t.not_completed)}</div>
          <div class="hint">confirmed misses</div>
        </div>
        <div class="stat">
          <div class="label">Skipped</div>
          <div class="value">${fmtNumber(t.skipped)}</div>
          <div class="hint">excluded from the rate</div>
        </div>
        <div class="stat">
          <div class="label">Not recorded</div>
          <div class="value">${fmtNumber(t.not_recorded)}</div>
          <div class="hint">missing data, not failures</div>
        </div>
        <div class="stat">
          <div class="label">Logging coverage</div>
          <div class="value">${covTxt}</div>
          <div class="hint">${fmtNumber(t.recorded)} entries stored</div>
        </div>
        <div class="stat">
          <div class="label">Time invested</div>
          <div class="value">${fmtMinutes(t.duration_minutes)}</div>
          <div class="hint">${t.avg_duration_minutes !== null ? "avg " + fmtMinutes(t.avg_duration_minutes) + " / session" : "no duration records"}</div>
        </div>
        <div class="stat">
          <div class="label">Active days</div>
          <div class="value">${fmtNumber(t.active_days)}<small> / ${fmtNumber(t.days)}</small></div>
          <div class="hint">days with ≥1 completed action</div>
        </div>
      </div>
    </div>

    <div class="grid grid-2 mt-3">
      <div class="card">
        <div class="card-head"><div><h2>Completion trend</h2><p>Daily rate across the period</p></div></div>
        <div class="chart-box short"><canvas id="reportTrend"></canvas></div>
      </div>
      <div class="card">
        <div class="card-head"><div><h2>Activity distribution</h2><p>Recorded outcomes per habit</p></div></div>
        <div class="chart-box short"><canvas id="reportDist"></canvas></div>
      </div>
    </div>

    <div class="card mt-3 report-section">
      <div class="card-head"><div><h2>Best-performing habits</h2><p>Highest completion rate (only habits with confirmed decisions)</p></div></div>
      <div class="table-wrap">
        <table class="data">
          <thead><tr><th>Habit</th><th>Category</th><th class="num">Done / decisions</th><th class="num">Rate</th><th class="num">Coverage</th><th class="num">Time</th></tr></thead>
          <tbody>${best}</tbody>
        </table>
      </div>
    </div>

    <div class="card mt-3 report-section">
      <div class="card-head"><div><h2>Lowest completion rates</h2><p>Habits with the most confirmed misses</p></div></div>
      <div class="table-wrap">
        <table class="data">
          <thead><tr><th>Habit</th><th>Category</th><th class="num">Done / decisions</th><th class="num">Rate</th><th class="num">Not recorded</th><th class="num">Skipped</th></tr></thead>
          <tbody>${worst}</tbody>
        </table>
      </div>
    </div>

    <div class="grid grid-2 mt-3">
      <div class="card report-section">
        <div class="card-head"><div><h2>Most active weekdays</h2><p>Ranked by completion rate</p></div></div>
        <ol class="trend-list">${weekdays}</ol>
        <div class="chart-box short mt-2"><canvas id="reportWeekday"></canvas></div>
      </div>

      <div class="card report-section">
        <div class="card-head"><div><h2>Observable trends</h2><p>Descriptive statements only — no causes are inferred</p></div></div>
        <ol class="trend-list">
          ${r.trends.map((line) => `<li>${escapeHtml(line)}</li>`).join("")}
        </ol>
      </div>
    </div>

    <p class="small muted mt-3">
      This report describes recorded behaviour only. ActionLog does not diagnose
      personality traits, mental health conditions, or the reasons behind any
      pattern shown here.
    </p>
  `;

  renderReportCharts(r);
}

// ---------------------------------------------------------------------------
// Charts
// ---------------------------------------------------------------------------
function renderReportCharts(r) {
  const c = chartColors();

  mountChart("reportTrend", {
    type: "line",
    data: {
      labels: r.charts.trend.map((p) => p.label),
      datasets: [
        {
          label: "Completion rate (%)",
          data: r.charts.trend.map((p) => (p.rate === null ? null : p.rate)),
          borderColor: c.accent,
          backgroundColor: c.accent + "1f",
          fill: true,
          tension: 0.25,
          spanGaps: false,
          pointRadius: 0,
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
            title: (items) => fmtDateLong(r.charts.trend[items[0].dataIndex].date),
            label: (item) =>
              item.raw === null ? "No confirmed data" : `Rate: ${fmtRate(item.raw)}`,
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

  const dist = r.charts.distribution;
  mountChart("reportDist", {
    type: "bar",
    data: {
      labels: dist.map((d) => d.name),
      datasets: [
        { label: "Completed", data: dist.map((d) => d.completed), backgroundColor: c.green, borderRadius: 4 },
        { label: "Not completed", data: dist.map((d) => d.not_completed), backgroundColor: c.amber, borderRadius: 4 },
        { label: "Skipped", data: dist.map((d) => d.skipped), backgroundColor: c.slate, borderRadius: 4 },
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
              const missing = d.not_recorded;
              return [
                d.rate === null ? "Rate: no confirmed decisions" : `Rate: ${fmtRate(d.rate)}`,
                `Not recorded: ${missing}`,
              ];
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

  const wk = r.charts.weekday;
  mountChart("reportWeekday", {
    type: "bar",
    data: {
      labels: wk.map((w) => w.name.slice(0, 3)),
      datasets: [
        {
          label: "Completion rate (%)",
          data: wk.map((w) => (w.rate === null ? null : w.rate)),
          backgroundColor: wk.map((w) => (w.rate === null ? c.grid : c.accent)),
          borderRadius: 4,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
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
// Controls
// ---------------------------------------------------------------------------
function setPeriod(periodId, start, end) {
  const params = new URLSearchParams();
  params.set("period", periodId);
  if (periodId === "custom") {
    params.set("start", start);
    params.set("end", end);
  }
  window.history.replaceState({}, "", `${window.location.pathname}?${params}`);
  loadReport();
}

document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("#periodTabs button").forEach((btn) =>
    btn.addEventListener("click", () => setPeriod(btn.dataset.period))
  );

  document.getElementById("applyCustom").addEventListener("click", () => {
    const start = document.getElementById("customStart").value;
    const end = document.getElementById("customEnd").value;
    if (!start || !end || start > end) {
      toast("Pick a valid start and end date.", "error");
      return;
    }
    setPeriod("custom", start, end);
  });

  document.getElementById("printBtn").addEventListener("click", () => {
    // Print to paper or "Save as PDF" via the browser's print dialog.
    window.print();
  });

  window.__rerenderCharts = () => {
    if (REPORT.data) renderReport(REPORT.data);
  };

  loadReport();
  loadPage(window.getActivePageFromURL() || "reports");
});
