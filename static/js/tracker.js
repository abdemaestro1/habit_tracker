/* Daily Tracker: record actions for a date, saved immediately (no reload). */

"use strict";

const TRACKER = {
  date: null, // YYYY-MM-DD
  items: [], // [{habit, scheduled, record, history}]
  openNotes: new Set(), // habit ids with the note box open
};

// ---------------------------------------------------------------------------
// Date helpers
// ---------------------------------------------------------------------------
function isoToday() {
  const d = new Date();
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 10);
}

function shiftIso(iso, days) {
  const d = new Date(iso + "T00:00:00");
  d.setDate(d.getDate() + days);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 10);
}

// ---------------------------------------------------------------------------
// Load a day
// ---------------------------------------------------------------------------
async function loadDay(dateIso) {
  const picker = document.getElementById("datePicker");
  if (picker) picker.value = dateIso;

  try {
    const data = await api(`/api/tracker?date=${dateIso}`);
    TRACKER.date = data.date;
    TRACKER.items = data.habits;
    renderDay(data);
  } catch (err) {
    toastErrors(err);
  }
}

function renderDay(data) {
  const label = document.getElementById("trackerDateLabel");
  if (label) {
    label.textContent =
      fmtDateLong(data.date) + (data.is_today ? " · today" : "");
  }

  const status = document.getElementById("dayStatus");
  if (status) {
    const scheduled = data.habits.filter((i) => i.scheduled);
    const done = scheduled.filter((i) => i.record && i.record.status === "completed");
    status.textContent = scheduled.length
      ? `${done.length} / ${scheduled.length} completed`
      : "Nothing scheduled";
    status.className = "badge " + (scheduled.length && done.length === scheduled.length ? "completed" : "accent");
  }

  const nextBtn = document.getElementById("nextDay");
  if (nextBtn) nextBtn.disabled = data.date >= isoToday();

  const list = document.getElementById("trackerList");
  if (!list) return;

  if (data.habits.length === 0) {
    list.innerHTML = `
      <div class="card">
        <div class="empty">
          <div class="empty-icon">＋</div>
          <h3>No habits yet</h3>
          <p>Create habits first — then you can record them here every day.</p>
          <a class="btn btn-primary" href="/habits">Create a habit</a>
        </div>
      </div>`;
    return;
  }

  list.innerHTML = data.habits.map(habitRowHtml).join("");
  wireHabitRows();
}

// ---------------------------------------------------------------------------
// Row rendering
// ---------------------------------------------------------------------------
function habitRowHtml(item) {
  const h = item.habit;
  const rec = item.record;
  const status = rec ? rec.status : "not_recorded";
  const notesOpen = TRACKER.openNotes.has(h.id);

  const typeLabel = escapeHtml(h.tracking_type_label);
  const target = h.target_label
    ? `<span class="target-pill">Target: ${escapeHtml(h.target_label)}</span>`
    : "";

  // History dots (last scheduled days) — click to jump to that date.
  const historyHtml = item.history.length
    ? `<div class="history">${item.history
        .map((d) => {
          const day = new Date(d.date + "T00:00:00");
          const title = `${fmtDateLong(d.date)} — ${statusLabel(d.status)}`;
          return `<button type="button" class="history-dot ${d.status}" data-date="${d.date}" title="${escapeHtml(title)}">${day.getDate()}</button>`;
        })
        .join("")}</div>`
    : "";

  // Value control for duration / count / quantity habits.
  let valueControl = "";
  if (h.tracking_type !== "boolean") {
    const unit = h.target_unit ? escapeHtml(h.target_unit) : "";
    const val = rec && rec.value !== null && rec.value !== undefined ? rec.value : "";
    const attainment = attainmentText(rec, h);
    valueControl = `
      <div class="value-box">
        <input type="number" min="0" step="any" inputmode="decimal"
               class="record-value" data-habit="${h.id}" value="${val}"
               placeholder="0" aria-label="Recorded value">
        <span>${unit}</span>
        ${attainment ? `<span class="badge ${attainment.cls}">${attainment.text}</span>` : ""}
      </div>`;
  }

  const noteValue = rec ? escapeHtml(rec.notes || "") : "";

  return `
    <div class="habit-row status-${status}" data-habit="${h.id}">
      <div class="habit-main">
        <div class="habit-title">
          <strong>${escapeHtml(h.name)}</strong>
          <span class="badge">${typeLabel}</span>
          <span class="badge accent">${escapeHtml(h.schedule_label)}</span>
          ${h.is_demo ? '<span class="badge demo">demo</span>' : ""}
          ${target}
        </div>
        <div class="habit-meta">
          <span>${escapeHtml(h.category)}</span>
          ${h.description ? `<span>${escapeHtml(h.description)}</span>` : ""}
        </div>
        ${valueControl}
        ${historyHtml}
        <div class="note-area ${notesOpen ? "" : "hidden"}">
          <textarea class="record-notes" data-habit="${h.id}" rows="2"
            placeholder="Optional note for this day…">${noteValue}</textarea>
        </div>
        <div class="row" style="margin-top:8px;gap:14px">
          <button type="button" class="note-toggle" data-habit="${h.id}">
            ${notesOpen ? "Hide note" : rec && rec.notes ? "✎ Edit note" : "✎ Add note"}
          </button>
          ${rec ? `<span class="record-info">Saved ${rec.updated_at ? rec.updated_at.slice(0, 16).replace("T", " ") : ""}</span>
                   <button type="button" class="note-toggle" data-delete="${rec.id}" style="color:var(--red)">Delete record</button>` : ""}
          <span class="saved-flag" data-flag="${h.id}">✓ Saved</span>
        </div>
      </div>

      <div class="habit-actions">
        ${!item.scheduled ? '<span class="badge not_recorded">Not scheduled</span>' : ""}
        <div class="record-controls">
          <button type="button" class="btn btn-sm ${status === "completed" ? "btn-primary" : ""}"
                  data-status="completed" data-habit="${h.id}" ${item.scheduled ? "" : "disabled"}>
            ✓ Completed
          </button>
          <button type="button" class="btn btn-sm ${status === "not_completed" ? "btn-primary" : ""}"
                  data-status="not_completed" data-habit="${h.id}" ${item.scheduled ? "" : "disabled"}>
            ✗ Not completed
          </button>
          <button type="button" class="btn btn-sm btn-ghost ${status === "skipped" ? "btn-primary" : ""}"
                  data-status="skipped" data-habit="${h.id}" ${item.scheduled ? "" : "disabled"}>
            ⊘ Skip
          </button>
        </div>
        <span class="badge ${status}">${statusLabel(status)}</span>
      </div>
    </div>`;
}

