"use client";

// ---------------------------------------------------------------------------
// Calendar — FullCalendar month/week/day/list views over /api/calendar.
//
//  * `datesSet` re-fetches whatever range the user navigates to, so panning
//    through months always has data (the manual range inputs stay pinned
//    until Reset).
//  * The legend doubles as a type filter (click to hide/show a category).
//  * Clicking an event opens a detail modal; clicking a bare day opens a
//    day-summary modal listing everything scheduled for that date.
//  * A DatePicker jumps straight to any date.
// ---------------------------------------------------------------------------

import { useMemo, useRef, useState } from "react";
import FullCalendar from "@fullcalendar/react";
import dayGridPlugin from "@fullcalendar/daygrid";
import timeGridPlugin from "@fullcalendar/timegrid";
import interactionPlugin from "@fullcalendar/interaction";
import listPlugin from "@fullcalendar/list";
import type {
  DateSelectArg,
  DatesSetArg,
  EventClickArg,
  EventInput,
} from "@fullcalendar/core";
import type { DateClickArg } from "@fullcalendar/interaction";
import { useCalendar } from "@/lib/queries";
import { shiftDate, useToday } from "@/lib/useToday";
import { useToast } from "@/components/Toast";
import { ErrorBox, Modal, PageHeader, Spinner } from "@/components/ui";
import { DatePicker } from "@/components/ui/date-picker";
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

/** Legend entries — also the filter toggles. */
const LEGEND: { key: string; label: string }[] = [
  { key: "scheduled", label: "scheduled" },
  { key: "completed", label: "completed" },
  { key: "half", label: "half done" },
  { key: "missed", label: "missed" },
  { key: "skipped", label: "skipped" },
  { key: "goal", label: "goal" },
  { key: "milestone", label: "milestone" },
  { key: "reminder", label: "reminder" },
];

const TYPE_LABEL: Record<string, string> = {
  habit_scheduled: "Scheduled",
  habit_completed: "Completed",
  habit_half: "Half done",
  habit_missed: "Missed",
  habit_skipped: "Skipped",
  goal_deadline: "Goal deadline",
  milestone_deadline: "Milestone deadline",
  reminder: "Reminder",
};

function pad(n: number): string {
  return String(n).padStart(2, "0");
}

/** Local-time YYYY-MM-DD (never toISOString — that shifts days by one). */
function toIso(d: Date): string {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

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
      extendedProps: { event: e },
    };
  });
}

