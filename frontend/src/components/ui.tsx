"use client";

import { type ReactNode, useEffect } from "react";
import { errorMessage } from "@/lib/api";
import { cn } from "@/lib/utils";

// ---------------------------------------------------------------------------
// Small shared UI building blocks used across pages.
// ---------------------------------------------------------------------------

export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 className="text-xl font-bold tracking-tight sm:text-2xl">{title}</h1>
        {subtitle && (
          <p className="mt-1 text-sm" style={{ color: "var(--muted)" }}>
            {subtitle}
          </p>
        )}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Card({
  children,
  className = "",
  padded = true,
}: {
  children: ReactNode;
  className?: string;
  padded?: boolean;
}) {
  return (
    <div className={`card ${padded ? "p-4 sm:p-5" : ""} ${className}`}>{children}</div>
  );
}

export function SectionTitle({ children, right }: { children: ReactNode; right?: ReactNode }) {
  return (
    <div className="mb-3 flex items-center justify-between gap-2">
      <h2 className="text-[0.72rem] font-bold uppercase tracking-[0.07em]" style={{ color: "var(--muted)" }}>
        {children}
      </h2>
      {right}
    </div>
  );
}

export function Spinner({ label }: { label?: string }) {
  return (
    <div className="flex items-center gap-2.5 py-8 text-sm" style={{ color: "var(--muted)" }}>
      <span
        className="size-4 animate-spin rounded-full border-2 border-solid"
        style={{ borderColor: "var(--line-strong)", borderTopColor: "var(--brand)" }}
        aria-hidden
      />
      {label ?? "Loading…"}
    </div>
  );
}