function statusLabel(status) {
  return (
    {
      completed: "Completed",
      not_completed: "Not completed",
      skipped: "Skipped",
      not_recorded: "Not recorded",
    }[status] || status
  );
}

function attainmentText(rec, h) {
  if (!rec || rec.value === null || rec.value === undefined || !h.target_value) return null;
  const pct = (rec.value / h.target_value) * 100;
  const cls = pct >= 100 ? "completed" : "not_completed";
  return { text: `${Math.round(pct)}% of target`, cls };
}

// ---------------------------------------------------------------------------
// Wire interactions
// ---------------------------------------------------------------------------
function wireHabitRows() {
  const list = document.getElementById("trackerList");
  if (!list) return;

  // Status buttons.
  list.querySelectorAll("[data-status]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const habitId = Number(btn.dataset.habit);
      const status = btn.dataset.status;
      saveRecord(habitId, { status });
    });
  });

  // Value input: save on change (enter / blur).
  list.querySelectorAll(".record-value").forEach((input) => {
    input.addEventListener("change", () => {
      const habitId = Number(input.dataset.habit);
      const item = TRACKER.items.find((i) => i.habit.id === habitId);
      if (!item) return;
      const raw = input.value.trim();
      const payload = {};
      if (raw !== "") payload.value = Number(raw);
      else payload.value = null;

      // Auto-pick status when the user records a value but has no status yet.
      if (!item.record) {
        const target = item.habit.target_value;
        if (target && payload.value !== null) {
          payload.status = payload.value >= target ? "completed" : "not_completed";
        } else {
          payload.status = "not_completed";
        }
      }
      saveRecord(habitId, payload, { keepOpen: true });
    });
  });

  // Notes.
  list.querySelectorAll(".record-notes").forEach((textarea) => {
    textarea.addEventListener(
      "change",
      debounce(() => {
        const habitId = Number(textarea.dataset.habit);
        saveRecord(habitId, { notes: textarea.value }, { keepOpen: true });
      }, 400)
    );
  });

  list.querySelectorAll(".note-toggle[data-habit]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const habitId = Number(btn.dataset.habit);
      if (TRACKER.openNotes.has(habitId)) TRACKER.openNotes.delete(habitId);
      else TRACKER.openNotes.add(habitId);
      const row = btn.closest(".habit-row");
      const area = row.querySelector(".note-area");
      if (area) {
        area.classList.toggle("hidden", !TRACKER.openNotes.has(habitId));
        if (TRACKER.openNotes.has(habitId)) area.querySelector("textarea").focus();
      }
      btn.textContent = TRACKER.openNotes.has(habitId)
        ? "Hide note"
        : btn.textContent.replace("Hide note", "Add note");
    });
  });

  // Delete record.
  list.querySelectorAll("[data-delete]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (!confirm("Delete this record? The day returns to 'not recorded'.")) return;
      try {
        await api(`/api/records/${btn.dataset.delete}`, { method: "DELETE" });
        toast("Record deleted.");
        await loadDay(TRACKER.date);
        notifyChanged();
      } catch (err) {
        toastErrors(err);
      }
    });
  });

  // History dots → jump to that date.
  list.querySelectorAll(".history-dot").forEach((dot) => {
    dot.addEventListener("click", () => loadDay(dot.dataset.date));
  });
}

