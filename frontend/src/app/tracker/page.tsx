"use client";

import { useEffect, useRef, useState } from "react";
import {
  Card,
  EmptyState,
  ErrorBox,
  PageHeader,
  Spinner,
  StatusChip,
  fmtDate,
} from "@/components/ui";
import { DatePicker } from "@/components/ui/date-picker";
import Confetti from "@/components/Confetti";
import { useToast } from "@/components/Toast";
import { errorMessage } from "@/lib/api";
import { useHabits, useSaveRecord, useTracker } from "@/lib/queries";
import { shiftDate, useToday } from "@/lib/useToday";
import type { HabitRecord, RecordStatus, TrackerItem } from "@/lib/types";

// Done / Half / Missed / Skip — "Half" is hidden for partitioned habits,
// whose status is derived from which parts were ticked instead.
const STATUS_ORDER: RecordStatus[] = ["completed", "half_done", "not_completed", "skipped"];

const STATUS_BUTTON: Record<RecordStatus, { label: string; bg: string; fg: string; bd: string }> = {
  completed: { label: "✓ Done", bg: "var(--success-soft)", fg: "var(--success)", bd: "var(--success)" },
  half_done: { label: "◐ Half", bg: "var(--info-soft)", fg: "var(--info)", bd: "var(--info)" },
  not_completed: { label: "✕ Missed", bg: "var(--danger-soft)", fg: "var(--danger)", bd: "var(--danger)" },
  skipped: { label: "↷ Skip", bg: "var(--warning-soft)", fg: "var(--warning)", bd: "var(--warning)" },
};

// ---------------------------------------------------------------------------
// Amount helpers
// ---------------------------------------------------------------------------

/** The stored amount as editable text — "" when nothing was recorded. */
function recordAmount(record: HabitRecord | null | undefined): string {
  return record?.value !== null && record?.value !== undefined ? String(record.value) : "";
}

/** Empty or junk input means "no amount"; anything else is what was typed. */
function parseAmount(raw: string): number | null {
  const trimmed = raw.trim();
  if (trimmed === "") return null;
  const amount = Number(trimmed);
  return Number.isFinite(amount) ? amount : null;
}

/**
 * The record an amount implies for a habit with a target: reaching (or
 * beating) the target is Done, anything below it is Half, zero is Missed.
 */
function deriveRecord(
  amount: number,
  target: number,
): { status: RecordStatus; value: number | null } {
  if (amount <= 0) return { status: "not_completed", value: null };
  if (amount >= target) return { status: "completed", value: amount };
  return { status: "half_done", value: amount };
}

// ---------------------------------------------------------------------------
// Date navigation helpers
// ---------------------------------------------------------------------------
function relativeLabel(iso: string, today: string): string | null {
  if (iso === today) return "Today";
  if (iso === shiftDate(today, -1)) return "Yesterday";
  if (iso === shiftDate(today, 1)) return "Tomorrow";
  return null;
}

