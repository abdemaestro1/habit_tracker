"use client";

// ---------------------------------------------------------------------------
// Milestones — every milestone across every goal on one screen.
//
// The rows come from GET /api/milestones, which attaches each goal's context
// (title, status, deadline) so this page can group and filter without a
// second request per goal. Grouping/sorting of the *rows* is done here to
// keep the server contract simple.
// ---------------------------------------------------------------------------

import Link from "next/link";
import { useMemo, useState } from "react";
import {
  Card,
  EmptyState,
  ErrorBox,
  PageHeader,
  ProgressBar,
  SectionTitle,
  Select,
  Spinner,
  fmtDate,
} from "@/components/ui";
import { useToast } from "@/components/Toast";
import { errorMessage } from "@/lib/api";
import {
  useAllMilestones,
  useDeleteMilestone,
  useToggleMilestone,
} from "@/lib/queries";
import type { GoalStatus, MilestoneWithGoal } from "@/lib/types";

const STATUS_FILTERS = [
  { value: "all", label: "All milestones" },
  { value: "open", label: "Open" },
  { value: "completed", label: "Completed" },
  { value: "overdue", label: "Overdue" },
  { value: "due_soon", label: "Due soon" },
] as const;

const SORT_OPTIONS = [
  { value: "deadline", label: "By deadline" },
  { value: "goal", label: "By goal" },
  { value: "title", label: "By title" },
  { value: "created", label: "Newest first" },
] as const;

const GOAL_STATUS_STYLE: Record<GoalStatus, { bg: string; fg: string }> = {
  not_started: { bg: "var(--surface-2)", fg: "var(--muted)" },
  in_progress: { bg: "var(--brand-soft)", fg: "var(--brand)" },
  completed: { bg: "var(--success-soft)", fg: "var(--success)" },
  paused: { bg: "var(--warning-soft)", fg: "var(--warning)" },
  cancelled: { bg: "var(--surface-3)", fg: "var(--faint)" },
};

const PRIORITY_STYLE: Record<string, { bg: string; fg: string }> = {
  low: { bg: "var(--surface-3)", fg: "var(--muted)" },
  medium: { bg: "var(--surface-3)", fg: "var(--muted)" },
  high: { bg: "var(--warning-soft)", fg: "var(--warning)" },
  urgent: { bg: "var(--danger-soft)", fg: "var(--danger)" },
};

const PRIORITY_LABEL: Record<string, string> = {
  low: "Low",
  medium: "Medium",
  high: "High",
  urgent: "Urgent",
};

function StatTile({
  label,
  value,
  tone,
}: {
  label: string;
  value: number;
  tone?: string;
}) {
  return (
    <div
      className="rounded-xl border px-3.5 py-3"
      style={{ borderColor: "var(--line)", background: "var(--surface)" }}
    >
      <div
        className="text-lg font-bold tabular-nums"
        style={{ color: tone ?? "var(--foreground)" }}
      >
        {value}
      </div>
      <div className="text-[0.68rem] font-medium" style={{ color: "var(--muted)" }}>
        {label}
      </div>
    </div>
  );
}