// ---------------------------------------------------------------------------
// Save (immediate, no page reload)
// ---------------------------------------------------------------------------
async function saveRecord(habitId, patch, opts = {}) {
  const item = TRACKER.items.find((i) => i.habit.id === habitId);
  if (!item) return;

  const current = item.record;
  const payload = {
    habit_id: habitId,
    date: TRACKER.date,
    status: (patch.status || (current && current.status) || "not_completed"),
    value: patch.value !== undefined ? patch.value : current ? current.value : null,
    notes: patch.notes !== undefined ? patch.notes : current ? current.notes : "",
  };

  // Optimistic UI: reflect the new status instantly.
  if (patch.status) {
    const row = document.querySelector(`.habit-row[data-habit="${habitId}"]`);
    if (row) {
      row.className = `habit-row status-${patch.status}`;
      const badge = row.querySelector(".habit-actions > .badge");
      if (badge) {
        badge.textContent = statusLabel(patch.status);
        badge.className = `badge ${patch.status}`;
      }
      row.querySelectorAll("[data-status]").forEach((b) => {
        b.classList.toggle(
          "btn-primary",
          b.dataset.status === patch.status && patch.status !== "not_completed"
        );
      });
    }
  }

  try {
    const res = await api("/api/records", { method: "POST", body: payload });
    item.record = res.record;

    const flag = document.querySelector(`[data-flag="${habitId}"]`);
    if (flag) {
      flag.classList.add("show");
      setTimeout(() => flag.classList.remove("show"), 1500);
    }

    if (!opts.keepOpen) {
      await loadDay(TRACKER.date); // refresh attainment, history, badges
    } else if (patch.status) {
      await loadDay(TRACKER.date);
    }
    notifyChanged();
  } catch (err) {
    toastErrors(err);
    await loadDay(TRACKER.date); // restore truthful state
  }
}

function notifyChanged() {
  // Dashboard re-reads on focus; this keeps other tabs in sync too.
  window.dispatchEvent(new CustomEvent("actionlog:changed"));
}

// ---------------------------------------------------------------------------
// Controls
// ---------------------------------------------------------------------------
document.addEventListener("DOMContentLoaded", () => {
  const picker = document.getElementById("datePicker");
  const initial =
    new URLSearchParams(window.location.search).get("date") || isoToday();
  TRACKER.date = initial <= isoToday() ? initial : isoToday();

  if (picker) {
    picker.max = isoToday();
    picker.value = TRACKER.date;
    picker.addEventListener("change", () => {
      if (picker.value) loadDay(picker.value);
    });
  }

  const prev = document.getElementById("prevDay");
  const next = document.getElementById("nextDay");
  const todayBtn = document.getElementById("todayBtn");

  if (prev) prev.addEventListener("click", () => loadDay(shiftIso(TRACKER.date, -1)));
  if (next)
    next.addEventListener("click", () => {
      const nxt = shiftIso(TRACKER.date, 1);
      if (nxt <= isoToday()) loadDay(nxt);
    });
  if (todayBtn) todayBtn.addEventListener("click", () => loadDay(isoToday()));

  const markAll = document.getElementById("markAllBtn");
  if (markAll) {
    markAll.addEventListener("click", async () => {
      const due = TRACKER.items.filter(
        (i) => i.scheduled && (!i.record || i.record.status !== "completed")
      );
      if (due.length === 0) {
        toast("Everything scheduled is already completed.");
        return;
      }
      const body = {
        records: due.map((i) => ({
          habit_id: i.habit.id,
          date: TRACKER.date,
          status: "completed",
          value: i.habit.tracking_type === "boolean" ? null : i.habit.target_value,
          notes: i.record ? i.record.notes : "",
        })),
      };
      try {
        const res = await api("/api/records/bulk", { method: "POST", body });
        toast(`Marked ${res.saved.length} habit(s) as completed.`);
        await loadDay(TRACKER.date);
        notifyChanged();
      } catch (err) {
        toastErrors(err);
      }
    });
  }

  // Keyboard: left/right arrows change the day when not typing.
  document.addEventListener("keydown", (e) => {
    if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) return;
    if (e.key === "ArrowLeft") loadDay(shiftIso(TRACKER.date, -1));
    if (e.key === "ArrowRight") {
      const nxt = shiftIso(TRACKER.date, 1);
      if (nxt <= isoToday()) loadDay(nxt);
    }
  });

  loadDay(TRACKER.date);
  loadPage(window.getActivePageFromURL() || "tracker");
});
