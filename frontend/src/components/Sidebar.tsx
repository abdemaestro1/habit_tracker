"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, type ReactNode } from "react";
import { useNotifications } from "@/lib/queries";
import { useTheme } from "@/lib/theme";

interface NavItem {
  href: string;
  label: string;
  icon: ReactNode;
}

const ICON = (d: string) => (
  <svg
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.8"
    strokeLinecap="round"
    strokeLinejoin="round"
    className="size-[18px]"
    aria-hidden
  >
    <path d={d} />
  </svg>
);

const NAV: NavItem[] = [
  { href: "/", label: "Dashboard", icon: ICON("M3 12h7V3H3zM14 21h7v-9h-7zM14 8h7V3h-7zM3 21h7v-5H3z") },
  { href: "/tracker", label: "Tracker", icon: ICON("M9 11l3 3L22 4M21 12v7a2 2 0 01-2 2H5a2 2 0 01-2-2V5a2 2 0 012-2h11") },
  { href: "/calendar", label: "Calendar", icon: ICON("M8 2v4M16 2v4M3 10h18M5 4h14a2 2 0 012 2v14a2 2 0 01-2 2H5a2 2 0 01-2-2V6a2 2 0 012-2z") },
  { href: "/habits", label: "Habits", icon: ICON("M12 21a9 9 0 100-18 9 9 0 000 18zM12 7v5l3 2") },
  { href: "/goals", label: "Goals", icon: ICON("M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01z") },
  { href: "/analytics", label: "Analytics", icon: ICON("M3 3v18h18M7 15l4-5 3 3 5-7") },
  { href: "/insights", label: "Insights", icon: ICON("M9 18h6M10 22h4M12 2a7 7 0 00-4 12.7V17h8v-2.3A7 7 0 0012 2z") },
  { href: "/reports", label: "Reports", icon: ICON("M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8zM14 2v6h6M9 13h6M9 17h6") },
  { href: "/notifications", label: "Notifications", icon: ICON("M18 8a6 6 0 10-12 0c0 7-3 9-3 9h18s-3-2-3-9M13.7 21a2 2 0 01-3.4 0") },
  { href: "/settings", label: "Settings", icon: ICON("M12 15a3 3 0 100-6 3 3 0 000 6zM19.4 15a1.65 1.65 0 00.33 1.82l.06.06a2 2 0 11-2.83 2.83l-.06-.06a1.65 1.65 0 00-1.82-.33 1.65 1.65 0 00-1 1.51V21a2 2 0 11-4 0v-.09a1.65 1.65 0 00-1-1.51 1.65 1.65 0 00-1.82.33l-.06.06a2 2 0 11-2.83-2.83l.06-.06a1.65 1.65 0 00.33-1.82 1.65 1.65 0 00-1.51-1H3a2 2 0 110-4h.09a1.65 1.65 0 001.51-1 1.65 1.65 0 00-.33-1.82l-.06-.06a2 2 0 112.83-2.83l.06.06a1.65 1.65 0 001.82.33h0a1.65 1.65 0 001-1.51V3a2 2 0 114 0v.09a1.65 1.65 0 001 1.51h0a1.65 1.65 0 001.82-.33l.06-.06a2 2 0 112.83 2.83l-.06.06a1.65 1.65 0 00-.33 1.82v0a1.65 1.65 0 001.51 1H21a2 2 0 110 4h-.09a1.65 1.65 0 00-1.51 1z") },
];

function ThemeToggle() {
  const [dark, toggle] = useTheme();

  return (
    <button
      onClick={toggle}
      title={dark ? "Switch to light theme" : "Switch to dark theme"}
      aria-label="Toggle theme"
      className="btn btn-ghost btn-sm !px-2"
    >
      {dark ? "☀" : "☾"}
    </button>
  );
}

