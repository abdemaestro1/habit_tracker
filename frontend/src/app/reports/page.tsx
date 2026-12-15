"use client";

import { useState } from "react";
import Link from "next/link";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  CHART_TOOLTIP,
  Card,
  ErrorBox,
  PageHeader,
  SectionTitle,
  Select,
  Spinner,
  fmtDate,
  fmtNum,
  fmtPct,
} from "@/components/ui";
import { api } from "@/lib/api";
import { useInsights, useReport } from "@/lib/queries";
import { PERIOD_PRESETS } from "@/lib/types";
import type { ReportPayload } from "@/lib/types";

// ---------------------------------------------------------------------------
// Export buttons (plain links — the backend streams the file)
// ---------------------------------------------------------------------------
function ExportRow({ period }: { period: string }) {
  const csv = api.url("/reports/export.csv", { period });
  const json = api.url("/api/backup");
  return (
    <div className="flex flex-wrap items-center gap-2">
      <a href={csv} className="btn btn-ghost btn-sm" download>
        ⬇ CSV export
      </a>
      <a href={json} className="btn btn-ghost btn-sm" download>
        ⬇ Full JSON backup
      </a>
      <span className="text-[0.72rem]" style={{ color: "var(--faint)" }}>
        CSV covers the selected period (UTF-8 BOM, opens in Excel); the JSON
        backup always contains everything.
      </span>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Delta badge
// ---------------------------------------------------------------------------
function Delta({ value, invert = false }: { value: number | null | undefined; invert?: boolean }) {
  if (value === null || value === undefined || value === 0) {
    return <span className="text-[0.7rem]" style={{ color: "var(--faint)" }}>–</span>;
  }
  const positive = invert ? value < 0 : value > 0;
  const color = positive ? "var(--success)" : "var(--danger)";
  return (
    <span className="text-[0.7rem] font-bold" style={{ color }}>
      {value > 0 ? "▲" : "▼"} {Math.abs(value)}
    </span>
  );
}

// ---------------------------------------------------------------------------
// Reports page
// ---------------------------------------------------------------------------
export default function ReportsPage() {
  const [period, setPeriod] = useState("last_30_days");
  const { data, isLoading, error, refetch } = useReport(period);
  const { data: insights } = useInsights(period);

  if (isLoading && !data) return <Spinner label="Building report…" />;
  if (error) return <ErrorBox error={error} onRetry={() => void refetch()} />;
  if (!data) return null;

  const r: ReportPayload = data;
  const t = r.totals;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Reports"
        subtitle={r.period.display}
        actions={
          <Select
            value={period}
            onChange={(e) => setPeriod(e.target.value)}
            aria-label="Report period"
            className="w-44"
          >
            {PERIOD_PRESETS.map((p) => (
              <option key={p.id} value={p.id}>
                {p.label}
              </option>
            ))}
          </Select>
        }
      />

      {/* ---- Export ---- */}
      <Card>
        <SectionTitle>Export</SectionTitle>
        <ExportRow period={period} />
      </Card>

      {/* ---- Totals vs previous period ---- */}
      <Card>
        <SectionTitle right={<span className="text-[0.7rem]" style={{ color: "var(--faint)" }}>vs {r.previous_period.display}</span>}>
          Totals
        </SectionTitle>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          {[
            { label: "Completion", value: fmtPct(t.completion_rate), delta: r.deltas.completion_rate, suffix: "%" },
            { label: "Completed", value: fmtNum(t.completed), delta: r.deltas.completed },
            { label: "Half done", value: fmtNum(t.half_done), delta: r.deltas.half_done },
            { label: "Scheduled", value: fmtNum(t.scheduled), delta: r.deltas.scheduled },
            { label: "Skipped", value: fmtNum(t.skipped), delta: r.deltas.skipped, invert: true },
            { label: "Not recorded", value: fmtNum(t.not_recorded), delta: r.deltas.not_recorded, invert: true },
            { label: "Active days", value: fmtNum(t.active_days ?? 0), delta: r.deltas.active_days },
            { label: "Minutes", value: fmtNum(t.duration_minutes), delta: r.deltas.duration_minutes },
          ].map((m) => (
            <div key={m.label} className="rounded-lg border p-3" style={{ borderColor: "var(--line)", background: "var(--surface-2)" }}>
              <div className="text-[0.68rem] font-semibold uppercase tracking-wide" style={{ color: "var(--muted)" }}>
                {m.label}
              </div>
              <div className="mt-1 flex items-baseline gap-1.5">
                <span className="text-lg font-bold">{m.value}</span>
                <Delta value={m.delta} invert={m.invert} />
              </div>
            </div>
          ))}
        </div>
      </Card>

      <div className="grid gap-5 xl:grid-cols-3">
        {/* ---- Per-habit distribution ---- */}
        <Card className="xl:col-span-2">
          <SectionTitle right={<span className="text-[0.7rem]" style={{ color: "var(--faint)" }}>completed vs half vs missed</span>}>
            Habit distribution
          </SectionTitle>
          {r.charts.distribution.length === 0 ? (
            <p className="py-6 text-center text-sm" style={{ color: "var(--muted)" }}>
              No habits scheduled in this period.
            </p>
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={r.charts.distribution} layout="vertical" margin={{ top: 4, right: 8, left: 40, bottom: 0 }}>
                  <CartesianGrid stroke="var(--line)" horizontal={false} />
                  <XAxis type="number" tick={{ fontSize: 10, fill: "var(--faint)" }} tickLine={false} axisLine={{ stroke: "var(--line)" }} />
                  <YAxis type="category" dataKey="name" tick={{ fontSize: 10, fill: "var(--faint)" }} tickLine={false} axisLine={false} width={110} />
                  <Tooltip
                    cursor={{ fill: "var(--surface-2)" }}
                    contentStyle={CHART_TOOLTIP}
                  />
                  <Bar dataKey="completed" stackId="a" fill="var(--success)" name="Completed" />
                  <Bar dataKey="half_done" stackId="a" fill="var(--info)" name="Half done" />
                  <Bar dataKey="not_completed" stackId="a" fill="var(--danger)" name="Missed" />
                  <Bar dataKey="skipped" stackId="a" fill="var(--warning)" name="Skipped" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>

        {/* ---- Weekday ranking ---- */}
        <Card>
          <SectionTitle>By weekday</SectionTitle>
          {r.most_active_weekdays.length === 0 ? (
            <p className="py-6 text-sm" style={{ color: "var(--muted)" }}>
              No confirmed decisions in this period.
            </p>
          ) : (
            <ul className="space-y-2">
              {r.weekdays.map((w) => (
                <li key={w.name} className="flex items-center gap-2 text-xs">
                  <span className="w-10 shrink-0 font-semibold">{w.name}</span>
                  <div className="h-2 flex-1 overflow-hidden rounded-full" style={{ background: "var(--surface-3)" }}>
                    <div
                      className="h-full rounded-full"
                      style={{
                        width: `${w.rate ?? 0}%`,
                        background: (w.rate ?? 0) >= 70 ? "var(--success)" : (w.rate ?? 0) >= 40 ? "var(--warning)" : "var(--danger)",
                      }}
                    />
                  </div>
                  <span className="w-10 shrink-0 text-right font-bold">{fmtPct(w.rate)}</span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      {/* ---- Best / lowest ---- */}
      <div className="grid gap-5 md:grid-cols-2">
        <Card>
          <SectionTitle>Strongest habits</SectionTitle>
          {r.best_habits.length === 0 ? (
            <p className="py-3 text-sm" style={{ color: "var(--muted)" }}>No data in this period.</p>
          ) : (
            <ul className="space-y-1.5">
              {r.best_habits.map((h, i) => (
                // Habit names are not unique in the DB — index keeps the key stable.
                <li key={`${h.name}-${i}`} className="flex items-center gap-2 rounded-lg px-2.5 py-2 text-xs" style={{ background: "var(--success-soft)" }}>
                  <span className="truncate font-medium">{h.name}</span>
                  <span className="ml-auto font-bold" style={{ color: "var(--success)" }}>
                    {fmtPct(h.completion_rate as number | null)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card>
          <SectionTitle>Needs attention</SectionTitle>
          {r.lowest_habits.length === 0 ? (
            <p className="py-3 text-sm" style={{ color: "var(--muted)" }}>
              Nothing to flag — no habit has recorded misses yet.
            </p>
          ) : (
            <ul className="space-y-1.5">
              {r.lowest_habits.map((h, i) => (
                <li key={`${h.name}-${i}`} className="flex items-center gap-2 rounded-lg px-2.5 py-2 text-xs" style={{ background: "var(--danger-soft)" }}>
                  <span className="truncate font-medium">{h.name}</span>
                  <span className="ml-auto font-bold" style={{ color: "var(--danger)" }}>
                    {fmtPct(h.completion_rate as number | null)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      {/* ---- Trends (deterministic observations) ---- */}
      <Card>
        <SectionTitle right={<Link href="/insights" className="text-[0.72rem] font-semibold" style={{ color: "var(--brand)" }}>All insights →</Link>}>
          Observations
        </SectionTitle>
        {r.trends.length === 0 && (!insights || insights.insights.length === 0) ? (
          <p className="py-3 text-sm" style={{ color: "var(--muted)" }}>
            Not enough data yet — observations appear once decisions are recorded.
          </p>
        ) : (
          <ul className="space-y-2">
            {r.trends.map((tr, i) => (
              <li key={`t${i}`} className="rounded-lg border px-3 py-2 text-xs" style={{ borderColor: "var(--line)", background: "var(--surface-2)" }}>
                {typeof tr === "string" ? tr : tr.text}
              </li>
            ))}
            {(insights?.insights ?? []).slice(0, 5).map((ins, i) => (
              // Several insights routinely share a `kind` (the backend emits
              // one per observation), so `kind` alone is not a unique key.
              <li key={`${ins.kind}-${i}`} className="rounded-lg border px-3 py-2 text-xs" style={{ borderColor: "var(--line)", background: "var(--surface-2)" }}>
                <b style={{ color: ins.severity === "warning" ? "var(--warning)" : ins.severity === "error" ? "var(--danger)" : "var(--brand)" }}>
                  {ins.kind.replace(/_/g, " ")}
                </b>{" "}
                — {ins.text}
              </li>
            ))}
          </ul>
        )}
      </Card>

      <p className="text-center text-[0.7rem]" style={{ color: "var(--faint)" }}>
        Report generated {fmtDate(r.generated_at)} · half-done entries count as
        recorded decisions but never as completions; skipped days are excluded
        from the denominator and unrecorded days are never counted as failures.
      </p>
    </div>
  );
}
