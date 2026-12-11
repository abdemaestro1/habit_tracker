"use client";

import { useState } from "react";
import {
  Card,
  ConfirmDialog,
  EmptyState,
  ErrorBox,
  Modal,
  PageHeader,
  ProgressBar,
  Select,
  Spinner,
  fmtDate,
  fmtPct,
} from "@/components/ui";
import { DatePicker } from "@/components/ui/date-picker";
import { useToast } from "@/components/Toast";
import { errorMessage } from "@/lib/api";
import {
  useArchiveGoal,
  useCreateGoal,
  useCreateMilestone,
  useDeleteGoal,
  useDeleteMilestone,
  useGoals,
  useHabits,
  useMilestones,
  useReorderMilestones,
  useSetGoalProgress,
  useSetGoalStatus,
  useToggleMilestone,
  useUpdateGoal,
} from "@/lib/queries";
import type { Goal, GoalPriority, GoalStatus, Milestone, ProgressMode } from "@/lib/types";

const PRIORITY_STYLE: Record<string, { bg: string; fg: string }> = {
  low: { bg: "var(--surface-2)", fg: "var(--muted)" },
  medium: { bg: "var(--info-soft)", fg: "var(--info)" },
  high: { bg: "var(--warning-soft)", fg: "var(--warning)" },
  urgent: { bg: "var(--danger-soft)", fg: "var(--danger)" },
};

const STATUS_STYLE: Record<string, { bg: string; fg: string }> = {
  not_started: { bg: "var(--surface-2)", fg: "var(--muted)" },
  in_progress: { bg: "var(--brand-soft)", fg: "var(--brand)" },
  completed: { bg: "var(--success-soft)", fg: "var(--success)" },
  paused: { bg: "var(--warning-soft)", fg: "var(--warning)" },
  cancelled: { bg: "var(--surface-3)", fg: "var(--faint)" },
  overdue: { bg: "var(--danger-soft)", fg: "var(--danger)" },
};

/** Every status a goal can be set to — card control and modal share it. */
const GOAL_STATUS_OPTIONS: { value: GoalStatus; label: string }[] = [
  { value: "not_started", label: "Not started" },
  { value: "in_progress", label: "In progress" },
  { value: "paused", label: "Paused" },
  { value: "completed", label: "Completed" },
  { value: "cancelled", label: "Cancelled" },
];

interface GoalForm {
  title: string;
  description: string;
  start_date: string;
  deadline: string;
  priority: GoalPriority;
  progress_mode: ProgressMode;
  manual_progress: string;
  status: GoalStatus;
  notes: string;
  habit_ids: number[];
}

const EMPTY_FORM: GoalForm = {
  title: "",
  description: "",
  start_date: "",
  deadline: "",
  priority: "medium",
  progress_mode: "manual",
  manual_progress: "0",
  status: "not_started",
  notes: "",
  habit_ids: [],
};