export default function CalendarPage() {
  const today = useToday();
  const toast = useToast();
  const calRef = useRef<InstanceType<typeof FullCalendar> | null>(null);

  // Pinned range from the two inputs; cleared by Reset.
  const [manualRange, setManualRange] = useState<{
    start: string;
    end: string;
  } | null>(null);
  // Whatever range the calendar is actually showing (from `datesSet`).
  const [visibleRange, setVisibleRange] = useState<{
    start: string;
    end: string;
  } | null>(null);
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const [detail, setDetail] = useState<CalendarEvent | null>(null);
  const [day, setDay] = useState<string | null>(null);

  const range =
    manualRange ??
    visibleRange ??
    (today ? { start: today, end: shiftDate(today, 30) } : null);

  const { data, isLoading, error, refetch } = useCalendar(
    range?.start ?? "",
    range?.end ?? "",
    range !== null,
  );

  // `data?.events ?? []` builds a new array on every render, which would make
  // the memos below re-run (and their deps churn) each time. Memoise it.
  const allEvents = useMemo(() => data?.events ?? [], [data]);
  const events = useMemo(
    () => toFullCalendarEvents(allEvents.filter((e) => !hidden.has(e.color ?? e.type))),
    [allEvents, hidden],
  );
  const dayEvents = useMemo(
    () => (day ? allEvents.filter((e) => e.date === day) : []),
    [allEvents, day],
  );

  // Re-fetch whenever the user pans/changes view — unless a manual range is
  // pinned, which keeps the inputs authoritative until Reset.
  const handleDatesSet = (info: DatesSetArg) => {
    const start = info.startStr.slice(0, 10);
    // FullCalendar's endStr is exclusive; the API's `end` is inclusive.
    const end = shiftDate(info.endStr.slice(0, 10), -1);
    setVisibleRange((prev) =>
      prev && prev.start === start && prev.end === end ? prev : { start, end },
    );
  };

  const handleSelect = (info: DateSelectArg) => {
    const start = toIso(info.start);
    const end = toIso(info.end);
    toast.success(
      start === end ? `Selected ${start}` : `Selected ${start} → ${shiftDate(end, -1)}`,
    );
  };

  const handleDateClick = (info: DateClickArg) => {
    // Clicking an event must open the detail modal, not the day summary.
    if ((info.jsEvent.target as HTMLElement | null)?.closest?.(".fc-event")) return;
    setDay(info.dateStr.slice(0, 10));
  };

  const handleEventClick = (info: EventClickArg) => {
    const e = info.event.extendedProps.event as CalendarEvent | undefined;
    if (e) setDetail(e);
  };

  const toggleType = (key: string) => {
    setHidden((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };

  if (!today) return <Spinner label="Loading calendar…" />;
  if (isLoading && !data) return <Spinner label="Loading calendar…" />;
  if (error) return <ErrorBox error={error} onRetry={() => void refetch()} />;
  if (!data) return <Spinner label="Loading calendar…" />;

  return (
    <div>
      <PageHeader
        title="Calendar"
        subtitle="Habit schedules, completions, deadlines and reminders in one view"
        actions={
          <>
            <DatePicker
              value={range?.start ?? today}
              onChange={(iso) => {
                if (!iso) return;
                calRef.current?.getApi().gotoDate(iso);
              }}
              label="Jump to date"
              placeholder="Jump to date…"
              className="w-44"
            />
            <button
              className="btn btn-ghost btn-sm"
              onClick={() => void refetch()}
              aria-label="Refresh"
            >
              🔄 Refresh
            </button>
          </>
        }
      />

      <div
        className="mb-4 flex flex-wrap items-center gap-3 rounded-xl border px-4 py-3"
        style={{ background: "var(--surface)", borderColor: "var(--line)" }}
      >
        <div className="flex items-center gap-2">
          <input
            type="date"
            className="input w-44"
            value={range?.start ?? today}
            aria-label="Range start"
            onChange={(e) => {
              const v = e.target.value;
              if (!v) return;
              // Keep start <= end: pushing the start past the end extends the
              // window instead of producing an invalid (400) range.
              let end = range?.end ?? shiftDate(v, 30);
              if (v > end) end = shiftDate(v, 30);
              setManualRange({ start: v, end });
              calRef.current?.getApi().gotoDate(v);
            }}
          />
          <span className="text-sm" style={{ color: "var(--muted)" }}>
            →
          </span>
          <input
            type="date"
            className="input w-44"
            value={range?.end ?? shiftDate(today, 30)}
            aria-label="Range end"
            onChange={(e) => {
              const v = e.target.value;
              if (!v) return;
              // Keep end >= start: pulling the end before the start moves the
              // start with it rather than producing an invalid range.
              let start = range?.start ?? today;
              if (v < start) start = v;
              setManualRange({ start, end: v });
            }}
          />
        </div>
        <button
          className="btn btn-ghost btn-sm"
          onClick={() => setManualRange(null)}
          disabled={!manualRange}
        >
          Reset
        </button>

        {/* Legend = filter. Every spec word stays visible either way. */}
        <div
          className="ml-auto flex flex-wrap gap-1.5 text-[0.68rem]"
          style={{ color: "var(--muted)" }}
          role="group"
          aria-label="Filter event types"
        >
          {LEGEND.map((l) => {
            const off = hidden.has(l.key);
            return (
              <button
                key={l.key}
                type="button"
                onClick={() => toggleType(l.key)}
                aria-pressed={!off}
                title={off ? `Show ${l.label}` : `Hide ${l.label}`}
                className="flex items-center gap-1 rounded-full px-1.5 py-0.5 transition-opacity"
                style={{ opacity: off ? 0.4 : 1 }}
              >
                <span
                  className="size-2 rounded-full"
                  style={{ background: EVENT_COLORS[l.key] }}
                />
                <span style={{ textDecoration: off ? "line-through" : "none" }}>
                  {l.label}
                </span>
              </button>
            );
          })}
        </div>
      </div>

      <div className="card overflow-hidden p-2 sm:p-3">
        <FullCalendar
          ref={calRef}
          plugins={[dayGridPlugin, timeGridPlugin, interactionPlugin, listPlugin]}
          initialView="dayGridMonth"
          headerToolbar={{
            left: "prev,next today",
            center: "title",
            right: "dayGridMonth,timeGridWeek,timeGridDay,listWeek",
          }}
          initialDate={range?.start ?? today}
          firstDay={1}
          weekNumbers
          events={events}
          height={640}
          selectable
          select={handleSelect}
          datesSet={handleDatesSet}
          dateClick={handleDateClick}
          eventClick={handleEventClick}
        />
      </div>

      <p className="mt-3 text-[0.7rem]" style={{ color: "var(--faint)" }}>
        The visible range is fetched from <code>/api/calendar</code> (max 400
        days) as you pan; the range inputs pin it until you press Reset. Click a
        day for its summary, an event for details, or a legend entry to filter.
      </p>

      {/* Event detail */}
      <Modal
        open={detail !== null}
        onClose={() => setDetail(null)}
        title="Event details"
        width="26rem"
      >
        {detail && <EventDetail event={detail} />}
      </Modal>

      {/* Day summary */}
      <Modal
        open={day !== null}
        onClose={() => setDay(null)}
        title={day ? `Day summary — ${day}` : "Day summary"}
        width="30rem"
      >
        {day && (
          <DaySummary
            date={day}
            events={dayEvents}
            onPick={(e) => {
              setDay(null);
              setDetail(e);
            }}
          />
        )}
      </Modal>
    </div>
  );
}

// ---------------------------------------------------------------------------
function EventDetail({ event: e }: { event: CalendarEvent }) {
  const label = TYPE_LABEL[e.type] ?? e.type;
  const color = EVENT_COLORS[e.color ?? e.type] ?? "var(--muted)";

  return (
    <div className="space-y-3 text-sm">
      <div className="flex items-center gap-2">
        <span className="size-2.5 shrink-0 rounded-full" style={{ background: color }} />
        <span className="chip" style={{ background: "var(--surface-2)", color }}>
          {label}
        </span>
        {e.overdue && (
          <span className="chip" style={{ background: "var(--danger-soft)", color: "var(--danger)" }}>
            Overdue
          </span>
        )}
      </div>

      <div className="text-base font-bold">{e.title}</div>

      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5 text-xs">
        <dt style={{ color: "var(--muted)" }}>Date</dt>
        <dd>
          {e.date}
          {e.time ? ` · ${e.time}` : " · all day"}
        </dd>

        {e.status && (
          <>
            <dt style={{ color: "var(--muted)" }}>Status</dt>
            <dd>{e.status.replace(/_/g, " ")}</dd>
          </>
        )}

        {e.recorded !== undefined && (
          <>
            <dt style={{ color: "var(--muted)" }}>Recorded</dt>
            <dd>{e.recorded ? "Yes" : "No — not recorded yet"}</dd>
          </>
        )}

        {e.value !== undefined && e.value !== null && (
          <>
            <dt style={{ color: "var(--muted)" }}>Value</dt>
            <dd>{e.value}</dd>
          </>
        )}

        {e.category && (
          <>
            <dt style={{ color: "var(--muted)" }}>Category</dt>
            <dd>{e.category}</dd>
          </>
        )}

        {e.goal_title && (
          <>
            <dt style={{ color: "var(--muted)" }}>Goal</dt>
            <dd>{e.goal_title}</dd>
          </>
        )}

        {e.entity_type && (
          <>
            <dt style={{ color: "var(--muted)" }}>Related to</dt>
            <dd>{e.entity_type}</dd>
          </>
        )}
      </dl>
    </div>
  );
}

// ---------------------------------------------------------------------------
function DaySummary({
  date,
  events,
  onPick,
}: {
  date: string;
  events: CalendarEvent[];
  onPick: (e: CalendarEvent) => void;
}) {
  if (events.length === 0) {
    return (
      <p className="text-sm" style={{ color: "var(--muted)" }}>
        Nothing scheduled on {date}.
      </p>
    );
  }

  const counts = events.reduce<Record<string, number>>((acc, e) => {
    const k = e.color ?? e.type;
    acc[k] = (acc[k] ?? 0) + 1;
    return acc;
  }, {});

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-1.5">
        {Object.entries(counts).map(([k, n]) => (
          <span
            key={k}
            className="chip"
            style={{
              background: "var(--surface-2)",
              color: EVENT_COLORS[k] ?? "var(--muted)",
            }}
          >
            {n} {k}
          </span>
        ))}
      </div>

      <ul className="space-y-1.5">
        {events.map((e) => (
          <li key={e.id}>
            <button
              type="button"
              onClick={() => onPick(e)}
              className="flex w-full items-center gap-2.5 rounded-lg border px-3 py-2 text-left transition-colors hover:bg-[var(--surface-2)]"
              style={{ borderColor: "var(--line)", background: "var(--surface-2)" }}
            >
              <span
                className="size-2 shrink-0 rounded-full"
                style={{ background: EVENT_COLORS[e.color ?? e.type] ?? "var(--muted)" }}
              />
              <span className="min-w-0 flex-1 truncate text-xs font-semibold">
                {e.title}
              </span>
              {e.time && (
                <span className="text-[0.68rem]" style={{ color: "var(--muted)" }}>
                  {e.time}
                </span>
              )}
              <span className="text-[0.66rem]" style={{ color: "var(--faint)" }}>
                {TYPE_LABEL[e.type] ?? e.type}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
