"use client";

import { useState } from "react";
import {
  Card,
  ConfirmDialog,
  EmptyState,
  ErrorBox,
  Modal,
  PageHeader,
  Select,
  Spinner,
  fmtDate,
} from "@/components/ui";
import { useToast } from "@/components/Toast";
import { errorMessage } from "@/lib/api";
import {
  useArchiveHabit,
  useCategories,
  useCreateHabit,
  useDeleteHabit,
  useHabits,
  useUpdateHabit,
} from "@/lib/queries";
import type { Habit, HabitPriority, TrackingType } from "@/lib/types";

const TRACKING_OPTIONS: { value: TrackingType; label: string; hint: string }[] = [
  { value: "boolean", label: "Yes / No", hint: "Simply mark done or not" },
  { value: "count", label: "Count", hint: "Count occurrences (reps, glasses…)" },
  { value: "duration", label: "Duration", hint: "Minutes spent" },
  { value: "quantity", label: "Quantity", hint: "Any unit (pages, km…)" },
];

// The backend accepts only daily / weekly — "custom" was a dead option that
// always failed validation, so the schedule is now a real two-way choice.
const SCHEDULE_OPTIONS = [
  { value: "daily", label: "Every day" },
  { value: "weekly", label: "Custom weekdays" },
];

const PRIORITY_OPTIONS: { value: HabitPriority; label: string }[] = [
  { value: "low", label: "Low" },
  { value: "medium", label: "Medium" },
  { value: "high", label: "High" },
  { value: "urgent", label: "Urgent" },
];

/** Chip colours for the priority badge (mirrors the goal priority scale). */
export const PRIORITY_STYLE: Record<HabitPriority, { bg: string; fg: string }> = {
  urgent: { bg: "var(--danger-soft)", fg: "var(--danger)" },
  high: { bg: "var(--warning-soft)", fg: "var(--warning)" },
  medium: { bg: "var(--brand-soft)", fg: "var(--brand)" },
  low: { bg: "var(--surface-3)", fg: "var(--muted)" },
};

const WEEKDAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const ALL_WEEKDAYS = [0, 1, 2, 3, 4, 5, 6];

interface HabitForm {
  name: string;
  description: string;
  category_id: string;
  tracking_type: TrackingType;
  target_value: string;
  target_unit: string;
  schedule_type: string;
  weekdays: number[];
  priority: HabitPriority;
  parts: string[];
}

const EMPTY_FORM: HabitForm = {
  name: "",
  description: "",
  category_id: "",
  tracking_type: "boolean",
  target_value: "",
  target_unit: "",
  schedule_type: "daily",
  weekdays: [...ALL_WEEKDAYS],
  priority: "medium",
  parts: [],
};

function toForm(habit: Habit): HabitForm {
  return {
    name: habit.name,
    description: habit.description,
    category_id: habit.category_id ? String(habit.category_id) : "",
    tracking_type: habit.tracking_type,
    target_value: habit.target_value !== null ? String(habit.target_value) : "",
    target_unit: habit.target_unit,
    schedule_type: habit.schedule_type,
    weekdays: habit.weekdays.length > 0 ? habit.weekdays : [...ALL_WEEKDAYS],
    priority: habit.priority ?? "medium",
    parts: habit.parts ?? [],
  };
}