export function EmptyState({
  title,
  hint,
  action,
  icon,
}: {
  title: string;
  hint?: string;
  action?: ReactNode;
  icon?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-xl border border-dashed px-6 py-10 text-center"
      style={{ borderColor: "var(--line-strong)" }}>
      {icon && (
        <div className="mb-1 text-2xl" style={{ color: "var(--faint)" }} aria-hidden>
          {icon}
        </div>
      )}
      <p className="text-sm font-semibold">{title}</p>
      {hint && (
        <p className="max-w-sm text-xs leading-relaxed" style={{ color: "var(--muted)" }}>
          {hint}
        </p>
      )}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

export function ErrorBox({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  return (
    <div
      className="flex flex-wrap items-center justify-between gap-3 rounded-xl border px-4 py-3 text-sm"
      style={{
        background: "var(--danger-soft)",
        borderColor: "var(--danger)",
        color: "var(--danger)",
      }}
      role="alert"
    >
      <span className="font-medium">{errorMessage(error)}</span>
      {onRetry && (
        <button onClick={onRetry} className="btn btn-sm" style={{ background: "var(--danger)", color: "var(--on-accent)" }}>
          Retry
        </button>
      )}
    </div>
  );
}

/** Status pill colour mapping shared by tracker / calendar / analytics. */
export const STATUS_STYLE: Record<string, { bg: string; fg: string; label: string }> = {
  completed: { bg: "var(--success-soft)", fg: "var(--success)", label: "Completed" },
  half_done: { bg: "var(--info-soft)", fg: "var(--info)", label: "Half done" },
  not_completed: { bg: "var(--danger-soft)", fg: "var(--danger)", label: "Not completed" },
  skipped: { bg: "var(--warning-soft)", fg: "var(--warning)", label: "Skipped" },
  not_recorded: { bg: "var(--surface-3)", fg: "var(--muted)", label: "Not recorded" },
};

export function StatusChip({ status, label }: { status: string; label?: string }) {
  const style = STATUS_STYLE[status] ?? STATUS_STYLE.not_recorded;
  return (
    <span className="chip" style={{ background: style.bg, color: style.fg }}>
      {label ?? style.label}
    </span>
  );
}

export function ProgressBar({
  value,
  tone = "brand",
  height = 8,
}: {
  value: number;
  tone?: "brand" | "success" | "warning" | "danger";
  height?: number;
}) {
  const colors: Record<string, string> = {
    // Primary progress indicator: a subtle mint gradient.
    brand: "linear-gradient(90deg, var(--brand-strong), var(--brand))",
    success: "var(--success)",
    warning: "var(--warning)",
    danger: "var(--danger)",
  };
  const pct = Math.max(0, Math.min(100, value));
  return (
    <div
      className="w-full overflow-hidden rounded-full"
      style={{ background: "var(--surface-3)", height }}
      role="progressbar"
      aria-valuenow={Math.round(pct)}
      aria-valuemin={0}
      aria-valuemax={100}
    >
      <div
        className="h-full rounded-full transition-[width] duration-500"
        style={{ width: `${pct}%`, background: colors[tone] }}
      />
    </div>
  );
}

/**
 * Shared recharts tooltip shell — every chart in the app floats the same
 * elevated panel so tooltips feel identical across Dashboard / Analytics /
 * Reports.
 */
export const CHART_TOOLTIP = {
  background: "var(--surface)",
  border: "1px solid var(--line-strong)",
  borderRadius: 10,
  fontSize: 12,
  color: "var(--foreground)",
} as const;

/** Modal dialog — closes on Escape / backdrop click. */
export function Modal({
  open,
  onClose,
  title,
  children,
  width = "32rem",
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  children: ReactNode;
  width?: string;
}) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-[90] flex items-end justify-center p-0 sm:items-center sm:p-4">
      <div className="absolute inset-0 bg-black/50 backdrop-blur-[2px]" onClick={onClose} />
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="animate-in relative max-h-[92vh] w-full overflow-y-auto rounded-t-2xl border shadow-2xl sm:rounded-2xl"
        style={{ maxWidth: width, background: "var(--surface)", borderColor: "var(--line)" }}
      >
        <div
          className="sticky top-0 flex items-center justify-between border-b px-5 py-3.5"
          style={{ background: "var(--surface)", borderColor: "var(--line)" }}
        >
          <h2 className="text-sm font-bold">{title}</h2>
          <button onClick={onClose} aria-label="Close" className="btn btn-ghost btn-sm !px-2.5">
            ✕
          </button>
        </div>
        <div className="px-5 py-4">{children}</div>
      </div>
    </div>
  );
}

/** Confirmation dialog for destructive actions. */
export function ConfirmDialog({
  open,
  title,
  message,
  confirmLabel = "Delete",
  onConfirm,
  onCancel,
  busy,
}: {
  open: boolean;
  title: string;
  message: string;
  confirmLabel?: string;
  onConfirm: () => void;
  onCancel: () => void;
  busy?: boolean;
}) {
  return (
    <Modal open={open} onClose={onCancel} title={title} width="26rem">
      <p className="text-sm leading-relaxed" style={{ color: "var(--muted)" }}>
        {message}
      </p>
      <div className="mt-4 flex justify-end gap-2">
        <button className="btn btn-ghost" onClick={onCancel} disabled={busy}>
          Cancel
        </button>
        <button className="btn btn-danger" onClick={onConfirm} disabled={busy}>
          {busy ? "Working…" : confirmLabel}
        </button>
      </div>
    </Modal>
  );
}

/** Uniform select styling for native <select> elements.
 *  `className` / `style` are merged on top of the defaults (callers may
 *  override width, padding or colours without losing the chevron). */
export function Select({
  value,
  onChange,
  children,
  className,
  style,
  ...rest
}: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      {...rest}
      value={value}
      onChange={onChange}
      className={cn(
        "input appearance-none bg-[length:14px] bg-[right_0.6rem_center] bg-no-repeat pr-8",
        className,
      )}
      style={{
        backgroundImage:
          "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23888' stroke-width='2.5' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M6 9l6 6 6-6'/%3E%3C/svg%3E\")",
        ...style,
      }}
    >
      {children}
    </select>
  );
}

/** Format a number compactly (used in stat tiles). */
export function fmtNum(n: number | null | undefined, digits = 0): string {
  if (n === null || n === undefined || Number.isNaN(n)) return "—";
  return Number(n).toFixed(digits).replace(/\.0+$/, "");
}

export function fmtPct(n: number | null | undefined, digits = 0): string {
  if (n === null || n === undefined || Number.isNaN(n)) return "—";
  return `${Number(n).toFixed(digits)}%`;
}

/** "25 Nov 2026" from an ISO date string. */
export function fmtDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso.length <= 10 ? `${iso}T00:00:00` : iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

/** "09:30" from an ISO datetime or time string. */
export function fmtTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const t = iso.includes("T") ? iso.split("T")[1] : iso;
  return t.slice(0, 5);
}

export function daysBetween(from: string, to: string): number {
  const a = new Date(`${from}T00:00:00`).getTime();
  const b = new Date(`${to}T00:00:00`).getTime();
  return Math.round((b - a) / 86_400_000);
}
