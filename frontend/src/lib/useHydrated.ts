"use client";

import { useSyncExternalStore } from "react";

// ---------------------------------------------------------------------------
// "Has the first client render finished?" — `false` during SSR *and* during
// the hydration pass, `true` immediately after.
//
// Why pages need this: the server HTML is rendered against an empty query
// cache (it shows spinners / empty copy). If some component that hydrates
// earlier has already started the same query — the sidebar badge starts
// `/api/notifications` while the layout hydrates — the page segment can
// hydrate *after* the data lands, so its first client render differs from
// the markup it is replacing. React then discards the server HTML and
// rebuilds the tree, which logs a hydration error and flashes the page.
//
// Gating query-driven UI on this flag keeps the first client render byte-
// identical to the server's, and lets the real data through one render later.
// ---------------------------------------------------------------------------

function subscribe() {
  return () => {};
}

export function useHydrated(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => true,
    () => false,
  );
}
