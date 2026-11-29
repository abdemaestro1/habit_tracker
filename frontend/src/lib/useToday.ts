"use client";

import { useSyncExternalStore } from "react";

// ---------------------------------------------------------------------------
// "Today" as YYYY-MM-DD, without calling `new Date()` during render.
//
// Reading the clock during render makes a page unstable for Next.js static
// prerendering (the value would be frozen at build time and differ between
// server and client). `useSyncExternalStore` gives us a server snapshot of
// `null` and a real value only once the client has mounted — no effect, no
// cascading render, and lint-clean.
// ---------------------------------------------------------------------------

let cachedToday: string | null = null;

function readToday(): string {
  if (cachedToday === null) {
    const now = new Date();
    const pad = (n: number) => String(n).padStart(2, "0");
    cachedToday = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
  }
  return cachedToday;
}

/** Never changes within a page load — the date only matters per visit. */
function subscribe() {
  return () => {};
}

export function useToday(): string | null {
  return useSyncExternalStore(subscribe, readToday, () => null);
}

/** Shift a YYYY-MM-DD string by a number of days (local time, DST-safe). */
export function shiftDate(iso: string, days: number): string {
  const [y, m, d] = iso.split("-").map(Number);
  const dt = new Date(y, m - 1, d);
  dt.setDate(dt.getDate() + days);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${dt.getFullYear()}-${pad(dt.getMonth() + 1)}-${pad(dt.getDate())}`;
}