/** One goal's worth of milestones. */
function GoalGroup({
  goalTitle,
  goalStatus,
  goalStatusLabel,
  goalDeadline,
  milestones,
}: {
  goalTitle: string;
  goalStatus: GoalStatus;
  goalStatusLabel: string;
  goalDeadline: string | null;
  milestones: MilestoneWithGoal[];
}) {
  const toast = useToast();
  const toggle = useToggleMilestone();
  const remove = useDeleteMilestone();

  const done = milestones.filter((m) => m.is_completed).length;
  const percent = milestones.length
    ? Math.round((done / milestones.length) * 100)
    : 0;
  const st = GOAL_STATUS_STYLE[goalStatus] ?? GOAL_STATUS_STYLE.not_started;

  const toggleOne = async (m: MilestoneWithGoal) => {
    try {
      await toggle.mutateAsync({
        goalId: m.goal_id,
        milestoneId: m.id,
        completed: !m.is_completed,
      });
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  const deleteOne = async (m: MilestoneWithGoal) => {
    try {
      await remove.mutateAsync({ goalId: m.goal_id, milestoneId: m.id });
      toast.success("Milestone deleted.");
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  return (
    <Card className="overflow-hidden">
      {/* Goal header */}
      <div className="flex flex-wrap items-center gap-2">
        <Link
          href="/goals"
          className="truncate text-sm font-bold hover:underline"
          style={{ color: "var(--foreground)" }}
        >
          {goalTitle}
        </Link>
        <span className="chip" style={{ background: st.bg, color: st.fg }}>
          {goalStatusLabel}
        </span>
        {goalDeadline && (
          <span className="text-[0.68rem]" style={{ color: "var(--muted)" }}>
            due {fmtDate(goalDeadline)}
          </span>
        )}
        <span
          className="ml-auto text-[0.68rem] font-semibold tabular-nums"
          style={{ color: "var(--muted)" }}
        >
          {done}/{milestones.length}
        </span>
      </div>

      <div className="mt-2">
        <ProgressBar value={percent} tone={percent === 100 ? "success" : "brand"} />
      </div>

      {/* Milestones */}
      <ul className="mt-3 space-y-1.5">
        {milestones.map((m) => {
          const overdue = m.is_overdue && !m.is_completed;
          const pr = PRIORITY_STYLE[m.priority] ?? PRIORITY_STYLE.medium;
          return (
            <li
              key={m.id}
              className="group flex items-start gap-2.5 rounded-lg border px-3 py-2"
              style={{
                borderColor: overdue ? "var(--danger)" : "var(--line)",
                background: overdue ? "var(--danger-soft)" : "var(--surface-2)",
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
                <div className="flex flex-wrap items-center gap-1.5">
                  <span
                    className="text-xs font-semibold"
                    style={{
                      textDecoration: m.is_completed ? "line-through" : "none",
                      color: m.is_completed ? "var(--faint)" : "var(--foreground)",
                    }}
                  >
                    {m.title}
                  </span>
                  {m.priority !== "medium" && (
                    <span className="chip !py-0" style={{ background: pr.bg, color: pr.fg }}>
                      {PRIORITY_LABEL[m.priority] ?? m.priority}
                    </span>
                  )}
                </div>

                {m.description && (
                  <p
                    className="mt-0.5 line-clamp-2 text-[0.7rem] leading-snug"
                    style={{ color: "var(--faint)" }}
                  >
                    {m.description}
                  </p>
                )}

                <div
                  className="mt-0.5 flex flex-wrap gap-2 text-[0.68rem]"
                  style={{ color: "var(--muted)" }}
                >
                  {m.deadline && (
                    <span style={{ color: overdue ? "var(--danger)" : undefined }}>
                      due {fmtDate(m.deadline)}
                      {overdue ? " (overdue)" : ""}
                    </span>
                  )}
                  {m.completed_at && <span>done {fmtDate(m.completed_at)}</span>}
                </div>
              </div>

              <button
                className="btn btn-ghost btn-sm shrink-0 !px-1.5 opacity-0 transition-opacity group-hover:opacity-100 focus-within:opacity-100"
                title="Delete"
                style={{ color: "var(--danger)" }}
                onClick={() => void deleteOne(m)}
              >
                ✕
              </button>
            </li>
          );
        })}
      </ul>
    </Card>
  );
}

export default function MilestonesPage() {
  const [status, setStatus] = useState<string>("all");
  const [sort, setSort] = useState<string>("deadline");
  const [includeArchived, setIncludeArchived] = useState(false);
  const [search, setSearch] = useState("");

  const { data, isLoading, error, refetch } = useAllMilestones(includeArchived);

  // Group rows by goal, preserving the server's ordering inside each group.
  const groups = useMemo(() => {
    const rows = data?.milestones ?? [];
    const needle = search.trim().toLowerCase();
    const visible = needle
      ? rows.filter(
          (m) =>
            m.title.toLowerCase().includes(needle) ||
            m.goal_title.toLowerCase().includes(needle) ||
            m.description.toLowerCase().includes(needle),
        )
      : rows;

    const byGoal = new Map<number, MilestoneWithGoal[]>();
    for (const m of visible) {
      const list = byGoal.get(m.goal_id) ?? [];
      list.push(m);
      byGoal.set(m.goal_id, list);
    }

    const out = [...byGoal.entries()].map(([goalId, list]) => ({
      goalId,
      goalTitle: list[0].goal_title,
      goalStatus: list[0].goal_status,
      goalStatusLabel: list[0].goal_status_label,
      goalDeadline: list[0].goal_deadline,
      milestones: list,
    }));

    // Groups follow the chosen sort too, so "By deadline" reads top-down.
    if (sort === "goal") {
      out.sort((a, b) => a.goalTitle.localeCompare(b.goalTitle));
    } else if (sort === "title") {
      out.sort((a, b) =>
        (a.milestones[0]?.title ?? "").localeCompare(
          b.milestones[0]?.title ?? "",
        ),
      );
    } else {
      out.sort((a, b) => {
        const da = a.goalDeadline ?? "9999-12-31";
        const db = b.goalDeadline ?? "9999-12-31";
        return da.localeCompare(db);
      });
    }
    return out;
  }, [data, search, sort]);

  if (isLoading && !data) return <Spinner label="Loading milestones…" />;
  if (error) return <ErrorBox error={error} onRetry={() => void refetch()} />;
  if (!data) return null;

  const s = data.summary;
  const isEmpty = data.milestones.length === 0;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Milestones"
        subtitle="Every step of every goal in one place — tick them off as you go"
        actions={
          <>
            <input
              className="input w-44"
              placeholder="Search milestones…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              aria-label="Search milestones"
            />
            <Select
              value={status}
              onChange={(e) => setStatus(e.target.value)}
              aria-label="Filter by status"
              className="w-40"
            >
              {STATUS_FILTERS.map((f) => (
                <option key={f.value} value={f.value}>
                  {f.label}
                </option>
              ))}
            </Select>
            <Select
              value={sort}
              onChange={(e) => setSort(e.target.value)}
              aria-label="Sort milestones"
              className="w-36"
            >
              {SORT_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </Select>
            <label
              className="flex cursor-pointer select-none items-center gap-1.5 text-xs"
              style={{ color: "var(--muted)" }}
            >
              <input
                type="checkbox"
                checked={includeArchived}
                onChange={(e) => setIncludeArchived(e.target.checked)}
              />
              Archived goals
            </label>
          </>
        }
      />

      {/* Summary */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-6">
        <StatTile label="Milestones" value={s.total} />
        <StatTile label="Open" value={s.open} />
        <StatTile
          label="Completed"
          value={s.completed}
          tone="var(--success)"
        />
        <StatTile label="Overdue" value={s.overdue} tone="var(--danger)" />
        <StatTile
          label="Due in 7 days"
          value={s.due_soon}
          tone="var(--warning)"
        />
        <StatTile label="Goals with steps" value={s.goals} />
      </div>

      <SectionTitle>
        {groups.length} goal{groups.length === 1 ? "" : "s"}
        {search.trim() ? ` matching “${search.trim()}”` : ""}
      </SectionTitle>

      {isEmpty ? (
        <EmptyState
          icon="◇"
          title="No milestones yet"
          hint="Open a goal and add its first milestone — they will show up here grouped by goal."
          action={
            <Link href="/goals" className="btn btn-sm">
              Go to goals
            </Link>
          }
        />
      ) : groups.length === 0 ? (
        <EmptyState
          icon="⌕"
          title="Nothing matches"
          hint="Try a different search or switch the status filter back to “All milestones”."
        />
      ) : (
        <div className="grid items-start gap-3 lg:grid-cols-2">
          {groups.map((g) => (
            <GoalGroup
              key={g.goalId}
              goalTitle={g.goalTitle}
              goalStatus={g.goalStatus}
              goalStatusLabel={g.goalStatusLabel}
              goalDeadline={g.goalDeadline}
              milestones={g.milestones}
            />
          ))}
        </div>
      )}
    </div>
  );
}
