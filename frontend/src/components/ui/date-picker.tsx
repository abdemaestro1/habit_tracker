"use client";

// ---------------------------------------------------------------------------
// DatePicker — a trigger + calendar popover in the shadcn shape.
//
//  * The popover is portalled to <body> and positioned with fixed
//    coordinates, so it is never clipped by a scrollable modal or the
//    sticky page chrome (a common failure of `absolute` popovers).
//  * The value is always a plain `YYYY-MM-DD` string ("" = empty), which is
//    exactly what every ActionLog API field expects — no timezone drift,
//    because dates are converted with local time parts, never toISOString().
//  * The trigger is `type="button"` so it never submits the form it sits in.
// ---------------------------------------------------------------------------

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import type { Matcher } from "react-day-picker";
import { Calendar } from "./calendar";
import { cn } from "@/lib/utils";

const POPOVER_WIDTH = 300;
const POPOVER_HEIGHT = 336;
const GAP = 6;
const EDGE = 8;

function pad(n: number): string {
  return String(n).padStart(2, "0");
}

/** Local-time ISO date (never UTC — that is what shifts days by one). */
function toIso(d: Date): string {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

function parseIso(iso: string): Date | undefined {
  if (!iso) return undefined;
  const d = new Date(`${iso}T00:00:00`);
  return Number.isNaN(d.getTime()) ? undefined : d;
}

function formatDate(iso: string): string {
  const d = parseIso(iso);
  if (!d) return iso;
  return d.toLocaleDateString(undefined, {
    weekday: "short",
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

export interface DatePickerProps {
  /** `YYYY-MM-DD`, or "" when nothing is picked. */
  value: string;
  onChange: (iso: string) => void;
  id?: string;
  /** Accessible name for the trigger button. */
  label?: string;
  placeholder?: string;
  min?: string;
  max?: string;
  disabled?: boolean;
  /** Show a "clear" affordance once a date is set. */
  clearable?: boolean;
  className?: string;
}

export function DatePicker({
  value,
  onChange,
  id,
  label,
  placeholder = "Pick a date",
  min,
  max,
  disabled,
  clearable,
  className,
}: DatePickerProps) {
  const [open, setOpen] = useState(false);
  const [pos, setPos] = useState({ top: 0, left: 0 });
  const triggerRef = useRef<HTMLButtonElement>(null);
  const popRef = useRef<HTMLDivElement>(null);

  // Keep the popover glued to its trigger while the page moves.
  const place = () => {
    const el = triggerRef.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    const left = Math.max(
      EDGE,
      Math.min(r.left, window.innerWidth - POPOVER_WIDTH - EDGE),
    );
    const spaceBelow = window.innerHeight - r.bottom;
    const top =
      spaceBelow >= POPOVER_HEIGHT + GAP
        ? r.bottom + GAP
        : Math.max(EDGE, r.top - POPOVER_HEIGHT - GAP);
    setPos({ top, left });
  };

  const openPicker = () => {
    if (disabled) return;
    place();
    setOpen(true);
  };

  useEffect(() => {
    if (!open) return;
    const onDocDown = (e: MouseEvent) => {
      const t = e.target as Node;
      if (popRef.current?.contains(t) || triggerRef.current?.contains(t)) return;
      setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    const onMove = () => place();
    document.addEventListener("mousedown", onDocDown);
    document.addEventListener("keydown", onKey);
    window.addEventListener("resize", onMove);
    window.addEventListener("scroll", onMove, true);
    return () => {
      document.removeEventListener("mousedown", onDocDown);
      document.removeEventListener("keydown", onKey);
      window.removeEventListener("resize", onMove);
      window.removeEventListener("scroll", onMove, true);
    };
  }, [open]);

  const disabledDays: Matcher[] = [];
  if (min) disabledDays.push({ before: parseIso(min) as Date });
  if (max) disabledDays.push({ after: parseIso(max) as Date });

  return (
    <div className="relative">
      <button
        ref={triggerRef}
        id={id}
        type="button"
        disabled={disabled}
        onClick={() => (open ? setOpen(false) : openPicker())}
        aria-label={label}
        aria-haspopup="dialog"
        aria-expanded={open}
        className={cn(
          "input flex items-center justify-between gap-2 text-left",
          open && "border-[var(--brand)]",
          className,
        )}
      >
        <span className="truncate" style={{ color: value ? undefined : "var(--faint)" }}>
          {value ? formatDate(value) : placeholder}
        </span>
        <svg
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
          strokeLinejoin="round"
          className="size-4 shrink-0"
          style={{ color: "var(--faint)" }}
          aria-hidden
        >
          <path d="M8 2v4M16 2v4M3 10h18M5 4h14a2 2 0 012 2v14a2 2 0 01-2 2H5a2 2 0 01-2-2V6a2 2 0 012-2z" />
        </svg>
      </button>

      {open &&
        createPortal(
          <div
            ref={popRef}
            role="dialog"
            aria-label={label ?? "Choose a date"}
            style={{
              position: "fixed",
              top: pos.top,
              left: pos.left,
              width: POPOVER_WIDTH,
              // Portalled to <body>, so it inherits nothing from the page —
              // without an explicit surface it renders fully transparent and
              // the calendar floats on top of the content behind it.
              background: "var(--surface)",
              borderColor: "var(--line)",
              color: "var(--foreground)",
            }}
            className="z-[120] rounded-xl border p-2 shadow-lg"
            // Handled by the document listener below (it checks containment),
            // this only keeps the native click from reaching the page behind.
            onMouseDown={(e) => e.stopPropagation()}
          >
            <Calendar
              mode="single"
              selected={parseIso(value)}
              defaultMonth={parseIso(value)}
              onSelect={(day) => {
                if (day) onChange(toIso(day));
                setOpen(false);
              }}
              disabled={disabledDays.length ? disabledDays : undefined}
              autoFocus
            />
            {clearable && value && (
              <div className="mt-1 flex justify-end border-t pt-1.5" style={{ borderColor: "var(--line)" }}>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  onClick={() => {
                    onChange("");
                    setOpen(false);
                  }}
                >
                  Clear date
                </button>
              </div>
            )}
          </div>,
          document.body,
        )}
    </div>
  );
}
