"use client";

import { useMemo, useState } from "react";
import FullCalendar from "@fullcalendar/react";
import dayGridPlugin from "@fullcalendar/daygrid";
import timeGridPlugin from "@fullcalendar/timegrid";
import interactionPlugin from "@fullcalendar/interaction";
import type { EventInput } from "@fullcalendar/core";
import { useCalendar } from "@/lib/queries";
import { shiftDate, useToday } from "@/lib/useToday";
import { useToast } from "@/components/Toast";
import { ErrorBox, PageHeader, Spinner } from "@/components/ui";
import type { CalendarEvent } from "@/lib/types";

const EVENT_COLORS: Record<string, string> = {
  scheduled: "var(--brand)",
  completed: "var(--success)",
  half: "var(--info)",
  missed: "var(--danger)",
  skipped: "var(--warning)",
  goal: "var(--accent)",
  milestone: "var(--info)",
  reminder: "var(--info)",
};

/** Map the API's {date, time} events onto FullCalendar's {start, end}. */
function toFullCalendarEvents(events: CalendarEvent[]): EventInput[] {
  return events.map((e) => {
    const color = EVENT_COLORS[e.color ?? e.type] ?? "var(--muted)";
    const start = e.time ? `${e.date}T${e.time}` : e.date;
    return {
      id: e.id,
      title: e.title,
      start,
      allDay: !e.time,
      backgroundColor: color,
      borderColor: color,
      // Ink chosen per theme so event labels stay ≥ 4.5:1 on every fill.
      textColor: "var(--on-accent)",
      extendedProps: { type: e.type, color: e.color },
    };
  });
}

export default function CalendarPage() {
  const today = useToday();
  const toast = useToast();
  const [manualRange, setManualRange] = useState<{ start: string; end: string } | null>(null);

  const range = manualRange ?? (today ? { start: today, end: shiftDate(today, 30) } : null);
  const { data, isLoading, error, refetch } = useCalendar(
    range?.start ?? "",
    range?.end ?? "",
    range !== null,
  );

  const events = useMemo(() => toFullCalendarEvents(data?.events ?? []), [data]);

  const handleDateSelect = (info: { startStr: string }) => {
    toast.success(`Selected ${info.startStr.slice(0, 10)}`);
  };

  if (!today || isLoading) return <Spinner label="Loading calendar…" />;
  if (error) return <ErrorBox error={error} onRetry={() => void refetch()} />;
  if (!data) return <Spinner label="Loading calendar…" />;

  return (
    <div>
      <PageHeader
        title="Calendar"
        subtitle="Habit schedules, completions, deadlines and reminders in one view"
        actions={
          <button className="btn btn-ghost btn-sm" onClick={() => void refetch()} aria-label="Refresh">
            🔄 Refresh
          </button>
        }
      />

      <div className="mb-4 flex flex-wrap items-center gap-3 rounded-xl border px-4 py-3"
        style={{ background: "var(--surface)", borderColor: "var(--line)" }}>
        <div className="flex items-center gap-2">
          <input
            type="date"
            className="input w-44"
            value={range?.start ?? today}
            aria-label="Range start"
            onChange={(e) => e.target.value && setManualRange({ start: e.target.value, end: range?.end ?? shiftDate(e.target.value, 30) })}
          />
          <span className="text-sm" style={{ color: "var(--muted)" }}>→</span>
          <input
            type="date"
            className="input w-44"
            value={range?.end ?? shiftDate(today, 30)}
            aria-label="Range end"
            onChange={(e) => e.target.value && setManualRange({ start: range?.start ?? today, end: e.target.value })}
          />
        </div>
        <button
          className="btn btn-ghost btn-sm"
          onClick={() => setManualRange(null)}
          disabled={!manualRange}
        >
          Reset
        </button>
        <div className="ml-auto flex flex-wrap gap-1.5 text-[0.68rem]" style={{ color: "var(--muted)" }}>
          {[
            { c: EVENT_COLORS.scheduled, t: "scheduled" },
            { c: EVENT_COLORS.completed, t: "completed" },
            { c: EVENT_COLORS.half, t: "half done" },
            { c: EVENT_COLORS.missed, t: "missed" },
            { c: EVENT_COLORS.skipped, t: "skipped" },
            { c: EVENT_COLORS.goal, t: "goal" },
            { c: EVENT_COLORS.milestone, t: "milestone" },
            { c: EVENT_COLORS.reminder, t: "reminder" },
          ].map((l) => (
            <span key={l.t} className="flex items-center gap-1">
              <span className="size-2 rounded-full" style={{ background: l.c }} />
              {l.t}
            </span>
          ))}
        </div>
      </div>

      <div className="card overflow-hidden p-2 sm:p-3">
        <FullCalendar
          plugins={[dayGridPlugin, timeGridPlugin, interactionPlugin]}
          initialView="dayGridMonth"
          headerToolbar={{
            left: "prev,next today",
            center: "title",
            right: "dayGridMonth,timeGridWeek,timeGridDay",
          }}
          initialDate={range?.start ?? today}
          events={events}
          height={640}
          selectable
          select={handleDateSelect}
        />
      </div>

      <p className="mt-3 text-[0.7rem]" style={{ color: "var(--faint)" }}>
        The visible month is fetched from <code>/api/calendar</code> for the
        selected range (max 400 days). Drag or click a day to widen the range.
      </p>
    </div>
  );
}
