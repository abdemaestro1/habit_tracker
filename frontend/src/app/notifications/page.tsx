"use client";

import { useState } from "react";
import {
  Card,
  ConfirmDialog,
  EmptyState,
  ErrorBox,
  Modal,
  PageHeader,
  SectionTitle,
  Select,
  Spinner,
  fmtDate,
  fmtTime,
} from "@/components/ui";
import { useToast } from "@/components/Toast";
import { errorMessage } from "@/lib/api";
import { useHydrated } from "@/lib/useHydrated";
import {
  useCreateReminder,
  useDeleteReminder,
  useDismissNotification,
  useMarkNotificationsRead,
  useNotifications,
  useReadNotification,
  useReminders,
  useReminderAction,
  useSnoozeReminder,
  useTickReminders,
} from "@/lib/queries";
import type { Notification, Reminder, ReminderType } from "@/lib/types";

const REMINDER_TYPES: { value: ReminderType; label: string; hint: string }[] = [
  { value: "once", label: "One time", hint: "Fires once on a date" },
  { value: "daily", label: "Daily", hint: "Every day at a time" },
  { value: "weekly", label: "Weekly", hint: "Every chosen weekday" },
  { value: "monthly", label: "Monthly", hint: "Same day each month" },
  { value: "before_deadline", label: "Before deadline", hint: "N days before a goal/milestone date" },
];

const STATUS_STYLE: Record<string, { bg: string; fg: string }> = {
  pending: { bg: "var(--info-soft)", fg: "var(--info)" },
  dismissed: { bg: "var(--surface-3)", fg: "var(--faint)" },
  completed: { bg: "var(--success-soft)", fg: "var(--success)" },
  cancelled: { bg: "var(--surface-3)", fg: "var(--faint)" },
};

// ---------------------------------------------------------------------------
// Reminder create/edit modal
// ---------------------------------------------------------------------------
interface ReminderForm {
  title: string;
  description: string;
  reminder_type: ReminderType;
  remind_date: string;
  remind_time: string;
  repeat_weekday: string;
  repeat_day: string;
  lead_days: string;
  repeat_until: string;
  entity_type: string;
  entity_id: string;
}

const EMPTY_FORM: ReminderForm = {
  title: "",
  description: "",
  reminder_type: "once",
  remind_date: "",
  remind_time: "09:00",
  repeat_weekday: "0",
  repeat_day: "1",
  lead_days: "1",
  repeat_until: "",
  entity_type: "",
  entity_id: "",
};