// ---------------------------------------------------------------------------
// Goal create/edit modal
// ---------------------------------------------------------------------------
function GoalModal({
  open,
  goal,
  onClose,
}: {
  open: boolean;
  goal: Goal | null;
  onClose: () => void;
}) {
  const [form, setForm] = useState<GoalForm>(
    goal
      ? {
          title: goal.title,
          description: goal.description,
          start_date: goal.start_date ?? "",
          deadline: goal.deadline ?? "",
          priority: goal.priority,
          progress_mode: goal.progress_mode,
          manual_progress: String(goal.manual_progress),
          status: goal.status,
          notes: goal.notes,
          habit_ids: goal.habit_ids ?? [],
        }
      : EMPTY_FORM,
  );
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const create = useCreateGoal();
  const update = useUpdateGoal();
  const { data: habits } = useHabits();

  const [lastKey, setLastKey] = useState(`${goal?.id ?? "new"}`);
  const key = `${goal?.id ?? "new"}`;
  if (open && key !== lastKey) {
    setLastKey(key);
    setForm(
      goal
        ? {
            title: goal.title,
            description: goal.description,
            start_date: goal.start_date ?? "",
            deadline: goal.deadline ?? "",
            priority: goal.priority,
            progress_mode: goal.progress_mode,
            manual_progress: String(goal.manual_progress),
            status: goal.status,
            notes: goal.notes,
            habit_ids: goal.habit_ids ?? [],
          }
        : EMPTY_FORM,
    );
  }

  const set = <K extends keyof GoalForm>(k: K, v: GoalForm[K]) =>
    setForm((f) => ({ ...f, [k]: v }));

  const toggleHabit = (id: number) =>
    setForm((f) => ({
      ...f,
      habit_ids: f.habit_ids.includes(id)
        ? f.habit_ids.filter((x) => x !== id)
        : [...f.habit_ids, id],
    }));

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.title.trim()) {
      toast.error("Title is required.");
      return;
    }
    if (form.start_date && form.deadline && form.start_date > form.deadline) {
      toast.error("Start date must be on or before the deadline.");
      return;
    }
    setBusy(true);
    const payload = {
      title: form.title.trim(),
      description: form.description,
      start_date: form.start_date || null,
      deadline: form.deadline || null,
      priority: form.priority,
      progress_mode: form.progress_mode,
      manual_progress: Number(form.manual_progress || 0),
      status: form.status,
      notes: form.notes,
      habit_ids: form.habit_ids,
    };
    try {
      if (goal) {
        await update.mutateAsync({ id: goal.id, patch: payload as Partial<Goal> });
        toast.success("Goal updated.");
      } else {
        await create.mutateAsync(payload as Partial<Goal>);
        toast.success("Goal created.");
      }
      onClose();
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const activeHabits = (habits?.habits ?? []).filter((h) => !h.is_archived);

  return (
    <Modal open={open} onClose={onClose} title={goal ? "Edit goal" : "New goal"} width="36rem">
      <form onSubmit={submit} className="space-y-4">
        <div>
          <label className="label" htmlFor="g-title">Title *</label>
          <input
            id="g-title"
            className="input"
            autoFocus
            maxLength={120}
            placeholder="e.g. Run a half marathon"
            value={form.title}
            onChange={(e) => set("title", e.target.value)}
          />
        </div>

        <div>
          <label className="label" htmlFor="g-desc">Description</label>
          <textarea
            id="g-desc"
            className="input min-h-16 resize-y"
            placeholder="Why this matters"
            value={form.description}
            onChange={(e) => set("description", e.target.value)}
          />
        </div>

        <div className="grid gap-3 sm:grid-cols-3">
          <div>
            <span className="label">Start date</span>
            <DatePicker
              id="g-start"
              value={form.start_date}
              onChange={(iso) => set("start_date", iso)}
              label="Start date"
              placeholder="Not set"
              clearable
            />
          </div>
          <div>
            <span className="label">Deadline</span>
            <DatePicker
              id="g-deadline"
              value={form.deadline}
              onChange={(iso) => set("deadline", iso)}
              label="Deadline"
              placeholder="Not set"
              min={form.start_date || undefined}
              clearable
            />
          </div>
          <div>
            <label className="label" htmlFor="g-prio">Priority</label>
            <Select id="g-prio" value={form.priority} onChange={(e) => set("priority", e.target.value as GoalPriority)}>
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
              <option value="urgent">Urgent</option>
            </Select>
          </div>
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label className="label" htmlFor="g-mode">Progress</label>
            <Select id="g-mode" value={form.progress_mode}
              onChange={(e) => set("progress_mode", e.target.value as ProgressMode)}>
              <option value="manual">Set manually</option>
              <option value="auto_habits">Computed from linked habits</option>
            </Select>
          </div>
          <div>
            <label className="label" htmlFor="g-status">Status</label>
            <Select id="g-status" value={form.status} onChange={(e) => set("status", e.target.value as GoalStatus)}>
              {GOAL_STATUS_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </Select>
            <p className="mt-1 text-[0.7rem]" style={{ color: "var(--faint)" }}>
              Completing a goal requires every milestone to be done first.
            </p>
          </div>
        </div>

        {form.progress_mode === "manual" && (
          <div>
            <label className="label" htmlFor="g-progress">Progress (%)</label>
            <div className="flex items-center gap-3">
              <input
                id="g-progress"
                type="range"
                min={0}
                max={100}
                step={1}
                className="flex-1 accent-[var(--brand)]"
                value={form.manual_progress}
                onChange={(e) => set("manual_progress", e.target.value)}
              />
              <input
                type="number"
                min={0}
                max={100}
                className="input w-20 text-center"
                value={form.manual_progress}
                onChange={(e) => set("manual_progress", e.target.value)}
              />
            </div>
            <p className="mt-1 text-[0.7rem]" style={{ color: "var(--faint)" }}>
              Progress is never auto-completed — reaching 100% does not close the goal.
            </p>
          </div>
        )}

        {activeHabits.length > 0 && (
          <div>
            <span className="label">
              Linked habits {form.progress_mode === "auto_habits" && <b style={{ color: "var(--brand)" }}>— required for computed progress</b>}
            </span>
            <div className="flex flex-wrap gap-1.5">
              {activeHabits.map((h) => {
                const active = form.habit_ids.includes(h.id);
                return (
                  <button
                    key={h.id}
                    type="button"
                    onClick={() => toggleHabit(h.id)}
                    className="btn btn-sm"
                    style={{
                      background: active ? "var(--brand-soft)" : "transparent",
                      color: active ? "var(--brand)" : "var(--muted)",
                      border: `1px solid ${active ? "var(--brand)" : "var(--line-strong)"}`,
                    }}
                  >
                    {active ? "✓ " : ""}{h.name}
                  </button>
                );
              })}
            </div>
          </div>
        )}

        <div>
          <label className="label" htmlFor="g-notes">Notes</label>
          <textarea id="g-notes" className="input min-h-12 resize-y" value={form.notes}
            onChange={(e) => set("notes", e.target.value)} />
        </div>

        <div className="flex justify-end gap-2 pt-1">
          <button type="button" className="btn btn-ghost" onClick={onClose} disabled={busy}>Cancel</button>
          <button type="submit" className="btn btn-primary" disabled={busy}>
            {busy ? "Saving…" : goal ? "Save changes" : "Create goal"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

// ---------------------------------------------------------------------------
// Milestones panel
// ---------------------------------------------------------------------------
function MilestoneList({ goal }: { goal: Goal }) {
  const [title, setTitle] = useState("");
  const [deadline, setDeadline] = useState("");
  const toast = useToast();
  const { data, isLoading } = useMilestones(goal.id);
  const addMilestone = useCreateMilestone();
  const toggle = useToggleMilestone();
  const remove = useDeleteMilestone();
  const reorder = useReorderMilestones();

  const milestones = data?.milestones ?? [];

  const add = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;
    try {
      await addMilestone.mutateAsync({
        goalId: goal.id,
        payload: { title: title.trim(), deadline: deadline || null } as Partial<Milestone>,
      });
      setTitle("");
      setDeadline("");
      toast.success("Milestone added.");
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  const toggleOne = async (m: Milestone) => {
    try {
      await toggle.mutateAsync({
        goalId: goal.id,
        milestoneId: m.id,
        completed: !m.is_completed,
      });
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  const deleteOne = async (m: Milestone) => {
    try {
      await remove.mutateAsync({ goalId: goal.id, milestoneId: m.id });
      toast.success("Milestone deleted.");
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  const move = async (m: Milestone, dir: -1 | 1) => {
    const ids = milestones.map((x) => x.id);
    const i = ids.indexOf(m.id);
    const j = i + dir;
    if (i < 0 || j < 0 || j >= ids.length) return;
    [ids[i], ids[j]] = [ids[j], ids[i]];
    try {
      await reorder.mutateAsync({ goalId: goal.id, orderedIds: ids });
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  if (isLoading) return <Spinner label="Loading milestones…" />;

  return (
    <div className="space-y-3">
      {milestones.length > 0 && (
        <ul className="space-y-1.5">
          {milestones.map((m) => (
            <li
              key={m.id}
              className="group flex items-start gap-2.5 rounded-lg border px-3 py-2"
              style={{
                borderColor: m.is_overdue && !m.is_completed ? "var(--danger)" : "var(--line)",
                background: m.is_overdue && !m.is_completed ? "var(--danger-soft)" : "var(--surface-2)",
              }}
            >
              <button
                onClick={() => void toggleOne(m)}
                aria-label={m.is_completed ? "Mark incomplete" : "Mark complete"}
                className="mt-0.5 flex size-[18px] shrink-0 items-center justify-center rounded border text-[0.65rem] font-bold"
                style={{
                  borderColor: m.is_completed ? "var(--success)" : "var(--line-strong)",
                  background: m.is_completed ? "var(--success)" : "transparent",
                  color: m.is_completed ? "var(--on-accent)" : "transparent",
                }}
              >
                ✓
              </button>
              <div className="min-w-0 flex-1">
                <div
                  className="text-xs font-semibold"
                  style={{
                    textDecoration: m.is_completed ? "line-through" : "none",
                    color: m.is_completed ? "var(--faint)" : "var(--foreground)",
                  }}
                >
                  {m.title}
                </div>
                <div className="mt-0.5 flex flex-wrap gap-2 text-[0.68rem]" style={{ color: "var(--muted)" }}>
                  {m.deadline && (
                    <span style={{ color: m.is_overdue && !m.is_completed ? "var(--danger)" : undefined }}>
                      due {fmtDate(m.deadline)}
                      {m.is_overdue && !m.is_completed ? " (overdue)" : ""}
                    </span>
                  )}
                </div>
              </div>
              <div className="flex shrink-0 gap-0.5 opacity-0 transition-opacity group-hover:opacity-100 focus-within:opacity-100">
                <button className="btn btn-ghost btn-sm !px-1.5" title="Move up" disabled={milestones.indexOf(m) === 0}
                  onClick={() => void move(m, -1)}>↑</button>
                <button className="btn btn-ghost btn-sm !px-1.5" title="Move down"
                  disabled={milestones.indexOf(m) === milestones.length - 1}
                  onClick={() => void move(m, 1)}>↓</button>
                <button className="btn btn-ghost btn-sm !px-1.5" title="Delete"
                  style={{ color: "var(--danger)" }}
                  onClick={() => void deleteOne(m)}>✕</button>
              </div>
            </li>
          ))}
        </ul>
      )}

      <form onSubmit={add} className="flex flex-wrap gap-2">
        <input
          className="input min-w-40 flex-1"
          placeholder="New milestone title"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          maxLength={120}
        />
        <DatePicker
          value={deadline}
          onChange={setDeadline}
          label="Milestone deadline"
          placeholder="No deadline"
          className="w-40"
          clearable
        />
        <button className="btn btn-ghost" type="submit" disabled={!title.trim() || addMilestone.isPending}>
          Add
        </button>
      </form>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Goal card
// ---------------------------------------------------------------------------
function GoalCard({
  goal,
  onEdit,
  onDelete,
}: {
  goal: Goal;
  onEdit: () => void;
  onDelete: () => void;
}) {
  const [details, setDetails] = useState(false);
  const [manual, setManual] = useState(String(goal.manual_progress));
  const toast = useToast();
  const setProgress = useSetGoalProgress();
  const setStatus = useSetGoalStatus();
  const archive = useArchiveGoal();
  const ms = goal.milestones;

  const commitManual = async () => {
    const value = Number(manual);
    if (Number.isNaN(value)) return;
    try {
      await setProgress.mutateAsync({ id: goal.id, progress: value });
      toast.success("Progress updated.");
    } catch (err) {
      toast.error(errorMessage(err));
      setManual(String(goal.manual_progress));
    }
  };

  /** The status pill doubles as the control — pick a new status in place. */
  const changeStatus = async (next: GoalStatus) => {
    if (next === goal.status) return;
    try {
      await setStatus.mutateAsync({ id: goal.id, status: next });
      toast.success("Goal status updated.");
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  const st = STATUS_STYLE[goal.status] ?? STATUS_STYLE.not_started;
  const pr = PRIORITY_STYLE[goal.priority] ?? PRIORITY_STYLE.medium;

  return (
    <Card>
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <h3 className="truncate text-sm font-bold">{goal.title}</h3>
            {goal.is_overdue && goal.status !== "completed" && (
              <span className="chip" style={{ background: STATUS_STYLE.overdue.bg, color: STATUS_STYLE.overdue.fg }}>
                Overdue
              </span>
            )}
            <span className="chip" style={{ background: pr.bg, color: pr.fg }}>
              {goal.priority_label}
            </span>
          </div>
          {goal.description && (
            <p className="mt-1 line-clamp-2 text-xs" style={{ color: "var(--muted)" }}>
              {goal.description}
            </p>
          )}
        </div>

        <Select
          value={goal.status}
          onChange={(e) => void changeStatus(e.target.value as GoalStatus)}
          disabled={setStatus.isPending}
          aria-label={`Status of ${goal.title}`}
          className="w-auto shrink-0 cursor-pointer py-1 pr-7 text-[0.72rem] font-semibold"
          style={{
            backgroundColor: st.bg,
            color: st.fg,
            borderRadius: 999,
            border: "1px solid color-mix(in srgb, currentColor 30%, transparent)",
          }}
        >
          {GOAL_STATUS_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </Select>
      </div>

      {/* Progress */}
      <div className="mt-3">
        <div className="mb-1 flex items-center justify-between text-[0.72rem]">
          <span style={{ color: "var(--muted)" }}>
            {goal.progress_mode === "auto_habits" ? "From linked habits" : "Manual"}
          </span>
          <span className="font-bold">{fmtPct(goal.progress)}</span>
        </div>
        <ProgressBar
          value={goal.progress}
          tone={goal.is_overdue ? "danger" : goal.progress >= 100 ? "success" : "brand"}
        />
      </div>

      {/* Meta */}
      <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-[0.7rem]" style={{ color: "var(--muted)" }}>
        {goal.deadline && (
          <span>
            Deadline <b style={{ color: goal.is_overdue ? "var(--danger)" : "inherit)" }}>{fmtDate(goal.deadline)}</b>
          </span>
        )}
        {ms && ms.total > 0 && (
          <span>
            Milestones <b>{ms.completed}/{ms.total}</b>
          </span>
        )}
        {goal.category && <span>{goal.category}</span>}
      </div>

      {/* Inline manual progress editor */}
      {goal.progress_mode === "manual" && details && (
        <div className="mt-3 flex items-center gap-2">
          <input
            type="range"
            min={0}
            max={100}
            className="flex-1 accent-[var(--brand)]"
            value={manual}
            onChange={(e) => setManual(e.target.value)}
          />
          <input
            type="number"
            min={0}
            max={100}
            className="input w-20 text-center"
            value={manual}
            onChange={(e) => setManual(e.target.value)}
          />
          <button className="btn btn-primary btn-sm" onClick={() => void commitManual()}
            disabled={setProgress.isPending}>
            Set
          </button>
        </div>
      )}

      {/* Milestones */}
      {details && (
        <div className="mt-4 pt-3" style={{ borderTop: "1px solid var(--line)" }}>
          <div className="mb-2 text-[0.7rem] font-bold uppercase tracking-wide" style={{ color: "var(--muted)" }}>
            Milestones
          </div>
          <MilestoneList goal={goal} />
        </div>
      )}

      <div className="mt-3 flex flex-wrap gap-1.5 pt-3" style={{ borderTop: "1px solid var(--line)" }}>
        <button className="btn btn-ghost btn-sm" onClick={() => setDetails((v) => !v)}>
          {details ? "Hide details" : "Milestones"}
        </button>
        <button className="btn btn-ghost btn-sm" onClick={onEdit}>Edit</button>
        <button className="btn btn-ghost btn-sm" onClick={() => void archive.mutateAsync({ id: goal.id, archived: !goal.is_archived })
          .then(() => toast.success(goal.is_archived ? "Goal restored." : "Goal archived."))
          .catch((e) => toast.error(errorMessage(e)))}>
          {goal.is_archived ? "Restore" : "Archive"}
        </button>
        <button className="btn btn-sm ml-auto" style={{ color: "var(--danger)" }} onClick={onDelete}>
          Delete
        </button>
      </div>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Goals page
// ---------------------------------------------------------------------------
export default function GoalsPage() {
  const [showArchived, setShowArchived] = useState(false);
  const [statusFilter, setStatusFilter] = useState("");
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<Goal | null>(null);
  const [deleting, setDeleting] = useState<Goal | null>(null);

  const toast = useToast();
  const { data, isLoading, error, refetch } = useGoals(showArchived);
  const remove = useDeleteGoal();

  if (isLoading) return <Spinner label="Loading goals…" />;
  if (error) return <ErrorBox error={error} onRetry={() => void refetch()} />;

  let goals = data?.goals ?? [];
  if (statusFilter) goals = goals.filter((g) => g.status === statusFilter);

  const confirmDelete = async () => {
    if (!deleting) return;
    try {
      await remove.mutateAsync(deleting.id);
      toast.success("Goal deleted.");
      setDeleting(null);
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Goals"
        subtitle="Long-term outcomes with milestones — progress never completes itself"
        actions={
          <button className="btn btn-primary" onClick={() => setCreating(true)}>
            + New goal
          </button>
        }
      />

      <div className="flex flex-wrap items-center gap-2">
        <Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="input w-44">
          <option value="">All statuses</option>
          <option value="not_started">Not started</option>
          <option value="in_progress">In progress</option>
          <option value="completed">Completed</option>
          <option value="paused">Paused</option>
          <option value="cancelled">Cancelled</option>
        </Select>
        {(data?.goals ?? []).some((g) => g.is_archived) || showArchived ? (
          <button className="btn btn-ghost btn-sm" onClick={() => setShowArchived((v) => !v)}>
            {showArchived ? "Hide archived" : "Show archived"}
          </button>
        ) : null}
      </div>

      {(data?.goals ?? []).length === 0 ? (
        <EmptyState
          icon="🏆"
          title="No goals yet"
          hint="Goals group your habits into outcomes: set a deadline, break it into milestones, and track progress without ever auto-completing."
          action={
            <button className="btn btn-primary" onClick={() => setCreating(true)}>
              Create your first goal
            </button>
          }
        />
      ) : goals.length === 0 ? (
        <EmptyState title="No goals match this filter" hint="Try a different status." />
      ) : (
        // items-start keeps every card at its natural height: expanding one
        // goal's milestones no longer stretches (and spaces out) its row.
        <div className="grid items-start gap-3 lg:grid-cols-2 xl:grid-cols-3">
          {goals.map((g) => (
            <GoalCard
              key={g.id}
              goal={g}
              onEdit={() => setEditing(g)}
              onDelete={() => setDeleting(g)}
            />
          ))}
        </div>
      )}

      <GoalModal
        open={creating || editing !== null}
        goal={editing}
        onClose={() => {
          setCreating(false);
          setEditing(null);
        }}
      />

      <ConfirmDialog
        open={deleting !== null}
        title="Delete goal"
        message={deleting ? `Delete “${deleting.title}”? Its milestones will be removed too. This cannot be undone.` : ""}
        onConfirm={() => void confirmDelete()}
        onCancel={() => setDeleting(null)}
        busy={remove.isPending}
      />
    </div>
  );
}