export default function Sidebar() {
  const pathname = usePathname();
  const { data } = useNotifications();
  const unread = data?.unread ?? 0;
  const [mobileOpen, setMobileOpen] = useState(false);

  // Close the drawer when the route changes. Adjusting state during render is
  // the React-recommended pattern here (avoids an effect + cascading render).
  const [prevPathname, setPrevPathname] = useState(pathname);
  if (prevPathname !== pathname) {
    setPrevPathname(pathname);
    if (mobileOpen) setMobileOpen(false);
  }

  const isActive = (href: string) =>
    href === "/" ? pathname === "/" : pathname.startsWith(href);

  const nav = (
    <nav className="flex flex-col gap-0.5 px-2.5 py-3">
      {NAV.map((item) => {
        const active = isActive(item.href);
        return (
          <Link
            key={item.href}
            href={item.href}
            className="group relative flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors"
            style={{
              background: active ? "var(--brand-soft)" : "transparent",
              color: active ? "var(--brand)" : "var(--muted)",
            }}
            onMouseEnter={(e) => {
              if (!active) e.currentTarget.style.background = "var(--surface-2)";
            }}
            onMouseLeave={(e) => {
              if (!active) e.currentTarget.style.background = "transparent";
            }}
          >
            {item.icon}
            <span>{item.label}</span>
            {item.href === "/notifications" && unread > 0 && (
              <span
                className="ml-auto inline-flex min-w-5 items-center justify-center rounded-full px-1.5 py-0.5 text-[0.68rem] font-bold text-white"
                style={{ background: "var(--danger)" }}
              >
                {unread > 99 ? "99+" : unread}
              </span>
            )}
          </Link>
        );
      })}
    </nav>
  );

  return (
    <>
      {/* Mobile top bar */}
      <header
        className="sticky top-0 z-40 flex items-center gap-3 border-b px-4 py-3 lg:hidden"
        style={{
          background: "var(--surface)",
          borderColor: "var(--line)",
        }}
      >
        <button
          onClick={() => setMobileOpen(true)}
          aria-label="Open navigation"
          className="btn btn-ghost btn-sm !px-2.5"
        >
          ☰
        </button>
        <span className="text-sm font-bold tracking-tight">ActionLog</span>
        <span className="ml-auto">
          <ThemeToggle />
        </span>
      </header>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <div
            className="absolute inset-0 bg-black/40"
            onClick={() => setMobileOpen(false)}
          />
          <div
            className="absolute inset-y-0 left-0 w-64 border-r shadow-xl"
            style={{ background: "var(--surface)", borderColor: "var(--line)" }}
          >
            <div className="flex items-center justify-between px-4 py-3.5 border-b" style={{ borderColor: "var(--line)" }}>
              <span className="text-sm font-bold">ActionLog</span>
              <button onClick={() => setMobileOpen(false)} aria-label="Close navigation" className="btn btn-ghost btn-sm !px-2.5">
                ✕
              </button>
            </div>
            {nav}
          </div>
        </div>
      )}

      {/* Desktop sidebar */}
      <aside
        className="sticky top-0 hidden h-screen w-56 shrink-0 flex-col border-r lg:flex"
        style={{ background: "var(--surface)", borderColor: "var(--line)" }}
      >
        <div className="flex items-center gap-2 px-5 py-4 border-b" style={{ borderColor: "var(--line)" }}>
          <span
            className="flex size-7 items-center justify-center rounded-lg text-xs font-black text-white"
            style={{ background: "var(--brand)" }}
          >
            A
          </span>
          <div className="leading-tight">
            <div className="text-sm font-bold tracking-tight">ActionLog</div>
            <div className="text-[0.68rem]" style={{ color: "var(--faint)" }}>
              habit tracker
            </div>
          </div>
          <span className="ml-auto">
            <ThemeToggle />
          </span>
        </div>
        <div className="flex-1 overflow-y-auto">{nav}</div>
        <div className="border-t px-4 py-3 text-[0.68rem]" style={{ borderColor: "var(--line)", color: "var(--faint)" }}>
          v2 · Next.js + FastAPI
        </div>
      </aside>
    </>
  );
}
