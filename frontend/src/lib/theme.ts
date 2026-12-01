"use client";

import { useCallback, useSyncExternalStore } from "react";

// ---------------------------------------------------------------------------
// Theme store.
//
// The initial theme comes from localStorage / the OS preference, which is only
// readable on the client — so it is exposed through `useSyncExternalStore`
// (server snapshot "light", client snapshot the stored value) instead of a
// `setState` inside an effect. The pre-paint script in `layout.tsx` applies the
// class before first paint, so there is no flash.
// ---------------------------------------------------------------------------

export type Theme = "light" | "dark";

const STORAGE_KEY = "actionlog-theme";
const listeners = new Set<() => void>();

// The signature palette is "Midnight + Mint", so an unconfigured client opens
// in dark; the stored choice (or an explicit toggle) always wins.
export function getTheme(): Theme {
  try {
    const stored = window.localStorage.getItem(STORAGE_KEY);
    if (stored === "dark" || stored === "light") return stored;
  } catch {
    // Storage unavailable (private mode) — fall back to the default theme.
  }
  return "dark";
}

function subscribe(onChange: () => void): () => void {
  listeners.add(onChange);
  return () => {
    listeners.delete(onChange);
  };
}

function setTheme(theme: Theme): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, theme);
  } catch {
    // Ignore — the class toggle below still works for this session.
  }
  document.documentElement.classList.toggle("dark", theme === "dark");
  listeners.forEach((notify) => notify());
}

/** [current theme, toggle function]. SSR-safe (renders "dark"). */
export function useTheme(): [Theme, () => void] {
  const theme = useSyncExternalStore(subscribe, getTheme, () => "dark" as Theme);
  const toggle = useCallback(() => {
    setTheme(getTheme() === "dark" ? "light" : "dark");
  }, []);
  return [theme, toggle];
}
