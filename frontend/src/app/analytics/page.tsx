"use client";

import { useState } from "react";
import {
  Area,
  AreaChart,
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
  Select,
  Spinner,
  fmtNum,
  fmtPct,
} from "@/components/ui";
import { useStats } from "@/lib/queries";
import { PERIOD_PRESETS } from "@/lib/types";
import type { AnalyticsPayload } from "@/lib/types";

function Delta({ value, invert = false }: { value: number | null | undefined; invert?: boolean }) {
  if (value === null || value === undefined || value === 0) {
    return <span style={{ color: "var(--faint)" }}>–</span>;
  }
  const positive = invert ? value < 0 : value > 0;
  return (
    <span className="text-[0.7rem] font-bold" style={{ color: positive ? "var(--success)" : "var(--danger)" }}>
      {value > 0 ? "▲" : "▼"} {Math.abs(Number(value.toFixed(2)))}
    </span>
  );
}

export default function AnalyticsPage() {
  const [period, setPeriod] = useState("last_30_days");
  const [habitId, setHabitId] = useState(0);
  const { data, isLoading, error, refetch } = useStats(period);

  if (isLoading && !data) return <Spinner label="Loading analytics…" />;
  if (error) return <ErrorBox error={error} onRetry={() => void refetch()} />;
  if (!data) return null;

  const a: AnalyticsPayload = data;
  const t = a.totals;
  const trend = a.charts.trend;

  const selected = habitId > 0 ? a.habits.find((h) => h.habit_id === habitId) : undefined;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Analytics"
        subtitle={a.period.display}
        actions={
          <>
            <Select value={period} onChange={(e) => setPeriod(e.target.value)} aria-label="Period" className="w-40">
              {PERIOD_PRESETS.map((p) => (
                <option key={p.id} value={p.id}>{p.label}</option>
              ))}
            </Select>
            <Select value={habitId} onChange={(e) => setHabitId(Number(e.target.value))} aria-label="Habit" className="w-44">
              <option value={0}>All habits</option>
              {a.habits.map((h) => (
                <option key={h.habit_id} value={h.habit_id}>{h.habit.name}</option>
              ))}
            </Select>
          </>
        }
      />

      {/* ---- Headline numbers ---- */}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-7">
        {[
          { label: "Completion", value: fmtPct(t.completion_rate), delta: a.deltas.completion_rate, hint: "half-done counts against" },
          { label: "Completed", value: fmtNum(t.completed), delta: a.deltas.completed },
          { label: "Half done", value: fmtNum(t.half_done), delta: a.deltas.half_done, hint: "recorded, not completed" },
          { label: "Missed", value: fmtNum(t.not_completed), delta: a.deltas.not_completed, invert: true },
          { label: "Skipped", value: fmtNum(t.skipped), delta: a.deltas.skipped },
          { label: "Unrecorded", value: fmtNum(t.not_recorded), delta: a.deltas.not_recorded, invert: true, hint: "never auto-failed" },
          { label: "Active days", value: fmtNum(t.active_days), delta: a.deltas.active_days },
        ].map((m) => (
          <div key={m.label} className="card p-4">
            <div className="text-[0.7rem] font-semibold uppercase tracking-wide" style={{ color: "var(--muted)" }}>
              {m.label}
            </div>
            <div className="mt-1 flex items-baseline gap-1.5">
              <span className="text-xl font-bold">{m.value}</span>
              <Delta value={m.delta} invert={m.invert} />
            </div>
            {m.hint && (
              <div className="mt-0.5 text-[0.65rem]" style={{ color: "var(--faint)" }}>{m.hint}</div>
            )}
          </div>
        ))}
      </div>

      {/* ---- Trend ---- */}
      <Card>
        <SectionTitle right={<span className="text-[0.7rem]" style={{ color: "var(--faint)" }}>{a.period.start} → {a.period.end}</span>}>
          Completion trend
        </SectionTitle>
        {trend.length === 0 ? (
          <p className="py-6 text-center text-sm" style={{ color: "var(--muted)" }}>No data in this period.</p>
        ) : (
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={trend} margin={{ top: 4, right: 8, left: -18, bottom: 0 }}>
                <defs>
                  <linearGradient id="trendFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="var(--brand)" stopOpacity={0.32} />
                    <stop offset="100%" stopColor="var(--brand)" stopOpacity={0.02} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
                <XAxis dataKey="label" tick={{ fontSize: 10, fill: "var(--chart-axis)" }} tickLine={false} axisLine={{ stroke: "var(--line)" }} interval={Math.max(0, Math.floor(trend.length / 8))} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 10, fill: "var(--chart-axis)" }} tickLine={false} axisLine={false} width={40} tickFormatter={(v) => `${v}%`} />
                <Tooltip
                  cursor={{ stroke: "var(--line-strong)" }}
                  contentStyle={CHART_TOOLTIP}
                  formatter={(value, _n, p) => [
                    `${Number(value ?? 0)}% (${p.payload.completed}/${p.payload.scheduled})`,
                    "Completion",
                  ]}
                  labelFormatter={(_l, p) => p?.[0]?.payload?.date ?? ""}
                />
                <Area
                  type="monotone"
                  dataKey="rate"
                  stroke="var(--brand)"
                  strokeWidth={2.5}
                  fill="url(#trendFill)"
                  dot={false}
                  activeDot={{ r: 4, strokeWidth: 2, stroke: "var(--surface)" }}
                  connectNulls
                  name="Completion"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        )}
      </Card>

      <div className="grid gap-5 xl:grid-cols-2">
        {/* ---- Per-habit table ---- */}
        <Card>
          <SectionTitle>Per-habit breakdown</SectionTitle>
          {a.habits.length === 0 ? (
            <EmptyState icon="📊" title="No active habits" hint="Create a habit to see its statistics." />
          ) : (
            <div className="overflow-x-auto">
              <table className="data-table w-full text-xs">
                <thead>
                  <tr style={{ color: "var(--muted)" }}>
                    <th className="pb-2 text-left font-semibold">Habit</th>
                    <th className="pb-2 text-right font-semibold">Done</th>
                    <th className="pb-2 text-right font-semibold">Half</th>
                    <th className="pb-2 text-right font-semibold">Missed</th>
                    <th className="pb-2 text-right font-semibold">Skipped</th>
                    <th className="pb-2 text-right font-semibold">Unrec.</th>
                    <th className="pb-2 text-right font-semibold">Rate</th>
                    <th className="pb-2 text-right font-semibold">Streak</th>
                  </tr>
                </thead>
                <tbody>
                  {a.habits.map((h) => (
                    <tr
                      key={h.habit_id}
                      className="border-t"
                      style={{
                        borderColor: "var(--line)",
                        background: habitId === h.habit_id ? "var(--brand-soft)" : "transparent",
                        cursor: "pointer",
                      }}
                      onClick={() => setHabitId(habitId === h.habit_id ? 0 : h.habit_id)}
                    >
                      <td className="py-2 font-medium">
                        {h.habit.name}
                        {h.habit.category && (
                          <span className="chip ml-1.5" style={{ background: "var(--surface-3)", color: "var(--muted)" }}>
                            {h.habit.category}
                          </span>
                        )}
                      </td>
                      <td className="py-2 text-right font-bold" style={{ color: "var(--success)" }}>{h.completed}</td>
                      <td
                        className="py-2 text-right"
                        style={{ color: h.half_done > 0 ? "var(--info)" : "var(--faint)" }}
                      >
                        {h.half_done}
                      </td>
                      <td className="py-2 text-right" style={{ color: h.not_completed > 0 ? "var(--danger)" : "var(--faint)" }}>
                        {h.not_completed}
                      </td>
                      <td className="py-2 text-right" style={{ color: "var(--muted)" }}>{h.skipped}</td>
                      <td className="py-2 text-right" style={{ color: "var(--muted)" }}>{h.not_recorded}</td>
                      <td className="py-2 text-right font-bold">{fmtPct(h.completion_rate)}</td>
                      <td className="py-2 text-right" style={{ color: h.streak_current > 0 ? "var(--success)" : "var(--muted)" }}>
                        {h.streak_current}
                        <span style={{ color: "var(--faint)" }}>/{h.streak_longest}</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        {/* ---- Weekly / monthly comparison ---- */}
        <Card>
          <SectionTitle right={<span className="text-[0.7rem]" style={{ color: "var(--faint)" }}>completion by week</span>}>
            Weekly comparison
          </SectionTitle>
          {a.weekly.length === 0 ? (
            <p className="py-6 text-center text-sm" style={{ color: "var(--muted)" }}>No weeks in range.</p>
          ) : (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={a.weekly.map((w) => ({ name: w.label, rate: w.rate, completed: w.completed, scheduled: w.scheduled }))} margin={{ top: 4, right: 4, left: -18, bottom: 0 }}>
                  <CartesianGrid stroke="var(--line)" vertical={false} />
                  <XAxis dataKey="name" tick={{ fontSize: 9, fill: "var(--faint)" }} tickLine={false} axisLine={{ stroke: "var(--line)" }} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 10, fill: "var(--faint)" }} tickLine={false} axisLine={false} width={40} tickFormatter={(v) => `${v}%`} />
                  <Tooltip
                    cursor={{ fill: "var(--surface-2)" }}
                    contentStyle={CHART_TOOLTIP}
                    formatter={(value, _n, p) => [`${Number(value ?? 0)}% (${p.payload.completed}/${p.payload.scheduled})`, "Completion"]}
                  />
                  <Bar dataKey="rate" radius={[3, 3, 0, 0]} maxBarSize={28}>
                    {a.weekly.map((w, i) => (
                      <Cell key={i} fill={(w.rate ?? 0) >= 70 ? "var(--success)" : (w.rate ?? 0) >= 40 ? "var(--warning)" : "var(--danger)"} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>
      </div>

      {/* ---- Focused habit detail ---- */}
      {selected && (
        <Card>
          <SectionTitle right={<button className="btn btn-ghost btn-sm" onClick={() => setHabitId(0)}>Clear focus</button>}>
            Focus: {selected.habit.name}
          </SectionTitle>
          <div className="grid gap-4 md:grid-cols-3">
            <div>
              <div className="mb-1 flex justify-between text-[0.72rem]">
                <span style={{ color: "var(--muted)" }}>Completion rate</span>
                <span className="font-bold">{fmtPct(selected.completion_rate)}</span>
              </div>
              <ProgressBar value={selected.completion_rate ?? 0} tone="success" />
              <div className="mt-2 text-[0.7rem]" style={{ color: "var(--faint)" }}>
                Coverage {fmtPct(selected.coverage)} · current streak {selected.streak_current} · best {selected.streak_longest}
              </div>
            </div>
            <div className="text-xs" style={{ color: "var(--muted)" }}>
              <div className="mb-1 font-semibold">Daily activity</div>
              <div className="flex flex-wrap gap-1">
                {selected.daily.slice(-60).map((d) => (
                  <span
                    key={d.date}
                    title={`${d.date}: ${d.status}`}
                    className="size-[9px] rounded-[2px]"
                    style={{
                      background:
                        d.status === "completed"
                          ? "var(--success)"
                          : d.status === "half_done"
                            ? "var(--info)"
                            : d.status === "not_completed"
                              ? "var(--danger)"
                              : d.status === "skipped"
                                ? "var(--warning)"
                                : "var(--surface-3)",
                      outline: "1px solid var(--line)",
                      outlineOffset: "-1px",
                    }}
                  />
                ))}
              </div>
              <div className="mt-1.5 text-[0.65rem]" style={{ color: "var(--faint)" }}>
                last {Math.min(60, selected.daily.length)} days · green = done, blue = half, red = missed, amber = skipped, grey = unrecorded
              </div>
            </div>
            <div className="text-xs" style={{ color: "var(--muted)" }}>
              <div className="mb-1 font-semibold">Totals in period</div>
              <ul className="space-y-0.5">
                <li>Scheduled: <b>{selected.scheduled}</b></li>
                <li>Completed: <b style={{ color: "var(--success)" }}>{selected.completed}</b></li>
                <li>Half done: <b style={{ color: "var(--info)" }}>{selected.half_done}</b></li>
                <li>Not completed: <b style={{ color: "var(--danger)" }}>{selected.not_completed}</b></li>
                <li>Skipped: <b>{selected.skipped}</b></li>
                <li>Not recorded: <b>{selected.not_recorded}</b></li>
                {selected.duration_minutes > 0 && <li>Time: <b>{fmtNum(selected.duration_minutes)} min</b></li>}
              </ul>
            </div>
          </div>
        </Card>
      )}

      {/* ---- Time investment ---- */}
      {a.time_investment.length > 0 && (
        <Card>
          <SectionTitle>Time investment</SectionTitle>
          <ul className="space-y-2">
            {a.time_investment.map((inv) => (
              <li key={inv.name} className="flex items-center gap-3 text-xs">
                <span className="w-40 shrink-0 truncate font-medium">{inv.name}</span>
                <div className="h-2 flex-1 overflow-hidden rounded-full" style={{ background: "var(--surface-3)" }}>
                  <div
                    className="h-full rounded-full transition-[width] duration-500"
                    style={{
                      width: `${(inv.minutes / a.time_investment[0].minutes) * 100}%`,
                      background: "linear-gradient(90deg, var(--brand-strong), var(--brand))",
                    }}
                  />
                </div>
                <span className="w-28 shrink-0 text-right font-bold">{fmtNum(inv.minutes)} min</span>
                <span className="w-20 shrink-0 text-right" style={{ color: "var(--muted)" }}>
                  avg {inv.avg ?? "—"}
                </span>
              </li>
            ))}
          </ul>
        </Card>
      )}

      <p className="text-center text-[0.7rem]" style={{ color: "var(--faint)" }}>
        Unrecorded days are reported separately and never counted as failures;
        skipped days are excluded from the completion denominator.
      </p>
    </div>
  );
}
