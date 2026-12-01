"use client";

import { useState } from "react";
import {
  Card,
  EmptyState,
  ErrorBox,
  PageHeader,
  SectionTitle,
  Select,
  Spinner,
  fmtDate,
} from "@/components/ui";
import { useInsights } from "@/lib/queries";
import { PERIOD_PRESETS } from "@/lib/types";
import type { Insight, InsightsPayload } from "@/lib/types";

const KIND_META: Record<string, { icon: string; label: string; color: string }> = {
  consistency: { icon: "🔥", label: "Consistency", color: "var(--brand)" },
  coverage: { icon: "📉", label: "Coverage", color: "var(--warning)" },
  weekday: { icon: "📅", label: "Weekdays", color: "var(--info)" },
  trend: { icon: "📈", label: "Trend", color: "var(--success)" },
  deadline: { icon: "⏰", label: "Deadlines", color: "var(--danger)" },
};

const SEVERITY_STYLE: Record<string, { bg: string; fg: string; label: string }> = {
  info: { bg: "var(--surface-2)", fg: "var(--muted)", label: "info" },
  warning: { bg: "var(--warning-soft)", fg: "var(--warning)", label: "warning" },
  error: { bg: "var(--danger-soft)", fg: "var(--danger)", label: "attention" },
};

function InsightCard({ insight }: { insight: Insight }) {
  const kind = KIND_META[insight.kind] ?? { icon: "•", label: insight.kind, color: "var(--muted)" };
  const sev = SEVERITY_STYLE[insight.severity] ?? SEVERITY_STYLE.info;
  const numbers = Object.entries(insight.numbers ?? {});

  return (
    <li
      className="rounded-xl border p-4"
      style={{ borderColor: "var(--line)", background: "var(--surface)" }}
    >
      <div className="flex items-start gap-3">
        <span
          className="flex size-8 shrink-0 items-center justify-center rounded-lg text-sm"
          style={{ background: "var(--surface-2)" }}
          aria-hidden
        >
          {kind.icon}
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-[0.7rem] font-bold uppercase tracking-wide" style={{ color: kind.color }}>
              {kind.label}
            </span>
            <span className="chip" style={{ background: sev.bg, color: sev.fg }}>
              {sev.label}
            </span>
          </div>
          <p className="mt-1.5 text-sm leading-relaxed">{insight.text}</p>

          {numbers.length > 0 && (
            <div className="mt-2.5 flex flex-wrap gap-1.5">
              {numbers.map(([k, v]) => (
                <span
                  key={k}
                  className="rounded-md px-2 py-0.5 text-[0.68rem] font-medium"
                  style={{ background: "var(--surface-2)", color: "var(--muted)" }}
                >
                  {k.replace(/_/g, " ")}:{" "}
                  <b style={{ color: "var(--foreground)" }}>
                    {typeof v === "number" ? Number(v.toFixed(2)) : String(v)}
                  </b>
                </span>
              ))}
            </div>
          )}
        </div>
      </div>
    </li>
  );
}

export default function InsightsPage() {
  const [period, setPeriod] = useState("last_7_days");
  const { data, isLoading, error, refetch } = useInsights(period);

  if (isLoading && !data) return <Spinner label="Generating insights…" />;
  if (error) return <ErrorBox error={error} onRetry={() => void refetch()} />;
  if (!data) return null;

  const p: InsightsPayload = data;
  const grouped = new Map<string, Insight[]>();
  for (const ins of p.insights) {
    const list = grouped.get(ins.kind) ?? [];
    list.push(ins);
    grouped.set(ins.kind, list);
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="Insights"
        subtitle="Deterministic observations computed from your own data — no AI, no guesswork"
        actions={
          <>
            <Select value={period} onChange={(e) => setPeriod(e.target.value)} aria-label="Period" className="w-40">
              {PERIOD_PRESETS.map((pr) => (
                <option key={pr.id} value={pr.id}>{pr.label}</option>
              ))}
            </Select>
            <span className="chip" style={{ background: "var(--surface-2)", color: "var(--muted)" }}>
              {p.period.label}
            </span>
          </>
        }
      />

      {/* Method note — honesty about how insights work */}
      <div
        className="rounded-xl border px-4 py-3 text-xs leading-relaxed"
        style={{ borderColor: "var(--line)", background: "var(--surface-2)", color: "var(--muted)" }}
      >
        <b style={{ color: "var(--foreground)" }}>How these are produced:</b>{" "}
        every insight is a deterministic calculation over your recorded data for
        the selected period (streaks, completion rates, weekday averages,
        period-over-period deltas, upcoming deadlines). Nothing is invented:
        if the numbers don&apos;t support a claim, it is not shown. Correlation is
        never presented as causation.
        {p.note && (
          <>
            {" "}
            <span style={{ color: "var(--warning)" }}>{p.note}</span>
          </>
        )}
      </div>

      {p.insights.length === 0 ? (
        <EmptyState
          icon="🔬"
          title="Not enough data yet"
          hint="Insights appear once you have recorded decisions — for example a few completed or missed days, or an upcoming deadline."
        />
      ) : (
        <>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
            {Array.from(grouped.entries()).map(([kind, list]) => {
              const meta = KIND_META[kind] ?? { icon: "•", label: kind, color: "var(--muted)" };
              return (
                <div key={kind} className="card p-3.5">
                  <div className="flex items-center gap-2">
                    <span aria-hidden>{meta.icon}</span>
                    <span className="text-xs font-bold">{meta.label}</span>
                    <span
                      className="ml-auto flex size-5 items-center justify-center rounded-full text-[0.65rem] font-bold"
                      style={{ background: meta.color, color: "var(--on-accent)" }}
                    >
                      {list.length}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>

          <div className="grid gap-3 lg:grid-cols-2">
            {Array.from(grouped.entries()).map(([kind, list]) => {
              const meta = KIND_META[kind] ?? { icon: "•", label: kind, color: "var(--muted)" };
              return (
                <Card key={kind}>
                  <SectionTitle right={<span className="text-[0.7rem]" style={{ color: "var(--faint)" }}>{list.length}</span>}>
                    <span style={{ color: meta.color }}>{meta.icon}</span> {meta.label}
                  </SectionTitle>
                  <ul className="space-y-3">
                    {list.map((ins, i) => (
                      <InsightCard key={`${kind}-${i}`} insight={ins} />
                    ))}
                  </ul>
                </Card>
              );
            })}
          </div>
        </>
      )}

      <p className="text-center text-[0.7rem]" style={{ color: "var(--faint)" }}>
        Generated {fmtDate(p.generated_at)} · period {fmtDate(p.period.start)} → {fmtDate(p.period.end)}
        {p.previous_period && (
          <> · compared with {fmtDate(p.previous_period.start)} → {fmtDate(p.previous_period.end)}</>
        )}
      </p>
    </div>
  );
}