// ---------------------------------------------------------------------------
// One habit row in the tracker
// ---------------------------------------------------------------------------
function TrackerRow({
  item,
  date,
  statuses,
  onSave,
  saving,
}: {
  item: TrackerItem;
  date: string;
  statuses: Record<RecordStatus, string>;
  onSave: (payload: Partial<HabitRecord>) => Promise<void>;
  saving: boolean;
}) {
  const { habit, record, scheduled, history } = item;
  const [notesOpen, setNotesOpen] = useState(false);
  const [notes, setNotes] = useState(record?.notes ?? "");
  const amountRef = useRef<HTMLInputElement>(null);
  const [value, setValue] = useState(recordAmount(record));

  const status: RecordStatus | null = record?.status ?? null;

  const isBoolean = habit.tracking_type === "boolean";
  const isTimed = habit.tracking_type === "duration";

  // Partitioned habits derive their status from the parts ticked today.
  const parts = habit.parts ?? [];
  const isPartitioned = parts.length > 0;
  const doneParts = record?.parts_done ?? [];

  const target = habit.target_value ?? 0;
  // Count / duration / quantity habits with a target are recorded
  // *dynamically*: the amount typed decides the status — reaching the target
  // saves as Done, anything below it as Half.
  const isDynamic = !isBoolean && !isPartitioned && target > 0;

  // The amount box is always present for a dynamic habit (it *is* the
  // record), and appears for "half done" on any other habit. Partitions
  // already answer "how much" part by part.
  const showAmount = !isPartitioned && (isDynamic || status === "half_done");

  // What the amount currently in the box would be saved as.
  const typed = parseAmount(value);
  const planned = typed !== null && isDynamic ? deriveRecord(typed, target) : null;

  // The amount as stored on the server — the box mirrors it.
  const storedAmount = recordAmount(record);

  // Saves for one row run strictly in order: the amount box blurs — and
  // saves — the instant a status button is clicked, and those two writes
  // must never land out of order.
  const savesRef = useRef<Promise<void>>(Promise.resolve());
  const enqueueSave = (fn: () => Promise<void>) => {
    const run = savesRef.current.then(fn, fn);
    savesRef.current = run.then(
      () => undefined,
      () => undefined,
    );
    return run;
  };

  // A save started by a status button changes what the box should show
  // (Done stores the target, Missed / Skip clear it) — but the box is never
  // rewritten while the user is typing in it.
  useEffect(() => {
    const el = amountRef.current;
    if (el && document.activeElement === el) return;
    setValue(storedAmount);
  }, [storedAmount]);

  // Clicking ◐ Half asks "how much?" — put the caret in the box for the
  // answer. A record that is already half done when the page loads is left
  // alone.
  const wantsAmountRef = useRef(false);
  useEffect(() => {
    if (!wantsAmountRef.current || status !== "half_done" || !showAmount) return;
    wantsAmountRef.current = false;
    amountRef.current?.focus();
  }, [status, showAmount]);

  const setStatus = async (next: RecordStatus) => {
    // "Half" asks how much. A full-target value left over from "Done" is
    // cleared — it is not a partial amount — while a real partial (typed
    // just now, or already recorded) stays in the box.
    const keepForHalf =
      typed !== null && (status === "half_done" || (isDynamic && typed < target));
    if (next === "half_done") {
      if (!keepForHalf) setValue("");
      // Put the caret in the box for the answer: right away when it is
      // already on screen, otherwise as soon as it mounts (boolean habits,
      // whose box only exists once the row is half done).
      if (amountRef.current) amountRef.current.focus();
      else wantsAmountRef.current = true;
    }

    // Amount stored with the status. "Half" keeps the partial amount; "Done"
    // keeps an amount that reaches the target (overachievement) and sends
    // nothing otherwise, so the backend stores the full target.
    let amount: number | null = null;
    if (next === "half_done") amount = keepForHalf ? typed : null;
    else if (next === "completed" && isDynamic && typed !== null && typed >= target) {
      amount = typed;
    }

    const payload: Partial<HabitRecord> = {
      habit_id: habit.id,
      date,
      status: next,
      notes,
      value: amount,
    };
    if (isPartitioned) {
      // Keep the part chips in step with the button the user pressed.
      payload.parts_done = next === "completed" ? parts : [];
    }
    await enqueueSave(() => onSave(payload));
  };

  const saveValue = async () => {
    // Clicking a status button blurs the box first: only write when
    // something actually changed.
    if (value === storedAmount && notes === (record?.notes ?? "")) return;

    let next = status;
    let amount: number | null = null;
    if (planned) {
      // Dynamic habit: the amount typed *is* the record.
      next = planned.status;
      amount = planned.value;
    } else if (status === "half_done" && !isPartitioned) {
      // Boolean habit: "half done" stores the percentage typed.
      amount = typed;
    }

    if (!next) return; // nothing recorded yet and nothing typed
    const finalStatus: RecordStatus = next;

    await enqueueSave(() =>
      onSave({
        habit_id: habit.id,
        date,
        status: finalStatus,
        value: amount,
        parts_done: isPartitioned ? doneParts : undefined,
        notes,
      }),
    );
  };

  const togglePart = async (name: string) => {
    const next = doneParts.includes(name)
      ? doneParts.filter((p) => p !== name)
      : [...doneParts, name];
    // Derive the status from the parts: all → done, some → half, none → missed.
    const derived: RecordStatus =
      next.length === 0
        ? "not_completed"
        : next.length === parts.length
          ? "completed"
          : "half_done";
    await enqueueSave(() =>
      onSave({
        habit_id: habit.id,
        date,
        status: derived,
        parts_done: next,
        value: null,
        notes,
      }),
    );
  };

  const amountLabel = isBoolean ? "How much?" : isTimed ? "Minutes" : habit.target_unit || "Amount";
  const amountHint = isBoolean
    ? "percent done"
    : habit.target_value
      ? `of ${habit.target_value}`
      : "";

  return (
    <div
      className="rounded-xl border p-3 sm:p-4"
      style={{
        borderColor: scheduled ? "var(--line-strong)" : "var(--line)",
        background: "var(--surface)",
        opacity: scheduled ? 1 : 0.72,
      }}
    >
      <div className="flex flex-wrap items-start gap-3">
        {/* Identity */}
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="truncate text-sm font-semibold">{habit.name}</span>
            {!scheduled && (
              <span className="chip" style={{ background: "var(--surface-3)", color: "var(--faint)" }}>
                not scheduled
              </span>
            )}
            {habit.category && (
              <span className="chip" style={{ background: "var(--brand-soft)", color: "var(--brand)" }}>
                {habit.category}
              </span>
            )}
          </div>
          <div className="mt-0.5 text-[0.72rem]" style={{ color: "var(--muted)" }}>
            {habit.target_label || habit.schedule_label}
          </div>
          {habit.description && (
            <p
              className="mt-0.5 line-clamp-2 max-w-prose text-[0.72rem] leading-snug"
              style={{ color: "var(--faint)" }}
              title={habit.description}
            >
              {habit.description}
            </p>
          )}
        </div>

        {/* Status buttons */}
        <div className="flex flex-wrap items-center gap-1.5">
          {STATUS_ORDER.map((s) => {
            if (s === "half_done" && isPartitioned) return null; // parts derive it
            const active = status === s;
            const style = STATUS_BUTTON[s];
            return (
              <button
                key={s}
                disabled={saving || !scheduled}
                onClick={() => void setStatus(s)}
                className="btn btn-sm"
                style={{
                  background: active ? style.bg : "transparent",
                  color: active ? style.fg : "var(--muted)",
                  borderColor: active ? style.bd : "var(--line-strong)",
                  borderWidth: 1,
                  fontWeight: active ? 700 : 500,
                }}
                title={statuses[s]}
              >
                {style.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Partition chips: tick the parts done today */}
      {isPartitioned && (
        <div className="mt-3">
          <div className="mb-1.5 flex items-center gap-2">
            <span className="text-[0.65rem] font-bold uppercase" style={{ color: "var(--faint)" }}>
              parts
            </span>
            <span className="text-[0.68rem]" style={{ color: "var(--muted)" }}>
              {doneParts.length} of {parts.length} done
            </span>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {parts.map((p) => {
              const done = doneParts.includes(p);
              return (
                <button
                  key={p}
                  type="button"
                  disabled={saving || !scheduled}
                  onClick={() => void togglePart(p)}
                  className="btn btn-sm"
                  style={{
                    background: done ? "var(--success-soft)" : "transparent",
                    color: done ? "var(--success)" : "var(--muted)",
                    borderColor: done ? "var(--success)" : "var(--line-strong)",
                    borderWidth: 1,
                    fontWeight: done ? 700 : 500,
                  }}
                  title={done ? `Done: ${p}` : `Not done: ${p}`}
                >
                  {done ? "✓ " : ""}
                  {p}
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Amount + notes row */}
      {(showAmount || status || record?.notes) && (
        <div className="mt-3 flex flex-wrap items-end gap-2">
          {showAmount && (
            <div className="w-40">
              <label className="label" htmlFor={`v-${habit.id}`}>
                {amountLabel}
              </label>
              <div className="flex items-center gap-1.5">
                <input
                  ref={amountRef}
                  id={`v-${habit.id}`}
                  type="number"
                  min="0"
                  max={isBoolean ? 100 : undefined}
                  step="any"
                  className="input"
                  value={value}
                  placeholder={isBoolean ? "e.g. 60" : habit.target_value ? `of ${habit.target_value}` : "0"}
                  onChange={(e) => setValue(e.target.value)}
                  onBlur={() => void saveValue()}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") void saveValue();
                  }}
                  disabled={!scheduled || (!status && !isDynamic)}
                />
                {amountHint && (
                  <span className="shrink-0 text-[0.68rem]" style={{ color: "var(--faint)" }}>
                    {amountHint}
                  </span>
                )}
              </div>
              {planned && (
                <div
                  className="mt-0.5 text-[0.68rem] font-semibold"
                  style={{ color: STATUS_BUTTON[planned.status].fg }}
                  title="This amount saves as…"
                >
                  saves as{" "}
                  {planned.status === "completed"
                    ? "Done"
                    : planned.status === "half_done"
                      ? "Half"
                      : "Missed"}
                </div>
              )}
            </div>
          )}
          <button
            className="btn btn-ghost btn-sm"
            onClick={() => setNotesOpen((v) => !v)}
            disabled={!status}
          >
            {notesOpen ? "Hide notes" : record?.notes ? "Edit notes" : "Add notes"}
          </button>
          {status && <StatusChip status={status} label={statuses[status] ?? status} />}
        </div>
      )}

      {notesOpen && (
        <div className="mt-2">
          <textarea
            className="input min-h-16 resize-y"
            placeholder="Notes (optional)"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            onBlur={() => void saveValue()}
            disabled={saving}
          />
        </div>
      )}

      {/* Last-10 history strip */}
      {history.length > 0 && (
        <div className="mt-3 flex items-center gap-1 overflow-x-auto pb-1">
          <span className="mr-1 shrink-0 text-[0.65rem] font-semibold uppercase" style={{ color: "var(--faint)" }}>
            last {history.length}
          </span>
          {history.map((h) => {
            const color =
              h.status === "completed"
                ? "var(--success)"
                : h.status === "half_done"
                  ? "var(--info)"
                  : h.status === "not_completed"
                    ? "var(--danger)"
                    : h.status === "skipped"
                      ? "var(--warning)"
                      : "var(--surface-3)";
            const char =
              h.status === "completed"
                ? "✓"
                : h.status === "half_done"
                  ? "◐"
                  : h.status === "not_completed"
                    ? "✕"
                    : h.status === "skipped"
                      ? "↷"
                      : "·";
            return (
              <span
                key={h.date}
                title={`${fmtDate(h.date)} — ${h.status.replace("_", " ")}`}
                className="flex size-5 shrink-0 items-center justify-center rounded text-[0.62rem] font-bold"
                style={{
                  background: color,
                  color: h.status === "not_recorded" ? "var(--muted)" : "var(--on-accent)",
                }}
              >
                {char}
              </span>
            );
          })}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Tracker page
// ---------------------------------------------------------------------------
export default function TrackerPage() {
  const today = useToday();
  // null means "follow today" — derived, so no effect is needed.
  const [picked, setPicked] = useState<string | null>(null);
  const toast = useToast();

  const date = picked ?? today;
  const { data, isLoading, error, refetch } = useTracker(date ?? "");
  const { data: habitsData } = useHabits();
  const saveRecord = useSaveRecord();
  const [savingId, setSavingId] = useState<number | null>(null);

  const activeCount = habitsData?.habits.filter((h) => !h.is_archived).length ?? 0;

  // Derived day stats — computed before the early returns so the hooks below
  // run on every render (React needs a stable hook order).
  const scheduledCount = data?.habits.filter((h) => h.scheduled).length ?? 0;
  const doneCount = data?.habits.filter((h) => h.record?.status === "completed").length ?? 0;
  const halfCount = data?.habits.filter((h) => h.record?.status === "half_done").length ?? 0;
  const perfectDay =
    Boolean(data?.is_today) && scheduledCount > 0 && doneCount === scheduledCount;

  // Keyboard navigation: ← / → step a day, T jumps back to today.
  useEffect(() => {
    if (!today) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const el = e.target as HTMLElement | null;
      if (
        el &&
        (el.tagName === "INPUT" ||
          el.tagName === "TEXTAREA" ||
          el.tagName === "SELECT" ||
          el.isContentEditable)
      ) {
        return;
      }
      if (e.key === "ArrowLeft") {
        e.preventDefault();
        setPicked((d) => shiftDate(d ?? today, -1));
      } else if (e.key === "ArrowRight") {
        e.preventDefault();
        setPicked((d) => {
          const next = shiftDate(d ?? today, 1);
          return next > today ? d : next;
        });
      } else if (e.key === "t" || e.key === "T") {
        setPicked(null);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [today]);

  // --- Surprise: a perfect day gets a confetti burst + a toast ----------
  const toastRef = useRef(toast);
  useEffect(() => {
    toastRef.current = toast;
  }, [toast]);

  const celebratedRef = useRef("");
  const [party, setParty] = useState(false);

  useEffect(() => {
    if (!perfectDay) {
      celebratedRef.current = "";
      return;
    }
    const key = `${date}:${doneCount}`;
    if (celebratedRef.current === key) return;
    celebratedRef.current = key;
    setParty(true);
    toastRef.current.success("Perfect day — every scheduled habit is done. 🎉");
    const timer = window.setTimeout(() => setParty(false), 2400);
    return () => window.clearTimeout(timer);
  }, [perfectDay, date, doneCount]);

  const handleSave = async (payload: Partial<HabitRecord>, habitId: number) => {
    setSavingId(habitId);
    try {
      await saveRecord.mutateAsync(payload);
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setSavingId(null);
    }
  };

  if (!today || date === null) return <Spinner label="Loading tracker…" />;
  if (isLoading) return <Spinner label="Loading tracker…" />;
  if (error) return <ErrorBox error={error} onRetry={() => void refetch()} />;
  if (!data) return null;

  const rel = relativeLabel(date, today);

  return (
    <div className="space-y-5">
      <PageHeader
        title="Daily tracker"
        subtitle={data.date_label + (rel ? ` · ${rel}` : "")}
        actions={
          <div className="flex items-center gap-1.5">
            <button
              className="btn btn-ghost btn-sm"
              onClick={() => setPicked(shiftDate(date, -1))}
              aria-label="Previous day"
            >
              ←
            </button>
            <DatePicker
              value={date}
              onChange={(iso) => iso && setPicked(iso)}
              max={today}
              label="Select date"
              className="w-44"
            />
            <button
              className="btn btn-ghost btn-sm"
              onClick={() => setPicked(shiftDate(date, 1))}
              disabled={date >= today}
              aria-label="Next day"
            >
              →
            </button>
            {date !== today && (
              <button className="btn btn-ghost btn-sm" onClick={() => setPicked(null)}>
                Today
              </button>
            )}
          </div>
        }
      />

      {/* Progress summary for the selected day */}
      <div className="flex flex-wrap items-center gap-3 rounded-xl border px-4 py-3"
        style={{ background: "var(--surface)", borderColor: "var(--line)" }}>
        <div className="text-sm">
          <span className="font-bold">{doneCount}</span>
          <span style={{ color: "var(--muted)" }}> of </span>
          <span className="font-bold">{scheduledCount}</span>
          <span style={{ color: "var(--muted)" }}> scheduled completed</span>
          {halfCount > 0 && (
            <span className="ml-2 chip" style={{ background: "var(--info-soft)", color: "var(--info)" }}>
              {halfCount} half done
            </span>
          )}
        </div>
        <div className="h-2 min-w-32 flex-1 overflow-hidden rounded-full" style={{ background: "var(--surface-3)" }}>
          <div
            className="h-full rounded-full transition-[width] duration-500"
            style={{
              width: `${scheduledCount === 0 ? 0 : (doneCount / scheduledCount) * 100}%`,
              background: "linear-gradient(90deg, var(--brand-strong), var(--brand))",
            }}
          />
        </div>
        {!data.is_today && (
          <span className="chip" style={{ background: "var(--surface-2)", color: "var(--muted)" }}>
            viewing past day
          </span>
        )}
      </div>

      {activeCount === 0 ? (
        <EmptyState
          icon="📋"
          title="No habits yet"
          hint="Create a habit first — it will show up here every scheduled day."
        />
      ) : data.habits.length === 0 ? (
        <EmptyState icon="🗓" title="Nothing scheduled" hint="No active habits to track." />
      ) : (
        <div className="space-y-3">
          {data.habits.map((item) => (
            <TrackerRow
              key={item.habit.id}
              item={item}
              date={date}
              statuses={data.statuses}
              saving={savingId === item.habit.id}
              onSave={(payload) => handleSave(payload, item.habit.id)}
            />
          ))}
        </div>
      )}

      {/* Quick bulk helpers */}
      {data.habits.some((h) => h.scheduled) && (
        <Card className="!p-3">
          <div className="flex flex-wrap items-center gap-2 text-xs" style={{ color: "var(--muted)" }}>
            <span className="font-semibold">Shortcuts:</span>
            <span>
              Click <b>✓ Done</b> for the full habit, or <b>◐ Half</b> to record partial
              progress (e.g. 60 of 100). Habits with a target (minutes, reps, km) save
              themselves from the amount box — type what you actually did and it stores{" "}
              <b>Done</b> once it reaches the target and <b>Half</b> below it. Habits with
              parts derive their status from the parts you tick. Skipped days never count
              against you; missing days are reported as <i>not recorded</i>, never as
              failures. On the keyboard,{" "}
              <b>←</b> / <b>→</b> move one day and <b>T</b> returns to today.
            </span>
          </div>
        </Card>
      )}

      {party && <Confetti />}
    </div>
  );
}
