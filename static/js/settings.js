/* Settings: theme, sample data, backup/restore, categories, reset. */

"use strict";

async function refreshStatus() {
  try {
    const s = await api("/api/settings/status");
    const set = (id, v) => {
      const el = document.getElementById(id);
      if (el) el.textContent = v;
    };
    set("statHabits", s.habits);
    set("statArchived", s.archived);
    set("statRecords", s.records);

    const badge = document.getElementById("demoBadge");
    if (badge) {
      badge.textContent = s.demo ? "demo data present" : "no demo data";
      badge.className = "badge " + (s.demo ? "demo" : "");
    }
    const clearBtn = document.getElementById("clearDemoBtn");
    if (clearBtn) clearBtn.classList.toggle("hidden", !s.demo);
  } catch (err) {
    /* non-critical */
  }
}

// ---------------------------------------------------------------------------
// Sample data
// ---------------------------------------------------------------------------
async function generateDemo() {
  const btn = document.getElementById("genDemoBtn");
  btn.disabled = true;
  try {
    await api("/api/settings/sample-data", {
      method: "POST",
      body: { action: "generate", days: 90 },
    });
    toast("90 days of sample data generated (flagged as demo).");
    await refreshStatus();
    window.location.reload();
  } catch (err) {
    toastErrors(err);
    btn.disabled = false;
  }
}

async function clearDemo() {
  if (!confirm("Remove all sample data? Your own habits and records are kept."))
    return;
  const btn = document.getElementById("clearDemoBtn");
  btn.disabled = true;
  try {
    await api("/api/settings/sample-data", {
      method: "POST",
      body: { action: "clear" },
    });
    toast("Sample data removed.");
    window.location.reload();
  } catch (err) {
    toastErrors(err);
    btn.disabled = false;
  }
}

// ---------------------------------------------------------------------------
// Backup restore
// ---------------------------------------------------------------------------
async function restoreBackup(file) {
  const resultBox = document.getElementById("restoreResult");
  resultBox.innerHTML = '<span class="muted small">Reading backup…</span>';

  let payload;
  try {
    payload = JSON.parse(await file.text());
  } catch (e) {
    resultBox.innerHTML =
      '<span style="color:var(--red)">That file is not valid JSON.</span>';
    return;
  }

  const mode =
    (document.querySelector('input[name="restoreMode"]:checked') || {}).value ||
    "merge";

  if (mode === "replace") {
    const ok = confirm(
      "Replace mode REMOVES all current habits and records before importing the backup.\n\nContinue?"
    );
    if (!ok) {
      resultBox.innerHTML = '<span class="muted small">Restore cancelled.</span>';
      return;
    }
  }

  try {
    const res = await api("/api/settings/restore", {
      method: "POST",
      body: { backup: payload, mode },
    });
    resultBox.innerHTML = `
      <div class="demo-banner" style="background:var(--green-soft);border-color:var(--green);color:var(--green)">
        <span>Restore complete (${escapeHtml(res.mode)} mode): ${res.habits_created} habit(s),
        ${res.records_written} record(s) written.
        ${res.warnings && res.warnings.length ? "<br>Warnings: " + res.warnings.map(escapeHtml).join("; ") : ""}</span>
      </div>`;
    await refreshStatus();
    toast("Backup restored.");
  } catch (err) {
    resultBox.innerHTML = `<span style="color:var(--red)">${escapeHtml(
      (err.errors || [String(err)]).join(" ")
    )}</span>`;
  }
}

// ---------------------------------------------------------------------------
// Categories
// ---------------------------------------------------------------------------
async function loadCategories() {
  try {
    const data = await api("/api/categories");
    const host = document.getElementById("categoryList");
    host.innerHTML = data.categories
      .map(
        (c) => `
        <span class="chip checked" style="cursor:default">
          ${escapeHtml(c.name)}
          <button type="button" class="icon-x" data-del-cat="${c.id}"
            title="Delete category" style="font-size:14px;padding:0 2px">×</button>
        </span>`
      )
      .join("");

    host.querySelectorAll("[data-del-cat]").forEach((btn) =>
      btn.addEventListener("click", async () => {
        try {
          await api(`/api/settings/categories/${btn.dataset.delCat}`, {
            method: "DELETE",
          });
          toast("Category deleted.");
          loadCategories();
        } catch (err) {
          toastErrors(err);
        }
      })
    );
  } catch (err) {
    toastErrors(err);
  }
}

async function addCategory() {
  const input = document.getElementById("newCategory");
  const name = input.value.trim();
  if (!name) return;
  try {
    await api("/api/settings/categories", { method: "POST", body: { name } });
    input.value = "";
    toast("Category added.");
    loadCategories();
  } catch (err) {
    toastErrors(err);
  }
}

// ---------------------------------------------------------------------------
// Reset
// ---------------------------------------------------------------------------
async function resetAll() {
  const ok = confirm(
    "Delete ALL habits and records?\n\nThis cannot be undone. Download a backup first."
  );
  if (!ok) return;
  try {
    await api("/api/settings/reset", { method: "POST", body: { confirm: true } });
    toast("All habits and records deleted.");
    window.location.href = "/";
  } catch (err) {
    toastErrors(err);
  }
}

// ---------------------------------------------------------------------------
// Init
// ---------------------------------------------------------------------------
document.addEventListener("DOMContentLoaded", () => {
  const themeBtn = document.getElementById("themeBtn");
  if (themeBtn) {
    themeBtn.addEventListener("click", () => {
      const current = document.documentElement.getAttribute("data-theme");
      applyTheme(current === "dark" ? "light" : "dark");
    });
  }

  const gen = document.getElementById("genDemoBtn");
  if (gen) gen.addEventListener("click", generateDemo);

  const clear = document.getElementById("clearDemoBtn");
  if (clear) clear.addEventListener("click", clearDemo);

  const pick = document.getElementById("restorePickBtn");
  const file = document.getElementById("restoreFile");
  if (pick && file) {
    pick.addEventListener("click", () => file.click());
    file.addEventListener("change", () => {
      if (file.files[0]) restoreBackup(file.files[0]);
      file.value = "";
    });
  }

  const addCat = document.getElementById("addCategoryBtn");
  if (addCat) addCat.addEventListener("click", addCategory);
  const catInput = document.getElementById("newCategory");
  if (catInput)
    catInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter") addCategory();
    });

  const reset = document.getElementById("resetBtn");
  if (reset) reset.addEventListener("click", resetAll);

  loadCategories();
  refreshStatus();
  loadPage(window.getActivePageFromURL() || "settings");
});
