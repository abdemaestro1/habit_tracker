"use client";

import Link from "next/link";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  CHART_TOOLTIP,
  Card,
  EmptyState,
  ErrorBox,
  PageHeader,
  ProgressBar,
  SectionTitle,
  Spinner,
  fmtDate,
  fmtNum,
  fmtPct,
  fmtTime,
} from "@/components/ui";
import { useDashboard } from "@/lib/queries";
import type { Dashboard as DashboardData, WeekDay } from "@/lib/types";

// ---------------------------------------------------------------------------
// Stat tile
// ---------------------------------------------------------------------------
function Stat({
  label,
  value,
  hint,
  tone,
}: {
  label: string;
  value: string;
  hint?: string;
  tone?: "success" | "warning" | "danger" | "brand";
}) {
  const color = tone
    ? `var(--${tone === "brand" ? "brand" : tone})`
    : "var(--foreground)";
  return (
    <div className="card p-4">
      <div className="text-[0.72rem] font-semibold uppercase tracking-wide" style={{ color: "var(--muted)" }}>
        {label}
      </div>
      <div className="mt-1.5 text-2xl font-bold tracking-tight" style={{ color }}>
        {value}
      </div>
      {hint && (
        <div className="mt-0.5 text-[0.72rem]" style={{ color: "var(--faint)" }}>
          {hint}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Heatmap
// ---------------------------------------------------------------------------
function Heatmap({ days }: { days: { date: string; rate: number | null }[] }) {
  if (days.length === 0) return null;

  // Group into weeks (columns) aligned to Monday.
  const byDate = new Map(days.map((d) => [d.date, d]));
  const first = new Date(`${days[0].date}T00:00:00`);
  const last = new Date(`${days[days.length - 1].date}T00:00:00`);

  const weeks: (string | null)[][] = [];
  // Walk back to the Monday of the first week.
  const cursor = new Date(first);
  cursor.setDate(cursor.getDate() - ((cursor.getDay() + 6) % 7));

  while (cursor <= last) {
    const col: (string | null)[] = [];
    for (let i = 0; i < 7; i++) {
      const key = cursor.toISOString().slice(0, 10);
      col.push(byDate.has(key) ? key : null);
      cursor.setDate(cursor.getDate() + 1);
    }
    weeks.push(col);
    if (weeks.length > 60) break;
  }

  const colorFor = (rate: number | null) => {
    if (rate === null) return "var(--heat-0)"; // no scheduled data
    if (rate === 0) return "var(--heat-miss)"; // scheduled, nothing completed
    if (rate >= 90) return "var(--heat-4)";
    if (rate >= 70) return "var(--heat-3)";
    if (rate >= 40) return "var(--heat-2)";
    return "var(--heat-1)";
  };

  const LEGEND: { c: string; t: string }[] = [
    { c: "var(--heat-0)", t: "No data" },
    { c: "var(--heat-miss)", t: "0% completed" },
    { c: "var(--heat-1)", t: "1–39%" },
    { c: "var(--heat-2)", t: "40–69%" },
    { c: "var(--heat-3)", t: "70–89%" },
    { c: "var(--heat-4)", t: "90–100%" },
  ];

  return (
    <div className="overflow-x-auto pb-1">
      <div className="flex gap-[3px]" style={{ minWidth: weeks.length * 13 }}>
        {weeks.map((col, wi) => (
          <div key={wi} className="flex flex-col gap-[3px]">
            {col.map((key, di) => {
              const day = key ? byDate.get(key) : undefined;
              return (
                <div
                  key={di}
                  title={
                    key
                      ? `${fmtDate(key)} — ${day?.rate === null ? "no data" : `${fmtNum(day?.rate, 0)}%`}`
                      : ""
                  }
                  className="size-[10px] rounded-[2px]"
                  style={{
                    background: key && day ? colorFor(day.rate) : "transparent",
                    outline: key ? "1px solid var(--line)" : "none",
                    outlineOffset: "-1px",
                  }}
                />
              );
            })}
          </div>
        ))}
      </div>
      <div className="mt-2.5 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-[0.65rem]" style={{ color: "var(--faint)" }}>
        <span className="font-semibold uppercase tracking-wide">Less</span>
        {LEGEND.map((l) => (
          <span key={l.t} className="flex items-center gap-1.5" title={l.t}>
            <span
              className="size-[10px] rounded-[2px]"
              style={{ background: l.c, outline: "1px solid var(--line)", outlineOffset: "-1px" }}
            />
            {l.t}
          </span>
        ))}
        <span className="font-semibold uppercase tracking-wide">More</span>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Week strip
// ---------------------------------------------------------------------------
function WeekStrip({ week }: { week: WeekDay[] }) {
  return (
    <div className="grid grid-cols-7 gap-1.5">
      {week.map((d) => {
        const pct = d.rate ?? 0;
        const tone =
          d.scheduled === 0
            ? "var(--surface-3)"
            : pct >= 80
              ? "var(--success)"
              : pct >= 40
                ? "var(--warning)"
                : d.recorded === 0
                  ? "var(--surface-3)"
                  : "var(--danger)";
        return (
          <div
            key={d.date}
            className="rounded-lg border px-1.5 py-2 text-center"
            style={{ borderColor: "var(--line)", background: "var(--surface-2)" }}
            title={`${fmtDate(d.date)}: ${d.completed}/${d.scheduled} completed`}
          >
            <div className="text-[0.65rem] font-semibold uppercase" style={{ color: "var(--faint)" }}>
              {d.label}
            </div>
            <div className="text-sm font-bold" style={{ color: d.scheduled === 0 ? "var(--faint)" : "var(--foreground)" }}>
              {d.scheduled === 0 ? "–" : `${d.completed}/${d.scheduled}`}
            </div>
            <div className="mt-1.5 h-1 overflow-hidden rounded-full" style={{ background: "var(--surface-3)" }}>
              <div className="h-full rounded-full" style={{ width: `${d.scheduled === 0 ? 0 : pct}%`, background: tone }} />
            </div>
          </div>
        );
      })}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Dashboard
// ---------------------------------------------------------------------------
export default function DashboardPage() {
  const { data, isLoading, error, refetch } = useDashboard();

  if (isLoading) return <Spinner label="Loading dashboard…" />;
  if (error) return <ErrorBox error={error} onRetry={() => void refetch()} />;
  if (!data) return null;

  const d: DashboardData = data;

  // First-run empty state (no habits yet).
  if (!d.has_habits) {
    return (
      <>
        <PageHeader title="Dashboard" subtitle={d.today_label ? `Today · ${d.today_label}` : undefined} />
        <EmptyState
          icon="🌱"
          title="Welcome to ActionLog"
          hint="Create your first habit to start tracking. You can also load sample data from Settings to explore the app."
          action={
            <div className="flex gap-2">
              <Link href="/habits" className="btn btn-primary">
                Create a habit
              </Link>
              <Link href="/settings" className="btn btn-ghost">
                Load sample data
              </Link>
            </div>
          }
        />
      </>
    );
  }

  const s = d.stats;
  const goals = d.goals;

  const trendData = d.trend.map((t) => ({
    ...t,
    day: t.label ?? t.date.slice(8),
  }));

  return (
    <div className="space-y-5">
      <PageHeader
        title="Dashboard"
        subtitle={d.today_label ? `Today · ${d.today_label}` : undefined}
        actions={
          <Link href="/tracker" className="btn btn-primary">
            Open tracker
          </Link>
        }
      />

      {/* ---- Today + all-time stats ---- */}
      {s && (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
          <Stat
            label="Today"
            value={`${s.today_completed}/${s.today_scheduled}`}
            hint={
              s.today_remaining > 0
                ? `${s.today_remaining} remaining${s.today_half > 0 ? ` · ${s.today_half} half done` : ""}`
                : "all done"
            }
            tone={s.today_scheduled > 0 && s.today_completed === s.today_scheduled ? "success" : "brand"}
          />
          <Stat label="Completion" value={fmtPct(s.completion_rate)} hint="all-time, scheduled days" />
          <Stat label="Coverage" value={fmtPct(s.coverage)} hint="days with any record" />
          <Stat
            label="Current streak"
            value={fmtNum(s.streak_current)}
            hint={`best ${fmtNum(s.streak_longest)}`}
            tone={s.streak_current > 0 ? "success" : undefined}
          />
          <Stat label="Total completed" value={fmtNum(s.total_completed)} hint={`of ${fmtNum(s.total_scheduled)} scheduled`} />
          <Stat
            label="Unrecorded"
            value={fmtNum(s.total_not_recorded)}
            hint="never counted as failures"
            tone={s.total_not_recorded > 0 ? "warning" : undefined}
          />
        </div>
      )}

      <div className="grid gap-5 xl:grid-cols-3">
        {/* ---- 30-day trend ---- */}
        <Card className="xl:col-span-2">
          <SectionTitle right={<span className="text-[0.7rem]" style={{ color: "var(--faint)" }}>last 30 days</span>}>
            Completion trend
          </SectionTitle>
          {trendData.length === 0 ? (
            <p className="py-6 text-center text-sm" style={{ color: "var(--muted)" }}>
              No activity in the last 30 days yet.
            </p>
          ) : (
            <div className="h-52">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={trendData} margin={{ top: 4, right: 4, left: -18, bottom: 0 }}>
                  <CartesianGrid stroke="var(--line)" vertical={false} />
                  <XAxis
                    dataKey="day"
                    tick={{ fontSize: 10, fill: "var(--faint)" }}
                    tickLine={false}
                    axisLine={{ stroke: "var(--line)" }}
                    interval={4}
                  />
                  <YAxis
                    domain={[0, 100]}
                    tick={{ fontSize: 10, fill: "var(--faint)" }}
                    tickLine={false}
                    axisLine={false}
                    width={40}
                    tickFormatter={(v) => `${v}%`}
                  />
                  <Tooltip
                    cursor={{ fill: "var(--surface-2)" }}
                    contentStyle={CHART_TOOLTIP}
                    formatter={(value, _name, p) => [
                      `${Number(value ?? 0)}% (${p.payload.completed}/${p.payload.scheduled})`,
                      "Completion",
                    ]}
                    labelFormatter={(_l, p) => fmtDate(p?.[0]?.payload?.date)}
                  />
                  <Bar dataKey="rate" radius={[3, 3, 0, 0]} maxBarSize={22}>
                    {trendData.map((t, i) => (
                      <Cell
                        key={i}
                        fill={
                          t.rate === null
                            ? "var(--surface-3)"
                            : t.rate >= 80
                              ? "var(--success)"
                              : t.rate >= 40
                                ? "var(--warning)"
                                : "var(--danger)"
                        }
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>

        {/* ---- This week ---- */}
        <Card>
          <SectionTitle>This week</SectionTitle>
          {d.week.length > 0 ? <WeekStrip week={d.week} /> : <p className="text-sm" style={{ color: "var(--muted)" }}>No data.</p>}
        </Card>
      </div>

      <div className="grid gap-5 xl:grid-cols-3">
        {/* ---- Goals ---- */}
        <Card>
          <SectionTitle right={<Link href="/goals" className="text-[0.72rem] font-semibold" style={{ color: "var(--brand)" }}>View all →</Link>}>
            Goals
          </SectionTitle>
          {goals.active === 0 && goals.completed === 0 ? (
            <p className="py-3 text-sm" style={{ color: "var(--muted)" }}>
              No goals yet.{" "}
              <Link href="/goals" style={{ color: "var(--brand)" }} className="font-semibold">
                Create one
              </Link>
              .
            </p>
          ) : (
            <div className="space-y-3">
              <div className="grid grid-cols-3 gap-2 text-center">
                <div className="rounded-lg py-2" style={{ background: "var(--surface-2)" }}>
                  <div className="text-lg font-bold">{goals.active}</div>
                  <div className="text-[0.65rem]" style={{ color: "var(--muted)" }}>Active</div>
                </div>
                <div className="rounded-lg py-2" style={{ background: "var(--success-soft)" }}>
                  <div className="text-lg font-bold" style={{ color: "var(--success)" }}>{goals.completed}</div>
                  <div className="text-[0.65rem]" style={{ color: "var(--muted)" }}>Done</div>
                </div>
                <div className="rounded-lg py-2" style={{ background: goals.overdue > 0 ? "var(--danger-soft)" : "var(--surface-2)" }}>
                  <div className="text-lg font-bold" style={{ color: goals.overdue > 0 ? "var(--danger)" : "var(--foreground)" }}>
                    {goals.overdue}
                  </div>
                  <div className="text-[0.65rem]" style={{ color: "var(--muted)" }}>Overdue</div>
                </div>
              </div>

              {goals.avg_progress !== null && (
                <div>
                  <div className="mb-1 flex justify-between text-[0.72rem]">
                    <span style={{ color: "var(--muted)" }}>Average progress</span>
                    <span className="font-semibold">{fmtPct(goals.avg_progress)}</span>
                  </div>
                  <ProgressBar value={goals.avg_progress} />
                </div>
              )}

              {goals.upcoming_deadlines.slice(0, 4).map((g) => (
                <div key={g.id} className="flex items-center gap-2 text-xs">
                  <span
                    className="chip"
                    style={{
                      background: g.days_left < 0 ? "var(--danger-soft)" : g.days_left <= 3 ? "var(--warning-soft)" : "var(--surface-2)",
                      color: g.days_left < 0 ? "var(--danger)" : g.days_left <= 3 ? "var(--warning)" : "var(--muted)",
                    }}
                  >
                    {g.days_left < 0 ? `${-g.days_left}d late` : `${g.days_left}d`}
                  </span>
                  <span className="truncate font-medium">{g.title}</span>
                  <span className="ml-auto font-semibold">{fmtPct(g.progress)}</span>
                </div>
              ))}
            </div>
          )}
        </Card>

        {/* ---- Upcoming ---- */}
        <Card>
          <SectionTitle right={<Link href="/notifications" className="text-[0.72rem] font-semibold" style={{ color: "var(--brand)" }}>All →</Link>}>
            Upcoming
          </SectionTitle>
          <div className="space-y-2">
            {d.due_today.length > 0 && (
              <div className="text-[0.7rem] font-bold uppercase" style={{ color: "var(--warning)" }}>
                Due today
              </div>
            )}
            {d.due_today.slice(0, 3).map((u, i) => (
              <div key={`t${i}`} className="flex items-center gap-2 rounded-lg px-2.5 py-2 text-xs" style={{ background: "var(--warning-soft)" }}>
                <span style={{ color: "var(--warning)" }}>⏰</span>
                <span className="truncate font-medium">{u.title}</span>
                <span className="ml-auto font-semibold" style={{ color: "var(--warning)" }}>{fmtTime(u.at)}</span>
              </div>
            ))}

            {d.deadlines.overdue.length > 0 && (
              <div className="pt-1 text-[0.7rem] font-bold uppercase" style={{ color: "var(--danger)" }}>
                Overdue
              </div>
            )}
            {d.deadlines.overdue.slice(0, 3).map((e, i) => (
              <div key={`o${i}`} className="flex items-center gap-2 rounded-lg px-2.5 py-2 text-xs" style={{ background: "var(--danger-soft)" }}>
                <span style={{ color: "var(--danger)" }}>!</span>
                <span className="truncate font-medium">{e.title}</span>
                <span className="ml-auto font-semibold" style={{ color: "var(--danger)" }}>
                  {-e.days_left}d
                </span>
              </div>
            ))}

            {d.deadlines.upcoming.slice(0, 3).map((e, i) => (
              <div key={`u${i}`} className="flex items-center gap-2 rounded-lg px-2.5 py-2 text-xs" style={{ background: "var(--surface-2)" }}>
                <span style={{ color: "var(--muted)" }}>◇</span>
                <span className="truncate font-medium">{e.title}</span>
                <span className="ml-auto" style={{ color: "var(--muted)" }}>
                  {e.days_left === 0 ? "today" : `${e.days_left}d`}
                </span>
              </div>
            ))}

            {d.upcoming.slice(0, 3).map((u, i) => (
              <div key={`r${i}`} className="flex items-center gap-2 px-2.5 py-1.5 text-xs">
                <span style={{ color: "var(--faint)" }}>🔔</span>
                <span className="truncate" style={{ color: "var(--muted)" }}>{u.title}</span>
                <span className="ml-auto" style={{ color: "var(--faint)" }}>{fmtDate(u.at)}</span>
              </div>
            ))}

            {d.due_today.length === 0 && d.deadlines.upcoming.length === 0 &&
              d.deadlines.overdue.length === 0 && d.upcoming.length === 0 && (
                <p className="py-3 text-sm" style={{ color: "var(--muted)" }}>
                  Nothing upcoming in the next 7 days.
                </p>
              )}
          </div>
        </Card>

        {/* ---- Recent activity ---- */}
        <Card>
          <SectionTitle>Recent activity</SectionTitle>
          {d.recent.length === 0 ? (
            <p className="py-3 text-sm" style={{ color: "var(--muted)" }}>
              No records yet.
            </p>
          ) : (
            <ul className="space-y-1.5">
              {d.recent.slice(0, 8).map((r, i) => (
                <li key={i} className="flex items-center gap-2 text-xs">
                  <span
                    className="size-1.5 shrink-0 rounded-full"
                    style={{
                      background:
                        r.status === "completed"
                          ? "var(--success)"
                          : r.status === "half_done"
                            ? "var(--info)"
                            : r.status === "not_completed"
                              ? "var(--danger)"
                              : "var(--warning)",
                    }}
                  />
                  <span className="truncate font-medium">{r.habit_name}</span>
                  <span className="ml-auto shrink-0" style={{ color: "var(--faint)" }}>
                    {r.date_label}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      {/* ---- Heatmap ---- */}
      {d.heatmap.length > 0 && (
        <Card>
          <SectionTitle right={<span className="text-[0.7rem]" style={{ color: "var(--faint)" }}>trailing {d.heatmap_weeks ?? 16} weeks</span>}>
            Consistency heatmap
          </SectionTitle>
          <Heatmap days={d.heatmap} />
        </Card>
      )}
    </div>
  );
}