function ReminderModal({
  open,
  reminder,
  onClose,
}: {
  open: boolean;
  reminder: Reminder | null;
  onClose: () => void;
}) {
  const [form, setForm] = useState<ReminderForm>(
    reminder
      ? {
          title: reminder.title,
          description: reminder.description,
          reminder_type: reminder.reminder_type,
          remind_date: reminder.remind_date ?? "",
          remind_time: (reminder.remind_time ?? "09:00").slice(0, 5),
          repeat_weekday: String(reminder.repeat_weekday ?? 0),
          repeat_day: String(reminder.repeat_day ?? 1),
          lead_days: String(reminder.lead_days),
          repeat_until: reminder.repeat_until ?? "",
          entity_type: reminder.entity_type ?? "",
          entity_id: reminder.entity_id != null ? String(reminder.entity_id) : "",
        }
      : EMPTY_FORM,
  );
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const create = useCreateReminder();

  const set = <K extends keyof ReminderForm>(k: K, v: ReminderForm[K]) =>
    setForm((f) => ({ ...f, [k]: v }));

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.title.trim()) {
      toast.error("Title is required.");
      return;
    }
    if ((form.reminder_type === "once" || form.reminder_type === "before_deadline") && !form.remind_date) {
      toast.error("Pick a date for this reminder type.");
      return;
    }
    setBusy(true);
    try {
      await create.mutateAsync({
        title: form.title.trim(),
        description: form.description,
        reminder_type: form.reminder_type,
        remind_date: form.remind_date || null,
        remind_time: form.remind_time || "09:00",
        repeat_weekday: form.reminder_type === "weekly" ? Number(form.repeat_weekday) : null,
        repeat_day: form.reminder_type === "monthly" ? Number(form.repeat_day) : null,
        lead_days: Number(form.lead_days) || 1,
        repeat_until: form.repeat_until || null,
        entity_type: form.entity_type || null,
        entity_id: form.entity_id ? Number(form.entity_id) : null,
      } as Partial<Reminder>);
      toast.success("Reminder created.");
      onClose();
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open={open} onClose={onClose} title="New reminder" width="34rem">
      <form onSubmit={submit} className="space-y-4">
        <div>
          <label className="label" htmlFor="r-title">Title *</label>
          <input
            id="r-title"
            className="input"
            autoFocus
            maxLength={120}
            placeholder="e.g. Take vitamins, Water the plants"
            value={form.title}
            onChange={(e) => set("title", e.target.value)}
          />
        </div>

        <div>
          <label className="label" htmlFor="r-desc">Description</label>
          <textarea
            id="r-desc"
            className="input min-h-14 resize-y"
            value={form.description}
            onChange={(e) => set("description", e.target.value)}
          />
        </div>

        <div>
          <span className="label">When?</span>
          <div className="grid gap-2 sm:grid-cols-3">
            {REMINDER_TYPES.map((opt) => {
              const active = form.reminder_type === opt.value;
              return (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => set("reminder_type", opt.value)}
                  className="rounded-lg border p-2.5 text-left"
                  style={{
                    borderColor: active ? "var(--brand)" : "var(--line)",
                    background: active ? "var(--brand-soft)" : "var(--surface)",
                  }}
                >
                  <div className="text-xs font-bold" style={{ color: active ? "var(--brand)" : "var(--foreground)" }}>
                    {opt.label}
                  </div>
                  <div className="mt-0.5 text-[0.66rem]" style={{ color: "var(--muted)" }}>{opt.hint}</div>
                </button>
              );
            })}
          </div>
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          {form.reminder_type === "once" || form.reminder_type === "before_deadline" ? (
            <div>
              <label className="label" htmlFor="r-date">Date *</label>
              <input id="r-date" type="date" className="input" value={form.remind_date}
                onChange={(e) => set("remind_date", e.target.value)} />
            </div>
          ) : form.reminder_type === "weekly" ? (
            <div>
              <label className="label" htmlFor="r-weekday">Weekday</label>
              <Select id="r-weekday" value={form.repeat_weekday} onChange={(e) => set("repeat_weekday", e.target.value)}>
                {["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"].map((d, i) => (
                  <option key={d} value={i}>{d}</option>
                ))}
              </Select>
            </div>
          ) : form.reminder_type === "monthly" ? (
            <div>
              <label className="label" htmlFor="r-day">Day of month</label>
              <input id="r-day" type="number" min={1} max={28} className="input" value={form.repeat_day}
                onChange={(e) => set("repeat_day", e.target.value)} />
            </div>
          ) : (
            <div />
          )}

          <div>
            <label className="label" htmlFor="r-time">Time</label>
            <input id="r-time" type="time" className="input" value={form.remind_time}
              onChange={(e) => set("remind_time", e.target.value)} />
          </div>

          {form.reminder_type === "before_deadline" && (
            <div>
              <label className="label" htmlFor="r-lead">Days before</label>
              <input id="r-lead" type="number" min={0} max={90} className="input" value={form.lead_days}
                onChange={(e) => set("lead_days", e.target.value)} />
            </div>
          )}

          {(form.reminder_type === "daily" || form.reminder_type === "weekly" || form.reminder_type === "monthly") && (
            <div>
              <label className="label" htmlFor="r-until">Repeat until (optional)</label>
              <input id="r-until" type="date" className="input" value={form.repeat_until}
                onChange={(e) => set("repeat_until", e.target.value)} />
            </div>
          )}
        </div>

        <p className="text-[0.7rem]" style={{ color: "var(--faint)" }}>
          Reminders fire while the app is open (background delivery requires a
          Web Push service worker — see the README for the honest details).
        </p>

        <div className="flex justify-end gap-2 pt-1">
          <button type="button" className="btn btn-ghost" onClick={onClose} disabled={busy}>Cancel</button>
          <button type="submit" className="btn btn-primary" disabled={busy}>
            {busy ? "Saving…" : "Create reminder"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

// ---------------------------------------------------------------------------
// Reminders section
// ---------------------------------------------------------------------------
function RemindersSection() {
  const [creating, setCreating] = useState(false);
  const [deleting, setDeleting] = useState<Reminder | null>(null);
  const toast = useToast();
  const { data, isLoading, error, refetch } = useReminders();
  const remove = useDeleteReminder();
  const action = useReminderAction();
  const snooze = useSnoozeReminder();
  const tick = useTickReminders();

  if (isLoading) return <Spinner label="Loading reminders…" />;
  if (error) return <ErrorBox error={error} onRetry={() => void refetch()} />;

  const reminders = data?.reminders ?? [];

  const runAction = async (id: number, kind: "dismiss" | "complete") => {
    try {
      await action.mutateAsync({ id, action: kind });
      toast.success(kind === "dismiss" ? "Reminder dismissed." : "Reminder completed.");
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  const runSnooze = async (id: number, minutes: number) => {
    try {
      await snooze.mutateAsync({ id, minutes });
      toast.success(`Snoozed ${minutes >= 1440 ? `${Math.round(minutes / 1440)} day(s)` : `${minutes} min`}.`);
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  const runTick = async () => {
    try {
      const res = await tick.mutateAsync();
      toast.success(res.fired > 0 ? `Fired ${res.fired} reminder(s).` : "Nothing due right now.");
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  return (
    <>
      <Card>
        <SectionTitle
          right={
            <div className="flex gap-1.5">
              <button className="btn btn-ghost btn-sm" onClick={() => void runTick()} disabled={tick.isPending}>
                ⏱ Check now
              </button>
              <button className="btn btn-primary btn-sm" onClick={() => setCreating(true)}>
                + New reminder
              </button>
            </div>
          }
        >
          Reminders <span style={{ color: "var(--faint)" }}>({reminders.length})</span>
        </SectionTitle>

        {reminders.length === 0 ? (
          <EmptyState
            icon="⏰"
            title="No reminders"
            hint="Add a one-time, daily, weekly or deadline-based reminder. The scheduler checks for due reminders every 30 seconds while the app runs."
          />
        ) : (
          <ul className="space-y-2">
            {reminders.map((r) => {
              const st = STATUS_STYLE[r.status] ?? STATUS_STYLE.pending;
              const inactive = r.status !== "pending" || !r.is_enabled;
              return (
                <li
                  key={r.id}
                  className="rounded-xl border p-3"
                  style={{
                    borderColor: inactive ? "var(--line)" : r.is_overdue ? "var(--danger)" : "var(--line-strong)",
                    background: inactive ? "var(--surface-2)" : r.is_overdue ? "var(--danger-soft)" : "var(--surface)",
                    opacity: inactive ? 0.75 : 1,
                  }}
                >
                  <div className="flex flex-wrap items-start gap-2">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="truncate text-sm font-semibold">{r.title}</span>
                        <span className="chip" style={{ background: st.bg, color: st.fg }}>
                          {r.status === "pending" && !r.is_enabled ? "disabled" : r.status}
                        </span>
                        <span className="chip" style={{ background: "var(--surface-3)", color: "var(--muted)" }}>
                          {r.reminder_type_label}
                        </span>
                        {r.is_overdue && r.status === "pending" && (
                          <span className="chip" style={{ background: "var(--danger-soft)", color: "var(--danger)" }}>
                            overdue
                          </span>
                        )}
                      </div>
                      {r.description && (
                        <p className="mt-0.5 text-xs" style={{ color: "var(--muted)" }}>{r.description}</p>
                      )}
                      <div className="mt-1 flex flex-wrap gap-x-3 gap-y-0.5 text-[0.7rem]" style={{ color: "var(--faint)" }}>
                        {r.remind_date && <span>date {fmtDate(r.remind_date)}</span>}
                        {r.remind_time && <span>at {r.remind_time.slice(0, 5)}</span>}
                        {r.repeat_weekday != null && (
                          <span>every {["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][r.repeat_weekday]}</span>
                        )}
                        {r.repeat_day != null && <span>day {r.repeat_day} of month</span>}
                        {r.lead_days > 0 && r.reminder_type === "before_deadline" && <span>{r.lead_days}d before</span>}
                        {r.repeat_until && <span>until {fmtDate(r.repeat_until)}</span>}
                        {r.snooze_until && <span>snoozed to {fmtTime(r.snooze_until)}</span>}
                        {r.next_run && <span style={{ color: "var(--brand)" }}>next {fmtTime(r.next_run)}</span>}
                      </div>
                    </div>

                    {r.status === "pending" && (
                      <div className="flex flex-wrap gap-1.5">
                        <button className="btn btn-ghost btn-sm" onClick={() => void runSnooze(r.id, 10)}>
                          +10m
                        </button>
                        <button className="btn btn-ghost btn-sm" onClick={() => void runSnooze(r.id, 60)}>
                          +1h
                        </button>
                        <button className="btn btn-ghost btn-sm" onClick={() => void runSnooze(r.id, 1440)}>
                          +1d
                        </button>
                        <button className="btn btn-ghost btn-sm" onClick={() => void runAction(r.id, "dismiss")}>
                          Dismiss
                        </button>
                        <button className="btn btn-ghost btn-sm" onClick={() => void runAction(r.id, "complete")}>
                          Done
                        </button>
                        <button
                          className="btn btn-sm"
                          style={{ color: "var(--danger)" }}
                          onClick={() => setDeleting(r)}
                        >
                          Delete
                        </button>
                      </div>
                    )}
                    {(r.status !== "pending" || !r.is_enabled) && (
                      <button
                        className="btn btn-ghost btn-sm"
                        onClick={() => setDeleting(r)}
                      >
                        Delete
                      </button>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </Card>

      <ReminderModal open={creating} reminder={null} onClose={() => setCreating(false)} />

      <ConfirmDialog
        open={deleting !== null}
        title="Delete reminder"
        message={deleting ? `Delete “${deleting.title}”? Future firings are removed.` : ""}
        onConfirm={async () => {
          if (!deleting) return;
          try {
            await remove.mutateAsync(deleting.id);
            toast.success("Reminder deleted.");
            setDeleting(null);
          } catch (err) {
            toast.error(errorMessage(err));
          }
        }}
        onCancel={() => setDeleting(null)}
        busy={remove.isPending}
      />
    </>
  );
}

// ---------------------------------------------------------------------------
// Notifications feed
// ---------------------------------------------------------------------------
function NotificationsSection({ unreadOnly }: { unreadOnly: boolean }) {
  const toast = useToast();
  const { data, isLoading, error, refetch } = useNotifications();
  const markAll = useMarkNotificationsRead();
  const readOne = useReadNotification();
  const dismissOne = useDismissNotification();
  // The sidebar badge starts this same query while the layout hydrates, so
  // cached data can beat this segment's first render. Show the server's
  // spinner until hydration is done — otherwise React sees different markup
  // than the HTML it is replacing and throws it away.
  const hydrated = useHydrated();

  if (!hydrated || isLoading) return <Spinner label="Loading notifications…" />;
  if (error) return <ErrorBox error={error} onRetry={() => void refetch()} />;

  const all = data?.notifications ?? [];
  const notifications = unreadOnly ? all.filter((n) => !n.is_read) : all;
  const unread = data?.unread ?? 0;

  const TYPE_ICON: Record<string, string> = {
    reminder: "🔔",
    deadline: "⏰",
    system: "ℹ️",
  };

  return (
    <Card>
      <SectionTitle
        right={
          unread > 0 ? (
            <button
              className="btn btn-ghost btn-sm"
              onClick={() => void markAll.mutateAsync({}).catch((e) => toast.error(errorMessage(e)))}
              disabled={markAll.isPending}
            >
              Mark all read
            </button>
          ) : undefined
        }
      >
        Notifications <span style={{ color: "var(--faint)" }}>{unread} unread</span>
      </SectionTitle>

      {notifications.length === 0 ? (
        <EmptyState
          icon="🔕"
          title={unreadOnly ? "No unread notifications" : "All quiet"}
          hint="Notifications appear here when a reminder fires or a goal deadline approaches."
        />
      ) : (
        <ul className="space-y-1.5">
          {notifications.map((n: Notification) => (
            <li
              key={n.id}
              className="flex items-start gap-2.5 rounded-lg border px-3 py-2.5"
              style={{
                borderColor: "var(--line)",
                background: n.is_read ? "var(--surface-2)" : "var(--brand-soft)",
              }}
            >
              <span className="mt-0.5 text-sm">{TYPE_ICON[n.type] ?? "•"}</span>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-xs font-semibold" style={{ opacity: n.is_read ? 0.75 : 1 }}>
                    {n.title}
                  </span>
                  {!n.is_read && (
                    <span className="size-1.5 rounded-full" style={{ background: "var(--brand)" }} />
                  )}
                </div>
                {n.body && (
                  <p className="mt-0.5 text-xs" style={{ color: "var(--muted)" }}>{n.body}</p>
                )}
                <div className="mt-0.5 text-[0.65rem]" style={{ color: "var(--faint)" }}>
                  {fmtDate(n.created_at)} {n.created_at ? fmtTime(n.created_at) : ""}
                </div>
              </div>
              <div className="flex shrink-0 gap-1">
                {!n.is_read && (
                  <button
                    className="btn btn-ghost btn-sm !px-2"
                    title="Mark read"
                    onClick={() => void readOne.mutateAsync(n.id).catch((e) => toast.error(errorMessage(e)))}
                  >
                    ✓
                  </button>
                )}
                <button
                  className="btn btn-ghost btn-sm !px-2"
                  title="Dismiss"
                  onClick={() => void dismissOne.mutateAsync(n.id).catch((e) => toast.error(errorMessage(e)))}
                >
                  ✕
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Page
// ---------------------------------------------------------------------------
export default function NotificationsPage() {
  const [showUnread, setShowUnread] = useState(false);
  const { data } = useNotifications();
  // Same hydration guard as the section below: the server rendered this
  // subtitle against an empty cache ("You're all caught up"), so the first
  // client render must not read a count the sidebar already fetched.
  const hydrated = useHydrated();
  const unread = hydrated ? data?.unread ?? 0 : 0;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Notifications & reminders"
        subtitle={
          unread > 0 ? `${unread} unread notification${unread === 1 ? "" : "s"}` : "You're all caught up"
        }
        actions={
          <label className="flex cursor-pointer items-center gap-2 text-xs" style={{ color: "var(--muted)" }}>
            <input
              type="checkbox"
              checked={showUnread}
              onChange={(e) => setShowUnread(e.target.checked)}
              className="accent-[var(--brand)]"
            />
            Unread only
          </label>
        }
      />

      <NotificationsSection unreadOnly={showUnread} />
      <RemindersSection />
    </div>
  );
}
