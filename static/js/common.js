/* ActionLog shared utilities: API helpers, toasts, theme, formatting. */

"use strict";

// ---------------------------------------------------------------------------
// API
// ---------------------------------------------------------------------------
async function api(url, options = {}) {
  const opts = {
    headers: { "Content-Type": "application/json" },
    ...options,
  };
  if (opts.body && typeof opts.body !== "string") {
    opts.body = JSON.stringify(opts.body);
  }
  const res = await fetch(url, opts);
  let data = null;
  try {
    data = await res.json();
  } catch (e) {
    data = null;
  }
  if (!res.ok) {
    const messages =
      data && Array.isArray(data.errors) && data.errors.length
        ? data.errors
        : [`Request failed (${res.status}).`];
    const err = new Error(messages.join(" "));
    err.errors = messages;
    err.status = res.status;
    throw err;
  }
  return data;
}

// ---------------------------------------------------------------------------
// Toasts
// ---------------------------------------------------------------------------
function toast(message, kind = "info", timeout = 2600) {
  const host = document.getElementById("toasts");
  if (!host) return;
  const el = document.createElement("div");
  el.className = "toast" + (kind === "error" ? " error" : "");
  el.textContent = message;
  host.appendChild(el);
  setTimeout(() => {
    el.style.opacity = "0";
    el.style.transition = "opacity .25s ease";
    setTimeout(() => el.remove(), 260);
  }, timeout);
}

function toastErrors(err) {
  const messages =
    err && Array.isArray(err.errors) ? err.errors : [String(err)];
  messages.forEach((m) => toast(m, "error", 3600));
}

// ---------------------------------------------------------------------------
// Theme (light by default, persisted locally)
// ---------------------------------------------------------------------------
function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  const label = document.getElementById("themeLabel");
  const icon = document.getElementById("themeIcon");
  if (label) label.textContent = theme === "dark" ? "Light theme" : "Dark theme";
  if (icon) icon.textContent = theme === "dark" ? "◑" : "◐";
  try {
    localStorage.setItem("actionlog-theme", theme);
  } catch (e) { /* private mode */ }
  if (window.__onThemeChange) window.__onThemeChange(theme);
}

function initTheme() {
  let stored = null;
  try {
    stored = localStorage.getItem("actionlog-theme");
  } catch (e) { /* ignore */ }
  applyTheme(stored === "dark" ? "dark" : "light");
}

// ---------------------------------------------------------------------------
// Formatting
// ---------------------------------------------------------------------------
function fmtNumber(value, digits = 0) {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return Number(value).toLocaleString(undefined, {
    maximumFractionDigits: digits,
    minimumFractionDigits: 0,
  });
}

function fmtRate(value) {
  if (value === null || value === undefined) return "—";
  return `${fmtNumber(value, 1)}%`;
}

function fmtMinutes(value) {
  if (value === null || value === undefined) return "—";
  const n = Number(value);
  if (n < 60) return `${fmtNumber(n, n % 1 ? 1 : 0)} min`;
  const h = Math.floor(n / 60);
  const m = Math.round(n % 60);
  return m ? `${h}h ${m}m` : `${h}h`;
}

function fmtDateShort(iso) {
  if (!iso) return "";
  const d = new Date(iso + (iso.length === 10 ? "T00:00:00" : ""));
  return d.toLocaleDateString(undefined, { day: "2-digit", month: "short" });
}

