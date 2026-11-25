/* Habits management: list, create, edit, archive, delete, categories. */

"use strict";

const HABITS = {
  items: [],
  categories: [],
  showArchived: false,
  editingId: null,
  schedule: "daily",
};

// ---------------------------------------------------------------------------
// Load
// ---------------------------------------------------------------------------
async function loadHabits() {
  try {
    const data = await api("/api/habits?include_archived=1");
    HABITS.items = data.habits;
    renderList();
  } catch (err) {
    toastErrors(err);
  }
}

async function loadCategories() {
  try {
    const data = await api("/api/categories");
    HABITS.categories = data.categories;
    renderCategorySelect();
  } catch (err) {
    toastErrors(err);
  }
}

function renderCategorySelect(selectedId) {
  const select = document.getElementById("fCategory");
  if (!select) return;
  const current = selectedId !== undefined ? selectedId : select.value;
  select.innerHTML =
    '<option value="">Uncategorised</option>' +
    HABITS.categories
      .map((c) => `<option value="${c.id}">${escapeHtml(c.name)}</option>`)
      .join("");
  if (current) select.value = current;
}

// ---------------------------------------------------------------------------
// List
// ---------------------------------------------------------------------------
function renderList() {
  const host = document.getElementById("habitsList");
  if (!host) return;

  const visible = HABITS.items.filter((h) =>
    HABITS.showArchived ? true : !h.is_archived
  );
  const archivedCount = HABITS.items.filter((h) => h.is_archived).length;

  const toggle = document.getElementById("toggleArchived");
  if (toggle) {
    toggle.textContent = HABITS.showArchived
      ? "Hide archived"
      : `Show archived${archivedCount ? ` (${archivedCount})` : ""}`;
    toggle.classList.toggle("hidden", archivedCount === 0 && !HABITS.showArchived);
  }

  if (visible.length === 0) {
    host.innerHTML = `
      <div class="card">
        <div class="empty">
          <div class="empty-icon">☰</div>
          <h3>${HABITS.showArchived ? "No archived habits" : "No habits yet"}</h3>
          <p>Habits define what gets tracked. Each habit has a tracking type
             (yes/no, duration, count or quantity) and a weekly schedule.</p>
          <button class="btn btn-primary" type="button" id="emptyNewBtn">Create your first habit</button>
        </div>
      </div>`;
    const btn = document.getElementById("emptyNewBtn");
    if (btn) btn.addEventListener("click", () => openModal());
    return;
  }

  host.innerHTML = visible
    .map((h) => {
      const month = h.month || {};
      const monthTotal = (month.completed || 0) + (month.not_completed || 0) + (month.skipped || 0);
      return `
      <div class="card" data-id="${h.id}">
        <div class="spread">
          <div style="min-width:0">
            <div class="row" style="gap:9px">
              <strong style="font-size:15.5px">${escapeHtml(h.name)}</strong>
              <span class="badge">${escapeHtml(h.tracking_type_label)}</span>
              <span class="badge accent">${escapeHtml(h.schedule_label)}</span>
              ${h.target_label ? `<span class="badge">Target ${escapeHtml(h.target_label)}</span>` : ""}
              ${h.is_archived ? '<span class="badge">Archived</span>' : ""}
              ${h.is_demo ? '<span class="badge demo">demo</span>' : ""}
            </div>
            <div class="habit-meta">
              <span>${escapeHtml(h.category)}</span>
              ${h.description ? `<span>${escapeHtml(h.description)}</span>` : ""}
              <span>Created ${escapeHtml((h.created_at || "").slice(0, 10))}</span>
            </div>
          </div>

          <div class="row" style="gap:8px">
            <span class="small muted">This month: <strong>${month.completed || 0}</strong> completed${
              monthTotal ? ` · ${monthTotal} recorded` : ""
            }</span>
            <button class="btn btn-sm" type="button" data-edit="${h.id}">Edit</button>
            <button class="btn btn-sm" type="button" data-archive="${h.id}">
              ${h.is_archived ? "Restore" : "Archive"}
            </button>
            <button class="btn btn-sm btn-ghost" type="button" data-delete="${h.id}" style="color:var(--red)">Delete</button>
          </div>
        </div>
      </div>`;
    })
    .join("");

  host.querySelectorAll("[data-edit]").forEach((b) =>
    b.addEventListener("click", () => openModal(Number(b.dataset.edit)))
  );
  host.querySelectorAll("[data-archive]").forEach((b) =>
    b.addEventListener("click", () => toggleArchive(Number(b.dataset.archive)))
  );
  host.querySelectorAll("[data-delete]").forEach((b) =>
    b.addEventListener("click", () => deleteHabit(Number(b.dataset.delete)))
  );
}