// ---------------------------------------------------------------------------
// Habit create/edit modal
// ---------------------------------------------------------------------------
function HabitModal({
  open,
  habit,
  onClose,
}: {
  open: boolean;
  habit: Habit | null;
  onClose: () => void;
}) {
  const [form, setForm] = useState<HabitForm>(EMPTY_FORM);
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const create = useCreateHabit();
  const update = useUpdateHabit();
  const { data: cats } = useCategories();

  // The modal component stays mounted while closed (the inner <Modal> just
  // renders null), so the form must be re-seeded on *every* open transition —
  // otherwise "new → close → new" re-shows the previously entered habit.
  // Keying off the closed state ("closed" can never be a live target) makes
  // each transition re-seed the form.
  const key = open ? `habit:${habit?.id ?? "new"}` : "closed";
  const [lastKey, setLastKey] = useState(key);
  if (key !== lastKey) {
    setLastKey(key);
    setForm(habit ? toForm(habit) : EMPTY_FORM);
    setBusy(false);
  }

  const set = <K extends keyof HabitForm>(k: K, v: HabitForm[K]) =>
    setForm((f) => ({ ...f, [k]: v }));

  const toggleWeekday = (i: number) => {
    setForm((f) => {
      const has = f.weekdays.includes(i);
      const next = has ? f.weekdays.filter((d) => d !== i) : [...f.weekdays, i].sort();
      // Never allow an empty selection (would mean "never scheduled").
      return next.length === 0 ? f : { ...f, weekdays: next };
    });
  };

  const setSchedule = (type: string) => {
    setForm((f) => {
      if (type === "daily") return { ...f, schedule_type: "daily", weekdays: [...ALL_WEEKDAYS] };
      // Switching to a custom schedule: start from today's weekday rather
      // than inheriting all seven days (which would mean "every day").
      const todayIdx = (new Date().getDay() + 6) % 7; // Mon = 0
      const weekdays =
        f.weekdays.length === 7 ? [todayIdx] : f.weekdays.length > 0 ? f.weekdays : [todayIdx];
      return { ...f, schedule_type: "weekly", weekdays };
    });
  };

  const setPart = (i: number, v: string) => {
    setForm((f) => {
      const parts = [...f.parts];
      parts[i] = v;
      return { ...f, parts };
    });
  };
  const addPart = () => setForm((f) => (f.parts.length >= 30 ? f : { ...f, parts: [...f.parts, ""] }));
  const removePart = (i: number) =>
    setForm((f) => ({ ...f, parts: f.parts.filter((_, idx) => idx !== i) }));

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.name.trim()) {
      toast.error("Name is required.");
      return;
    }
    if (form.schedule_type === "weekly" && form.weekdays.length === 0) {
      toast.error("Pick at least one weekday.");
      return;
    }
    const parts = form.parts.map((p) => p.trim()).filter(Boolean);
    setBusy(true);
    const payload = {
      name: form.name.trim(),
      description: form.description,
      category_id: form.category_id ? Number(form.category_id) : null,
      tracking_type: form.tracking_type,
      target_value: form.target_value === "" ? null : Number(form.target_value),
      target_unit: form.target_unit,
      schedule_type: form.schedule_type,
      weekdays: form.schedule_type === "daily" ? ALL_WEEKDAYS : form.weekdays,
      priority: form.priority,
      parts,
    } as Partial<Habit>;
    try {
      if (habit) {
        await update.mutateAsync({ id: habit.id, patch: payload });
        toast.success(`“${payload.name}” updated.`);
      } else {
        await create.mutateAsync(payload);
        toast.success(`“${payload.name}” created.`);
      }
      onClose();
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const needsTarget = form.tracking_type !== "boolean";
  const trimmedParts = form.parts.map((p) => p.trim()).filter(Boolean);

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={habit ? "Edit habit" : "New habit"}
      width="34rem"
    >
      <form onSubmit={submit} className="space-y-4">
        <div>
          <label className="label" htmlFor="h-name">Name *</label>
          <input
            id="h-name"
            className="input"
            autoFocus
            maxLength={120}
            placeholder="e.g. Read, Push ups, Drink water"
            value={form.name}
            onChange={(e) => set("name", e.target.value)}
          />
        </div>

        <div>
          <label className="label" htmlFor="h-desc">Description</label>
          <textarea
            id="h-desc"
            className="input min-h-16 resize-y"
            placeholder="Optional details"
            value={form.description}
            onChange={(e) => set("description", e.target.value)}
          />
        </div>

        <div className="grid gap-3 sm:grid-cols-3">
          <div>
            <label className="label" htmlFor="h-cat">Category</label>
            <Select
              id="h-cat"
              value={form.category_id}
              onChange={(e) => set("category_id", e.target.value)}
            >
              <option value="">Other (none)</option>
              {(cats?.categories ?? []).map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </Select>
          </div>
          <div>
            <label className="label" htmlFor="h-sched">Schedule</label>
            <Select
              id="h-sched"
              value={form.schedule_type}
              onChange={(e) => setSchedule(e.target.value)}
            >
              {SCHEDULE_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </Select>
          </div>
          <div>
            <label className="label" htmlFor="h-priority">Priority</label>
            <Select
              id="h-priority"
              value={form.priority}
              onChange={(e) => set("priority", e.target.value as HabitPriority)}
            >
              {PRIORITY_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </Select>
          </div>
        </div>

        {form.schedule_type === "weekly" && (
          <div>
            <span className="label">Active weekdays *</span>
            <div className="flex flex-wrap gap-1.5">
              {WEEKDAY_NAMES.map((name, i) => {
                const active = form.weekdays.includes(i);
                return (
                  <button
                    key={name}
                    type="button"
                    onClick={() => toggleWeekday(i)}
                    className="btn btn-sm"
                    style={{
                      background: active ? "var(--brand)" : "transparent",
                      color: active ? "var(--brand-fg)" : "var(--muted)",
                      border: `1px solid ${active ? "var(--brand)" : "var(--line-strong)"}`,
                    }}
                  >
                    {name}
                  </button>
                );
              })}
            </div>
            <p className="mt-1.5 text-[0.7rem]" style={{ color: "var(--faint)" }}>
              {form.weekdays.length === 7
                ? "All seven days — this is effectively “every day”."
                : `${form.weekdays.length} day(s) a week: ${form.weekdays
                    .map((d) => WEEKDAY_NAMES[d])
                    .join(", ")}`}
            </p>
          </div>
        )}

        <div>
          <span className="label">How do you measure it?</span>
          <div className="grid gap-2 sm:grid-cols-2">
            {TRACKING_OPTIONS.map((opt) => {
              const active = form.tracking_type === opt.value;
              return (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => set("tracking_type", opt.value)}
                  className="rounded-lg border p-2.5 text-left transition-colors"
                  style={{
                    borderColor: active ? "var(--brand)" : "var(--line)",
                    background: active ? "var(--brand-soft)" : "var(--surface)",
                  }}
                >
                  <div className="text-xs font-bold" style={{ color: active ? "var(--brand)" : "var(--foreground)" }}>
                    {opt.label}
                  </div>
                  <div className="mt-0.5 text-[0.68rem]" style={{ color: "var(--muted)" }}>
                    {opt.hint}
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        {needsTarget && (
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="label" htmlFor="h-target">Target value</label>
              <input
                id="h-target"
                type="number"
                min="0"
                step="any"
                className="input"
                placeholder="e.g. 20"
                value={form.target_value}
                onChange={(e) => set("target_value", e.target.value)}
              />
            </div>
            <div>
              <label className="label" htmlFor="h-unit">Unit</label>
              <input
                id="h-unit"
                className="input"
                maxLength={20}
                placeholder={form.tracking_type === "duration" ? "minutes" : "pages, km…"}
                value={form.target_unit}
                onChange={(e) => set("target_unit", e.target.value)}
              />
            </div>
          </div>
        )}

        {/* Partitions: split one habit into named parts (Prayer → Fajr, …). */}
        <div>
          <span className="label">Partitions (optional)</span>
          <p className="mb-2 text-[0.7rem]" style={{ color: "var(--faint)" }}>
            Split this habit into parts you can tick off individually — e.g. Prayer →
            Fajr, Dohr, Asr, Maghrib, Isha. Ticking some (but not all) records the day
            as half done.
          </p>
          {form.parts.length > 0 && (
            <div className="mb-2 space-y-1.5">
              {form.parts.map((p, i) => (
                <div key={i} className="flex items-center gap-1.5">
                  <span className="w-5 shrink-0 text-center text-[0.68rem] font-bold" style={{ color: "var(--faint)" }}>
                    {i + 1}
                  </span>
                  <input
                    className="input"
                    maxLength={40}
                    placeholder={`Part ${i + 1} (e.g. ${i === 0 ? "Fajr" : "Dohr"})`}
                    value={p}
                    onChange={(e) => setPart(i, e.target.value)}
                    aria-label={`Part ${i + 1}`}
                  />
                  <button
                    type="button"
                    className="btn btn-ghost btn-sm shrink-0"
                    onClick={() => removePart(i)}
                    aria-label={`Remove part ${i + 1}`}
                  >
                    ✕
                  </button>
                </div>
              ))}
            </div>
          )}
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            onClick={addPart}
            disabled={form.parts.length >= 30 || trimmedParts.length >= 30}
          >
            + Add part
          </button>
          {trimmedParts.length > 0 && (
            <div className="mt-2 flex flex-wrap gap-1.5">
              {trimmedParts.map((p) => (
                <span key={p} className="chip" style={{ background: "var(--brand-soft)", color: "var(--brand)" }}>
                  {p}
                </span>
              ))}
            </div>
          )}
        </div>

        <div className="flex justify-end gap-2 pt-1">
          <button type="button" className="btn btn-ghost" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          <button type="submit" className="btn btn-primary" disabled={busy}>
            {busy ? "Saving…" : habit ? "Save changes" : "Create habit"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

// ---------------------------------------------------------------------------
// Grouping: cards are bucketed by how often they run
// ---------------------------------------------------------------------------
interface HabitGroup {
  key: string;
  label: string;
  habits: Habit[];
}

/** How many days a week the habit runs (7 = every day). */
function daysPerWeek(h: Habit): number {
  if (h.schedule_type !== "weekly") return 7;
  return h.weekdays.length;
}

const PRIORITY_RANK: Record<HabitPriority, number> = {
  urgent: 0,
  high: 1,
  medium: 2,
  low: 3,
};

function groupLabel(days: number): string {
  if (days >= 7) return "Every day";
  if (days === 1) return "Once a week";
  if (days === 2) return "Twice a week";
  return `${days} times a week`;
}

/** Bucket habits by schedule period, sorted by priority then name. */
function groupHabits(habits: Habit[]): HabitGroup[] {
  const buckets = new Map<number, Habit[]>();
  for (const h of habits) {
    const days = daysPerWeek(h);
    const list = buckets.get(days);
    if (list) list.push(h);
    else buckets.set(days, [h]);
  }
  const sortedDays = [...buckets.keys()].sort((a, b) => b - a);
  return sortedDays.map((days) => ({
    key: String(days),
    label: groupLabel(days),
    habits: buckets.get(days)!.sort((a, b) => {
      const pa = PRIORITY_RANK[a.priority ?? "medium"] ?? 2;
      const pb = PRIORITY_RANK[b.priority ?? "medium"] ?? 2;
      if (pa !== pb) return pa - pb;
      return a.name.localeCompare(b.name, undefined, { sensitivity: "base" });
    }),
  }));
}

// ---------------------------------------------------------------------------
// Habits page
// ---------------------------------------------------------------------------
export default function HabitsPage() {
  const [showArchived, setShowArchived] = useState(false);
  const [editing, setEditing] = useState<Habit | null>(null);
  const [creating, setCreating] = useState(false);
  const [deleting, setDeleting] = useState<Habit | null>(null);
  const toast = useToast();

  const { data, isLoading, error, refetch } = useHabits();
  const archive = useArchiveHabit();
  const remove = useDeleteHabit();

  if (isLoading) return <Spinner label="Loading habits…" />;
  if (error) return <ErrorBox error={error} onRetry={() => void refetch()} />;

  const all = data?.habits ?? [];
  const visible = all.filter((h) => (showArchived ? true : !h.is_archived));
  const archivedCount = all.filter((h) => h.is_archived).length;
  const groups = groupHabits(visible);

  const confirmDelete = async () => {
    if (!deleting) return;
    try {
      await remove.mutateAsync(deleting.id);
      toast.success(`“${deleting.name}” and its records deleted.`);
      setDeleting(null);
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  const toggleArchive = async (h: Habit) => {
    try {
      await archive.mutateAsync({ id: h.id, archived: !h.is_archived });
      toast.success(h.is_archived ? `“${h.name}” restored.` : `“${h.name}” archived.`);
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Habits"
        subtitle={
          all.length > 0
            ? `${all.filter((h) => !h.is_archived).length} active${archivedCount > 0 ? ` · ${archivedCount} archived` : ""}`
            : "Define what you want to track"
        }
        actions={
          <button className="btn btn-primary" onClick={() => setCreating(true)}>
            + New habit
          </button>
        }
      />

      {all.length === 0 ? (
        <EmptyState
          icon="🎯"
          title="No habits yet"
          hint="Habits are the building blocks: track them daily, then watch your statistics grow."
          action={
            <button className="btn btn-primary" onClick={() => setCreating(true)}>
              Create your first habit
            </button>
          }
        />
      ) : (
        <>
          {groups.map((group) => (
            <section key={group.key} className="space-y-3">
              <div className="flex items-center gap-2">
                <h2 className="text-xs font-bold uppercase tracking-wide" style={{ color: "var(--muted)" }}>
                  {group.label}
                </h2>
                <span className="chip" style={{ background: "var(--surface-3)", color: "var(--faint)" }}>
                  {group.habits.length}
                </span>
                <div className="h-px flex-1" style={{ background: "var(--line)" }} />
              </div>

              <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
                {group.habits.map((h) => {
                  const pStyle = PRIORITY_STYLE[h.priority ?? "medium"] ?? PRIORITY_STYLE.medium;
                  const parts = h.parts ?? [];
                  return (
                    <Card key={h.id} className="flex flex-col">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <h3 className="truncate text-sm font-bold">{h.name}</h3>
                            <span
                              className="chip"
                              style={{ background: pStyle.bg, color: pStyle.fg }}
                              title={`Priority: ${h.priority_label ?? h.priority}`}
                            >
                              {h.priority_label ?? h.priority}
                            </span>
                            {h.is_archived && (
                              <span className="chip" style={{ background: "var(--surface-3)", color: "var(--faint)" }}>
                                archived
                              </span>
                            )}
                          </div>
                          {h.category && (
                            <span className="chip mt-1" style={{ background: "var(--brand-soft)", color: "var(--brand)" }}>
                              {h.category}
                            </span>
                          )}
                        </div>
                      </div>

                      <dl className="mt-3 space-y-1 text-xs">
                        <div className="flex justify-between gap-2">
                          <dt style={{ color: "var(--muted)" }}>Type</dt>
                          <dd className="font-semibold">{h.tracking_type_label}</dd>
                        </div>
                        <div className="flex justify-between gap-2">
                          <dt style={{ color: "var(--muted)" }}>Target</dt>
                          <dd className="font-semibold">{h.target_label || "—"}</dd>
                        </div>
                        <div className="flex justify-between gap-2">
                          <dt style={{ color: "var(--muted)" }}>Schedule</dt>
                          <dd className="font-semibold">{h.schedule_label}</dd>
                        </div>
                        <div className="flex justify-between gap-2">
                          <dt style={{ color: "var(--muted)" }}>Since</dt>
                          <dd className="font-semibold">{fmtDate(h.created_at)}</dd>
                        </div>
                      </dl>

                      {parts.length > 0 && (
                        <div className="mt-2 flex flex-wrap gap-1">
                          {parts.map((p) => (
                            <span
                              key={p}
                              className="chip"
                              style={{ background: "var(--info-soft)", color: "var(--info)" }}
                              title={`Partition of ${h.name}`}
                            >
                              {p}
                            </span>
                          ))}
                        </div>
                      )}

                      <div className="mt-3 flex flex-wrap gap-1.5 pt-3" style={{ borderTop: "1px solid var(--line)" }}>
                        <button className="btn btn-ghost btn-sm" onClick={() => setEditing(h)}>
                          Edit
                        </button>
                        <button className="btn btn-ghost btn-sm" onClick={() => void toggleArchive(h)}>
                          {h.is_archived ? "Restore" : "Archive"}
                        </button>
                        <button
                          className="btn btn-sm ml-auto"
                          style={{ color: "var(--danger)" }}
                          onClick={() => setDeleting(h)}
                        >
                          Delete
                        </button>
                      </div>
                    </Card>
                  );
                })}
              </div>
            </section>
          ))}

          {archivedCount > 0 && (
            <button className="btn btn-ghost btn-sm" onClick={() => setShowArchived((v) => !v)}>
              {showArchived ? "Hide archived" : `Show archived (${archivedCount})`}
            </button>
          )}
        </>
      )}

      <HabitModal open={creating || editing !== null} habit={editing} onClose={() => {
        setCreating(false);
        setEditing(null);
      }} />

      <ConfirmDialog
        open={deleting !== null}
        title="Delete habit"
        message={
          deleting
            ? `Delete “${deleting.name}” permanently? All of its records will be deleted too. This cannot be undone.`
            : ""
        }
        onConfirm={() => void confirmDelete()}
        onCancel={() => setDeleting(null)}
        busy={remove.isPending}
      />
    </div>
  );
}