function fmtDateLong(iso) {
  if (!iso) return "";
  const d = new Date(iso + (iso.length === 10 ? "T00:00:00" : ""));
  return d.toLocaleDateString(undefined, {
    weekday: "short",
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function debounce(fn, ms = 300) {
  let t;
  return (...args) => {
    clearTimeout(t);
    t = setTimeout(() => fn(...args), ms);
  };
}

function qs(name) {
  return new URLSearchParams(window.location.search).get(name);
}

function setQs(params) {
  const url = new URL(window.location.href);
  Object.entries(params).forEach(([k, v]) => {
    if (v === null || v === undefined || v === "") url.searchParams.delete(k);
    else url.searchParams.set(k, v);
  });
  window.history.replaceState({}, "", url);
}

// ---------------------------------------------------------------------------
// Chart.js defaults (theme aware)
// ---------------------------------------------------------------------------
function chartColors() {
  const css = getComputedStyle(document.documentElement);
  return {
    text: css.getPropertyValue("--text-muted").trim() || "#6b7280",
    grid: css.getPropertyValue("--border").trim() || "#e4e7ec",
    accent: css.getPropertyValue("--accent").trim() || "#2563eb",
    green: css.getPropertyValue("--green").trim() || "#16a34a",
    amber: css.getPropertyValue("--amber").trim() || "#d97706",
    red: css.getPropertyValue("--red").trim() || "#dc2626",
    slate: css.getPropertyValue("--slate").trim() || "#64748b",
    surface: css.getPropertyValue("--surface").trim() || "#ffffff",
  };
}

function applyChartDefaults() {
  if (typeof Chart === "undefined") return;
  const c = chartColors();
  Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
  Chart.defaults.font.size = 12;
  Chart.defaults.color = c.text;
  Chart.defaults.borderColor = c.grid;
  Chart.defaults.plugins.legend.labels.usePointStyle = true;
  Chart.defaults.plugins.legend.labels.boxWidth = 8;
  Chart.defaults.plugins.tooltip.backgroundColor =
    getComputedStyle(document.documentElement).getPropertyValue("--text-strong").trim() ||
    "#111";
  Chart.defaults.plugins.tooltip.titleColor = "#fff";
  Chart.defaults.plugins.tooltip.bodyColor = "#fff";
  Chart.defaults.plugins.tooltip.padding = 10;
  Chart.defaults.plugins.tooltip.cornerRadius = 7;
  Chart.defaults.animation.duration = 250;
}

function baseScales(showY = true) {
  const c = chartColors();
  return {
    x: {
      grid: { display: false },
      ticks: { color: c.text, maxRotation: 0, autoSkipPadding: 14 },
      border: { color: c.grid },
    },
    y: showY
      ? {
          beginAtZero: true,
          grid: { color: c.grid },
          ticks: { color: c.text, precision: 0 },
          border: { display: false },
        }
      : { display: false },
  };
}

// ---------------------------------------------------------------------------
// Global chart registry: destroy before re-creating (avoids leaks)
// ---------------------------------------------------------------------------
const _charts = {};
function mountChart(id, config) {
  const canvas = document.getElementById(id);
  if (!canvas || typeof Chart === "undefined") return null;
  if (_charts[id]) _charts[id].destroy();
  _charts[id] = new Chart(canvas.getContext("2d"), config);
  return _charts[id];
}

// ---------------------------------------------------------------------------
// Global state: which page is active, DOM roots and IDs
// ---------------------------------------------------------------------------
const shared = {
  state: { slug: "dashboard" },
  roots: {
    main: document.querySelector(".main"),
    header: document.querySelector("header"),
    aside: document.querySelector(".aside"),
    content: document.querySelector(".content"),
  },
  lastFocused: null,
};

// ---------------------------------------------------------------------------
// Soft page navigation
// ---------------------------------------------------------------------------
/**
 * Switches the visible page slug. Called from the nav bar, command
 * palette, or deep-link with `?page=dashboard` — it does a full DOM
 * swap and restores focus / scroll state.
 */
async function loadPage(slug) {
  const allowed = ["dashboard", "tracker", "analytics", "reports", "habits", "settings"];
  if (!allowed.includes(slug)) return false;

  // If the same page, just re-run its init data payload.
  if (shared.state.slug === slug) {
    const initFn = window[`__${slug}Init`];
    if (initFn) await initFn();
    return true;
  }

  const content = document.querySelector(".content");
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // --- Leave phase: fade current content out (skip on first paint) --------
  if (content && !reduceMotion && shared.state.slug) {
    content.classList.remove("page-enter");
    content.classList.add("page-leave");
    // Wait for the CSS leave animation (0.16s + up to 100ms stagger).
    await new Promise((r) => setTimeout(r, 240));
    // Hold the container invisible while we fetch/swap so the faded nodes
    // never snap back to opacity 1 (that snap was the light flash).
    content.classList.remove("page-leave");
    content.style.opacity = "0";
  }

  // 1. Unload the previous page (run its cleanup if present).
  const prevInit = window[`__${shared.state.slug}Cleanup`];
  if (prevInit) await prevInit();

  // 2. Swap the active class on the nav links + slide the indicator.
  const navLinks = document.querySelectorAll(".nav-link");
  navLinks.forEach((a) => a.classList.toggle("active", a.href.includes(`/${slug}`)));
  const indicator = document.getElementById("navIndicator");
  const nextLink = document.querySelector(`.nav-link[href="/${slug}"]`);
  if (indicator && nextLink) {
    const nav = indicator.parentElement;
    const top = nextLink.offsetTop;
    indicator.style.height = `${nextLink.offsetHeight}px`;
    indicator.style.transform = `translateY(${top}px)`;
    indicator.classList.add("on");
    void nav; // silence unused
  }

  // 3. Show the new page content.
  const wrapper = document.querySelector(".app");
  wrapper.dataset.page = slug;

  // Top progress bar: start → 68% while fetching.
  const progress = document.getElementById("navProgress");
  if (progress) {
    progress.classList.remove("done", "fade");
    progress.classList.add("on");
  }

  // Fetch the new page payload via JSON API (no page reload).
  try {
    const res = await fetch(`/api/page?slug=${slug}`, { credentials: "same-origin" });
    if (!res.ok) throw new Error("page load " + res.status);
    const data = await res.json();

    // Set the page in localStorage for back/forward restore.
    localStorage.setItem("actionlog-active-page", slug);
    localStorage.setItem("actionlog-page-data", JSON.stringify(data));

    // 4. Run the new page's init with the payload.
    shared.state.slug = slug;
    const initFn = window[`__${slug}Init`];
    if (initFn) await initFn(data);
  } catch (err) {
    toastErrors(err);
    // fallback to a full navigation.
    window.location.href = `/${slug}`;
    return false;
  }

  // Progress bar: complete → fade out.
  if (progress) {
    progress.classList.add("done");
    setTimeout(() => {
      progress.classList.add("fade");
      setTimeout(() => {
        progress.classList.remove("on", "done", "fade");
      }, 260);
    }, 160);
  }

  // --- Enter phase: stagger the new content in ----------------------------
  if (content) {
    content.style.opacity = ""; // release the leave hold
    if (!reduceMotion) {
      // Force reflow so the animation restarts even if class was already off.
      void content.offsetWidth;
      content.classList.add("page-enter");
      // Remove after the longest stagger (360ms) + duration (400ms).
      setTimeout(() => content.classList.remove("page-enter"), 900);
    }
  }

  // 5. Restore focus to the first focusable element inside the new page.
  await focusFirstInPage();

  return true;
}

/** Scrolls to the first focusable element inside the new page and restores
 *  the previously focused element if it's still in the DOM. */
async function focusFirstInPage() {
  // Restore previously focused element if it survived.
  if (shared.lastFocused && document.contains(shared.lastFocused)) {
    try { shared.lastFocused.focus(); } catch (e) {}
    shared.lastFocused = null;
    return;
  }

  // Otherwise find the first focusable inside the main content.
  const main = document.querySelector(".main");
  if (!main) return;

  // Inputs, buttons, links.
  const focusable = main.querySelectorAll(
    'a[href]:not([disabled]), button:not([disabled]), input:not([disabled]), textarea:not([disabled]), select:not([disabled])'
  );
  if (focusable.length) {
    // Prefer the first interactive element in the header/aside.
    const headerFocusable = main.querySelector(
      'header a[href], header button, aside a[href], aside button'
    );
    if (headerFocusable) {
      await new Promise(r => setTimeout(r, 12)); // let style settle
      headerFocusable.focus();
      return;
    }
    focusable[0].focus();
  }
}

/**
 * Records the element that currently has focus before a page change.
 * Called from the body onmousedown / onfocus so that focus-restoration
 * works across soft navigations. */
function rememberFocus(el) { shared.lastFocused = el; }

// ---------------------------------------------------------------------------
// Visible page slug from URL or localStorage (sync helper)
// ---------------------------------------------------------------------------
function getActivePageFromURL() {
  const qs = new URLSearchParams(window.location.search);
  return qs.get("page") || null;
}

function getActivePageFromStorage() {
  return localStorage.getItem("actionlog-active-page") || null;
}

// Export so other scripts can reference it.
window.loadPage = loadPage;
window.getActivePageFromURL = getActivePageFromURL;
window.rememberFocus = rememberFocus;

// ---------------------------------------------------------------------------
// Entry: adopt the server-rendered page (do NOT soft-navigate on full load)
// ---------------------------------------------------------------------------
/**
 * Derive the page slug from a pathname such as "/tracker".
 * Unknown/empty paths fall back to "dashboard".
 */
function slugFromPath(path) {
  const clean = String(path || "/").replace(/^\/+|\/+$/g, "");
  const allowed = ["dashboard", "tracker", "analytics", "reports", "habits", "settings"];
  return allowed.includes(clean) ? clean : "dashboard";
}

/** Find the sidebar link for a slug (Dashboard lives at "/", not "/dashboard"). */
function navLinkFor(slug) {
  const want = slug === "dashboard" ? "/" : "/" + slug;
  return Array.from(document.querySelectorAll(".nav-link")).find(
    (a) => a.getAttribute("href") === want
  ) || null;
}

/** Highlight the active sidebar link and slide the indicator to it. */
function syncNav(slug) {
  const active = navLinkFor(slug);
  document.querySelectorAll(".nav-link").forEach((a) => {
    a.classList.toggle("active", a === active);
  });
  const indicator = document.getElementById("navIndicator");
  if (!indicator || !active) return;
  indicator.style.height = `${active.offsetHeight}px`;
  indicator.style.transform = `translateY(${active.offsetTop}px)`;
  indicator.classList.add("on");
}

document.addEventListener("DOMContentLoaded", () => {
  // The server already rendered the correct page for this URL. Adopt it
  // as-is. The old behaviour called loadPage() here, which faded the
  // just-painted content out, fetched a stub /api/page payload that no
  // __*Init function consumed, then faded it back in. That hidden window
  // flashed on every navigation and — because it mutated DOM/styles while
  // Chromium's cross-document view transition was in flight — aborted the
  // transition with "Transition was aborted because of invalid state."
  const bodyMain = document.body.dataset.main;
  const rendered = bodyMain || slugFromPath(window.location.pathname);

  shared.state.slug = rendered;
  syncNav(rendered);

  // Layout can shift once webfonts settle, so re-snap the indicator.
  window.addEventListener("load", () => syncNav(shared.state.slug));

  // A ?page=X deep link is the only case that needs a real soft navigation.
  const qsSlug = getActivePageFromURL();
  if (qsSlug && qsSlug !== rendered) {
    loadPage(qsSlug).catch(() => {});
  }
});

// ---------------------------------------------------------------------------
// Sidebar (mobile) + theme wiring
// ---------------------------------------------------------------------------
document.addEventListener("DOMContentLoaded", () => {
  initTheme();
  applyChartDefaults();

  const toggle = document.getElementById("themeToggle");
  if (toggle) {
    toggle.addEventListener("click", () => {
      const current = document.documentElement.getAttribute("data-theme");
      applyTheme(current === "dark" ? "light" : "dark");
    });
  }

  const sidebar = document.getElementById("sidebar");
  const backdrop = document.getElementById("sidebarBackdrop");
  const menuBtn = document.getElementById("menuBtn");
  const closeSidebar = () => {
    sidebar && sidebar.classList.remove("open");
    backdrop && backdrop.classList.remove("open");
  };
  if (menuBtn) {
    menuBtn.addEventListener("click", () => {
      sidebar && sidebar.classList.toggle("open");
      backdrop && backdrop.classList.toggle("open");
    });
  }
  if (backdrop) backdrop.addEventListener("click", closeSidebar);
  if (sidebar) {
    sidebar.querySelectorAll("a").forEach((a) =>
      a.addEventListener("click", closeSidebar)
    );
  }
});

// Re-render active chart colors when the theme changes.
window.__onThemeChange = () => {
  applyChartDefaults();
  if (window.__rerenderCharts) window.__rerenderCharts();
};

// ---------------------------------------------------------------------------
// CSS helper: seed the enter animation on first paint (.content, not .main)
// ---------------------------------------------------------------------------
document.addEventListener("DOMContentLoaded", () => {
  const content = document.querySelector(".content");
  if (!content) return;
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  content.classList.add("page-enter");
  setTimeout(() => content.classList.remove("page-enter"), 900);
});

// ---------------------------------------------------------------------------
// Command palette (Ctrl/⌘ + K, or "/" ) — a lightweight SPA navigation aid
// ---------------------------------------------------------------------------
document.addEventListener("keydown", (e) => {
  if (e.key === "KeyK" || e.key === "Slash") {
    e.preventDefault();
    const backdrop = document.getElementById("paletteBackdrop");
    if (!backdrop) {
      const paletteBackdrop = document.createElement("div");
      paletteBackdrop.id = "paletteBackdrop";
      paletteBackdrop.className = "palette-backdrop";
      paletteBackdrop.setAttribute("hidden", "");
      const palette = document.createElement("div");
      palette.className = "palette";
      palette.innerHTML = `
        <div class="palette-input-row">
          <svg class="palette-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
            <circle cx="11" cy="11" r="7"/>
            <path d="M21 21l-4.3-4.3"/>
          </svg>
          <input id="paletteInput" type="text" autocomplete="off" spellcheck="false"
                placeholder="Jump to a page or run an action…"
                aria-label="Command palette search">
          <kbd>Esc</kbd>
        </div>
        <ul class="palette-list" id="paletteList" role="listbox"></ul>
        <div class="palette-empty" id="paletteEmpty" hidden>No matches.</div>
        <div class="palette-foot">
          <span><kbd>↑</kbd><kbd>↓</kbd> navigate</span>
          <span><kbd>↵</kbd> open</span>
          <span><kbd>g</kbd> then <kbd>d</kbd>/<kbd>t</kbd>/<kbd>a</kbd>… quick pages</span>
          <span><kbd>Esc</kbd> close</span>
        </div>
      `;
      paletteBackdrop.appendChild(palette);
      document.body.appendChild(paletteBackdrop);
      paletteBackdrop.hidden = false;
      const input = document.getElementById("paletteInput");
      const list = document.getElementById("paletteList");
      const empty = document.getElementById("paletteEmpty");
      const pages = ["dashboard", "tracker", "analytics", "reports", "habits", "settings"];
      pages.forEach(p => {
        const li = document.createElement("li");
        li.className = "palette-list-item";
        li.innerHTML = `<span class="pal-hint">${p.charAt(0).toUpperCase() + p.slice(1)}</span>`;
        li.addEventListener("click", () => {
          loadPage(p);
          paletteBackdrop.hidden = true;
        });
        list.appendChild(li);
      });
      empty.hidden = !!list.children.length;
    }
    const input = document.getElementById("paletteInput");
    input.focus();
    input.value = "";
    input.select();
  }
});