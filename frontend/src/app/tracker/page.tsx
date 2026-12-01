"use client";

import { useState } from "react";
import {
  Card,
  EmptyState,
  ErrorBox,
  PageHeader,
  Spinner,
  StatusChip,
  fmtDate,
} from "@/components/ui";
import { useToast } from "@/components/Toast";
import { errorMessage } from "@/lib/api";
import { useHabits, useSaveRecord, useTracker } from "@/lib/queries";
import { shiftDate, useToday } from "@/lib/useToday";
import type { HabitRecord, RecordStatus, TrackerItem } from "@/lib/types";

const STATUS_ORDER: RecordStatus[] = ["completed", "not_completed", "skipped"];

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
  const [value, setValue] = useState(
    record?.value !== null && record?.value !== undefined ? String(record.value) : "",
  );

  const status: RecordStatus | null = record?.status ?? null;

  const isTimed = habit.tracking_type === "duration";
  const isCounted =
    habit.tracking_type === "count" || habit.tracking_type === "quantity";
  const needsValue = (isTimed || isCounted) && status === "completed";

  const setStatus = async (next: RecordStatus) => {
    await onSave({
      habit_id: habit.id,
      date,
      status: next,
      value: next === "completed" && value !== "" ? Number(value) : null,
      notes: notes,
    });
  };

  const saveValue = async () => {
    if (!status) return;
    await onSave({
      habit_id: habit.id,
      date,
      status,
      value: value === "" ? null : Number(value),
      notes,
    });
  };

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
        </div>

        {/* Status buttons */}
        <div className="flex flex-wrap items-center gap-1.5">
          {STATUS_ORDER.map((s) => {
            const active = status === s;
            const style =
              s === "completed"
                ? { bg: "var(--success-soft)", fg: "var(--success)", bd: "var(--success)" }
                : s === "not_completed"
                  ? { bg: "var(--danger-soft)", fg: "var(--danger)", bd: "var(--danger)" }
                  : { bg: "var(--warning-soft)", fg: "var(--warning)", bd: "var(--warning)" };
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
                {s === "completed" ? "✓ Done" : s === "not_completed" ? "✕ Missed" : "↷ Skip"}
              </button>
            );
          })}
        </div>
      </div>

      {/* Value + notes row */}
      {(needsValue || (isTimed && status) || (isCounted && status) || record?.notes) && (
        <div className="mt-3 flex flex-wrap items-end gap-2">
          {(isTimed || isCounted) && (
            <div className="w-36">
              <label className="label" htmlFor={`v-${habit.id}`}>
                {isTimed ? "Minutes" : habit.target_unit || "Amount"}
              </label>
              <input
                id={`v-${habit.id}`}
                type="number"
                min="0"
                step="any"
                className="input"
                value={value}
                placeholder={habit.target_value ? `target ${habit.target_value}` : "0"}
                onChange={(e) => setValue(e.target.value)}
                onBlur={() => void saveValue()}
                onKeyDown={(e) => {
                  if (e.key === "Enter") void saveValue();
                }}
                disabled={saving || !status}
              />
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
                : h.status === "not_completed"
                  ? "var(--danger)"
                  : h.status === "skipped"
                    ? "var(--warning)"
                    : "var(--surface-3)";
            const char =
              h.status === "completed" ? "✓" : h.status === "not_completed" ? "✕" : h.status === "skipped" ? "↷" : "·";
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
  const scheduledCount = data.habits.filter((h) => h.scheduled).length;
  const doneCount = data.habits.filter((h) => h.record?.status === "completed").length;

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
            <input
              type="date"
              className="input w-40 !py-1.5 text-center"
              value={date}
              max={today}
              onChange={(e) => e.target.value && setPicked(e.target.value)}
              aria-label="Select date"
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
              <button className="btn btn-ghost btn-sm" onClick={() => setPicked(today)}>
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
              Click <b>✓ Done</b> to record completion — values save automatically when
              you leave the field. Skipped days never count against you; missing days are
              reported as <i>not recorded</i>, never as failures.
            </span>
          </div>
        </Card>
      )}
    </div>
  );
}