// ---------------------------------------------------------------------------
// Modal
// ---------------------------------------------------------------------------
function openModal(id = null) {
  HABITS.editingId = id;
  const modal = document.getElementById("habitModal");
  const form = document.getElementById("habitForm");
  form.reset();
  document.getElementById("formErrors").classList.add("hidden");

  const habit = id ? HABITS.items.find((h) => h.id === id) : null;
  document.getElementById("habitModalTitle").textContent = habit
    ? "Edit habit"
    : "New habit";

  if (habit) {
    document.getElementById("fName").value = habit.name;
    document.getElementById("fDescription").value = habit.description || "";
    document.getElementById("fType").value = habit.tracking_type;
    document.getElementById("fTarget").value =
      habit.target_value !== null && habit.target_value !== undefined
        ? habit.target_value
        : "";
    document.getElementById("fUnit").value = habit.target_unit || "";
    setSchedule(habit.schedule_type);
    document
      .querySelectorAll("#weekdayBoxes input")
      .forEach((box) => {
        const on = habit.weekdays.includes(Number(box.value));
        box.checked = on;
        box.closest(".chip").classList.toggle("checked", on);
      });
    renderCategorySelect(habit.category_id || "");
  } else {
    document.getElementById("fType").value = "boolean";
    setSchedule("daily");
    document
      .querySelectorAll("#weekdayBoxes input")
      .forEach((box) => {
        box.checked = false;
        box.closest(".chip").classList.remove("checked");
      });
    renderCategorySelect("");
  }

  syncTypeFields();
  modal.classList.add("open");
  setTimeout(() => document.getElementById("fName").focus(), 50);
}

function closeModal() {
  document.getElementById("habitModal").classList.remove("open");
}

function setSchedule(type) {
  HABITS.schedule = type;
  document.querySelectorAll("#scheduleSeg button").forEach((b) =>
    b.classList.toggle("active", b.dataset.schedule === type)
  );
  document.getElementById("weekdayField").classList.toggle("hidden", type !== "weekly");
}

function syncTypeFields() {
  const type = document.getElementById("fType").value;
  const needsTarget = type !== "boolean";
  document.getElementById("targetFields").classList.toggle("hidden", !needsTarget);

  const unit = document.getElementById("fUnit");
  if (type === "duration") unit.placeholder = "e.g. minutes";
  else if (type === "quantity") unit.placeholder = "e.g. pages, km, glasses";
  else if (type === "count") unit.placeholder = "Optional (e.g. exercises)";
  else unit.placeholder = "";

  const target = document.getElementById("fTarget");
  if (type === "boolean") target.value = "";
}

function showFormErrors(errors) {
  const box = document.getElementById("formErrors");
  if (!errors || !errors.length) {
    box.classList.add("hidden");
    return;
  }
  box.className = "";
  box.innerHTML = `
    <div class="demo-banner" style="border-color:var(--red);background:var(--red-soft);color:var(--red);margin-bottom:14px">
      <span>${errors.map(escapeHtml).join("<br>")}</span>
    </div>`;
}

// ---------------------------------------------------------------------------
// Save
// ---------------------------------------------------------------------------
async function submitHabit(e) {
  e.preventDefault();

  const type = document.getElementById("fType").value;
  const payload = {
    name: document.getElementById("fName").value.trim(),
    description: document.getElementById("fDescription").value.trim(),
    category_id: document.getElementById("fCategory").value || null,
    tracking_type: type,
    target_value: type === "boolean" ? null : document.getElementById("fTarget").value,
    target_unit: type === "boolean" ? "" : document.getElementById("fUnit").value.trim(),
    schedule_type: HABITS.schedule,
    weekdays:
      HABITS.schedule === "weekly"
        ? Array.from(
            document.querySelectorAll("#weekdayBoxes input:checked")
          ).map((b) => Number(b.value))
        : [0, 1, 2, 3, 4, 5, 6],
  };

  const btn = document.getElementById("saveHabitBtn");
  btn.disabled = true;
  try {
    if (HABITS.editingId) {
      await api(`/api/habits/${HABITS.editingId}`, { method: "PUT", body: payload });
      toast("Habit updated.");
    } else {
      await api("/api/habits", { method: "POST", body: payload });
      toast("Habit created.");
    }
    closeModal();
    await loadHabits();
  } catch (err) {
    showFormErrors(err.errors || [String(err)]);
  } finally {
    btn.disabled = false;
  }
}

// ---------------------------------------------------------------------------
// Archive / delete
// ---------------------------------------------------------------------------
async function toggleArchive(id) {
  const habit = HABITS.items.find((h) => h.id === id);
  if (!habit) return;
  try {
    await api(`/api/habits/${id}/archive`, {
      method: "POST",
      body: { archived: !habit.is_archived },
    });
    toast(habit.is_archived ? "Habit restored." : "Habit archived.");
    await loadHabits();
  } catch (err) {
    toastErrors(err);
  }
}

async function deleteHabit(id) {
  const habit = HABITS.items.find((h) => h.id === id);
  if (!habit) return;
  const ok = confirm(
    `Delete "${habit.name}" permanently?\n\nThis removes the habit and ALL of its records. ` +
      "This cannot be undone (use Settings > Backup first if unsure)."
  );
  if (!ok) return;
  try {
    await api(`/api/habits/${id}`, { method: "DELETE", body: { confirm: true } });
    toast("Habit deleted.");
    await loadHabits();
  } catch (err) {
    toastErrors(err);
  }
}

// ---------------------------------------------------------------------------
// Custom category
// ---------------------------------------------------------------------------
async function saveCategory() {
  const input = document.getElementById("fCategoryName");
  const name = input.value.trim();
  if (!name) return;
  try {
    const res = await api("/api/categories", { method: "POST", body: { name } });
    HABITS.categories.push(res.category);
    renderCategorySelect(res.category.id);
    document.getElementById("categoryModal").classList.remove("open");
    input.value = "";
    toast("Category added.");
  } catch (err) {
    toastErrors(err);
  }
}

// ---------------------------------------------------------------------------
// Init
// ---------------------------------------------------------------------------
document.addEventListener("DOMContentLoaded", () => {
  loadCategories();
  loadHabits();

  document.getElementById("newHabitBtn").addEventListener("click", () => openModal());
  document.getElementById("toggleArchived").addEventListener("click", () => {
    HABITS.showArchived = !HABITS.showArchived;
    renderList();
  });

  document.getElementById("habitForm").addEventListener("submit", submitHabit);
  document.getElementById("fType").addEventListener("change", syncTypeFields);

  document.querySelectorAll("#scheduleSeg button").forEach((b) =>
    b.addEventListener("click", () => setSchedule(b.dataset.schedule))
  );

  document.querySelectorAll("#weekdayBoxes .chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      setTimeout(() => {
        const box = chip.querySelector("input");
        chip.classList.toggle("checked", box.checked);
      }, 0);
    });
  });

  // Modal close buttons.
  document.querySelectorAll("[data-close]").forEach((btn) =>
    btn.addEventListener("click", () => {
      btn.closest(".modal-backdrop").classList.remove("open");
    })
  );
  document.querySelectorAll(".modal-backdrop").forEach((backdrop) => {
    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop) backdrop.classList.remove("open");
    });
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape")
      document.querySelectorAll(".modal-backdrop.open").forEach((m) =>
        m.classList.remove("open")
      );
  });

  document.getElementById("addCategoryLink").addEventListener("click", (e) => {
    e.preventDefault();
    document.getElementById("categoryModal").classList.add("open");
    setTimeout(() => document.getElementById("fCategoryName").focus(), 50);
  });
  document.getElementById("saveCategoryBtn").addEventListener("click", saveCategory);
  document.getElementById("fCategoryName").addEventListener("keydown", (e) => {
    if (e.key === "Enter") saveCategory();
  });
});
