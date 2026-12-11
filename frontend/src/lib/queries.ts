// ---------------------------------------------------------------------------
// TanStack Query hooks — one per API resource, with sensible cache keys and
// invalidation so mutations refresh every view that shows the same data.
// ---------------------------------------------------------------------------

"use client";

import {
  useMutation,
  useQuery,
  useQueryClient,
  type UseQueryOptions,
} from "@tanstack/react-query";
import { api } from "./api";
import type {
  AnalyticsPayload,
  CalendarPayload,
  Category,
  Dashboard,
  DeadlinesPayload,
  Goal,
  GoalStatus,
  Habit,
  HabitRecord,
  HabitSummary,
  InsightsPayload,
  Milestone,
  MilestonesPayload,
  Notification,
  Reminder,
  ReportPayload,
  SettingsStatus,
  TrackerDay,
} from "./types";

export const qk = {
  dashboard: ["dashboard"] as const,
  week: ["dashboard", "week"] as const,
  tracker: (date: string) => ["tracker", date] as const,
  habits: ["habits"] as const,
  categories: ["categories"] as const,
  goals: (includeArchived: boolean) => ["goals", includeArchived] as const,
  goalHistory: (id: number) => ["goals", id, "history"] as const,
  milestones: (goalId: number) => ["goals", goalId, "milestones"] as const,
  allMilestones: (includeArchived: boolean) =>
    ["milestones", "all", includeArchived] as const,
  stats: (period: string, start?: string, end?: string) =>
    ["stats", period, start ?? "", end ?? ""] as const,
  habitStats: (id: number, period: string) => ["habit-stats", id, period] as const,
  calendar: (start: string, end: string) => ["calendar", start, end] as const,
  insights: (period: string, start?: string, end?: string) =>
    ["insights", period, start ?? "", end ?? ""] as const,
  notifications: ["notifications"] as const,
  deadlines: ["notifications", "deadlines"] as const,
  reminders: ["reminders"] as const,
  status: ["settings", "status"] as const,
  report: (period: string) => ["report", period] as const,
};

type Opts<T> = Omit<UseQueryOptions<T, Error, T>, "queryKey" | "queryFn">;

// ---- dashboard -------------------------------------------------------------

export function useDashboard() {
  return useQuery<Dashboard, Error>({
    queryKey: qk.dashboard,
    queryFn: () => api.get<Dashboard>("/api/dashboard"),
    refetchInterval: 60_000,
  });
}

// ---- tracker ---------------------------------------------------------------

export function useTracker(date: string) {
  return useQuery<TrackerDay, Error>({
    queryKey: qk.tracker(date),
    queryFn: () => api.get<TrackerDay>("/api/tracker", { date }),
    enabled: Boolean(date),
  });
}

export function useSaveRecord() {
  const qc = useQueryClient();
  return useMutation<HabitRecord, Error, Partial<HabitRecord>>({
    mutationFn: (record) => api.post<HabitRecord>("/api/records", record),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["tracker"] });
      void qc.invalidateQueries({ queryKey: qk.dashboard });
      void qc.invalidateQueries({ queryKey: ["stats"] });
      void qc.invalidateQueries({ queryKey: ["notifications"] });
    },
  });
}

export function useBulkSaveRecords() {
  const qc = useQueryClient();
  return useMutation<{ saved: HabitRecord[] }, Error, { records: unknown[] }>({
    mutationFn: (payload) => api.post("/api/records/bulk", payload),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["tracker"] });
      void qc.invalidateQueries({ queryKey: qk.dashboard });
      void qc.invalidateQueries({ queryKey: ["stats"] });
    },
  });
}

export function useDeleteRecord() {
  const qc = useQueryClient();
  return useMutation<unknown, Error, number>({
    mutationFn: (id) => api.del(`/api/records/${id}`, { confirm: true }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["tracker"] });
      void qc.invalidateQueries({ queryKey: qk.dashboard });
      void qc.invalidateQueries({ queryKey: ["stats"] });
    },
  });
}

// ---- habits ----------------------------------------------------------------

export function useHabits(opts: Opts<{ habits: Habit[] }> = {}) {
  return useQuery<{ habits: Habit[] }, Error>({
    queryKey: qk.habits,
    queryFn: () => api.get<{ habits: Habit[] }>("/api/habits"),
    ...opts,
  });
}

export function useCategories() {
  return useQuery<{ categories: Category[] }, Error>({
    queryKey: qk.categories,
    queryFn: () => api.get<{ categories: Category[] }>("/api/categories"),
    staleTime: 5 * 60_000,
  });
}

export function useHabitStats(habitId: number, period: string) {
  return useQuery<{ period: unknown; stats: HabitSummary }, Error>({
    queryKey: qk.habitStats(habitId, period),
    queryFn: () => api.get(`/api/habits/${habitId}/stats`, { period }),
    enabled: habitId > 0,
  });
}

function useInvalidateHabits() {
  const qc = useQueryClient();
  return () => {
    void qc.invalidateQueries({ queryKey: qk.habits });
    void qc.invalidateQueries({ queryKey: qk.dashboard });
    void qc.invalidateQueries({ queryKey: ["stats"] });
    void qc.invalidateQueries({ queryKey: ["calendar"] });
  };
}

export function useCreateHabit() {
  const invalidate = useInvalidateHabits();
  return useMutation<{ habit: Habit }, Error, Partial<Habit>>({
    mutationFn: (habit) => api.post("/api/habits", habit),
    onSuccess: invalidate,
  });
}

export function useUpdateHabit() {
  const invalidate = useInvalidateHabits();
  return useMutation<{ habit: Habit }, Error, { id: number; patch: Partial<Habit> }>({
    mutationFn: ({ id, patch }) => api.patch(`/api/habits/${id}`, patch),
    onSuccess: invalidate,
  });
}

export function useArchiveHabit() {
  const invalidate = useInvalidateHabits();
  return useMutation<{ habit: Habit }, Error, { id: number; archived: boolean }>({
    mutationFn: ({ id, archived }) => api.post(`/api/habits/${id}/archive`, { archived }),
    onSuccess: invalidate,
  });
}

export function useDeleteHabit() {
  const invalidate = useInvalidateHabits();
  return useMutation<unknown, Error, number>({
    mutationFn: (id) => api.del(`/api/habits/${id}`, { confirm: true }),
    onSuccess: invalidate,
  });
}

export function useCreateCategory() {
  const qc = useQueryClient();
  return useMutation<{ category: Category }, Error, { name: string }>({
    mutationFn: (payload) => api.post("/api/categories", payload),
    onSuccess: () => void qc.invalidateQueries({ queryKey: qk.categories }),
  });
}

export function useDeleteCategory() {
  const qc = useQueryClient();
  return useMutation<unknown, Error, number>({
    mutationFn: (id) => api.del(`/api/categories/${id}`, { confirm: true }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: qk.categories }),
  });
}

// ---- goals -----------------------------------------------------------------

export function useGoals(includeArchived = false) {
  return useQuery<{ goals: Goal[] }, Error>({
    queryKey: qk.goals(includeArchived),
    queryFn: () =>
      api.get<{ goals: Goal[] }>("/api/goals", {
        include_archived: includeArchived,
      }),
  });
}

export function useGoalHistory(goalId: number) {
  return useQuery<{ history: Record<string, unknown>[] }, Error>({
    queryKey: qk.goalHistory(goalId),
    queryFn: () => api.get(`/api/goals/${goalId}/history`),
    enabled: goalId > 0,
  });
}

export function useMilestones(goalId: number) {
  return useQuery<{ milestones: Milestone[] }, Error>({
    queryKey: qk.milestones(goalId),
    queryFn: () => api.get<{ milestones: Milestone[] }>(`/api/goals/${goalId}/milestones`),
    enabled: goalId > 0,
  });
}

/** Every milestone across every goal — powers the /milestones page. */
export function useAllMilestones(includeArchived = false) {
  return useQuery<MilestonesPayload, Error>({
    queryKey: qk.allMilestones(includeArchived),
    queryFn: () =>
      api.get<MilestonesPayload>("/api/milestones", {
        include_archived: includeArchived,
      }),
  });
}

function useInvalidateGoals() {
  const qc = useQueryClient();
  return () => {
    void qc.invalidateQueries({ queryKey: ["goals"] });
    void qc.invalidateQueries({ queryKey: qk.dashboard });
    void qc.invalidateQueries({ queryKey: ["calendar"] });
    void qc.invalidateQueries({ queryKey: ["insights"] });
  };
}

export function useCreateGoal() {
  const invalidate = useInvalidateGoals();
  return useMutation<{ goal: Goal }, Error, Partial<Goal>>({
    mutationFn: (goal) => api.post("/api/goals", goal),
    onSuccess: invalidate,
  });
}

export function useUpdateGoal() {
  const invalidate = useInvalidateGoals();
  return useMutation<{ goal: Goal }, Error, { id: number; patch: Partial<Goal> }>({
    mutationFn: ({ id, patch }) => api.patch(`/api/goals/${id}`, patch),
    onSuccess: invalidate,
  });
}

export function useSetGoalProgress() {
  const invalidate = useInvalidateGoals();
  return useMutation<{ goal: Goal }, Error, { id: number; progress: number }>({
    mutationFn: ({ id, progress }) => api.post(`/api/goals/${id}/progress`, { progress }),
    onSuccess: invalidate,
  });
}

/** Explicit status change (Completed still requires every milestone done). */
export function useSetGoalStatus() {
  const invalidate = useInvalidateGoals();
  return useMutation<{ goal: Goal }, Error, { id: number; status: GoalStatus }>({
    mutationFn: ({ id, status }) => api.post(`/api/goals/${id}/status`, { status }),
    onSuccess: invalidate,
  });
}

export function useArchiveGoal() {
  const invalidate = useInvalidateGoals();
  return useMutation<{ goal: Goal }, Error, { id: number; archived: boolean }>({
    mutationFn: ({ id, archived }) => api.post(`/api/goals/${id}/archive`, { archived }),
    onSuccess: invalidate,
  });
}

export function useDeleteGoal() {
  const qc = useQueryClient();
  return useMutation<unknown, Error, number>({
    mutationFn: (id) => api.del(`/api/goals/${id}`, { confirm: true }),
    onSuccess: (_data, id) => {
      // The goal and its milestones are gone. Seed the milestones cache
      // with empty data so a still-mounted MilestoneList doesn't 404, and
      // invalidate the goal views *except* queries scoped to this id —
      // TanStack's `["goals"]` prefix would otherwise refetch
      // /api/goals/{id}/milestones for the deleted goal.
      void qc.setQueryData(qk.milestones(id), { milestones: [] });
      void qc.invalidateQueries({
        queryKey: ["goals"],
        predicate: (q) => !q.queryKey.includes(id),
      });
      void qc.invalidateQueries({ queryKey: ["milestones"] });
      void qc.invalidateQueries({ queryKey: qk.dashboard });
      void qc.invalidateQueries({ queryKey: ["calendar"] });
      void qc.invalidateQueries({ queryKey: ["insights"] });
    },
  });
}

export function useCreateMilestone() {
  const qc = useQueryClient();
  return useMutation<
    { milestone: Milestone },
    Error,
    { goalId: number; payload: Partial<Milestone> }
  >({
    mutationFn: ({ goalId, payload }) =>
      api.post(`/api/goals/${goalId}/milestones`, payload),
    onSuccess: (_data, { goalId }) => {
      void qc.invalidateQueries({ queryKey: qk.milestones(goalId) });
      void qc.invalidateQueries({ queryKey: ["milestones"] });
      void qc.invalidateQueries({ queryKey: ["goals"] });
      void qc.invalidateQueries({ queryKey: qk.dashboard });
    },
  });
}

export function useToggleMilestone() {
  const qc = useQueryClient();
  return useMutation<
    { milestone: Milestone },
    Error,
    { goalId: number; milestoneId: number; completed: boolean }
  >({
    mutationFn: ({ goalId, milestoneId, completed }) =>
      api.patch(`/api/goals/${goalId}/milestones/${milestoneId}`, {
        is_completed: completed,
      }),
    onSuccess: (_data, { goalId }) => {
      void qc.invalidateQueries({ queryKey: qk.milestones(goalId) });
      void qc.invalidateQueries({ queryKey: ["milestones"] });
      void qc.invalidateQueries({ queryKey: ["goals"] });
      void qc.invalidateQueries({ queryKey: qk.dashboard });
    },
  });
}

export function useDeleteMilestone() {
  const qc = useQueryClient();
  return useMutation<unknown, Error, { goalId: number; milestoneId: number }>({
    mutationFn: ({ goalId, milestoneId }) =>
      api.del(`/api/goals/${goalId}/milestones/${milestoneId}`, { confirm: true }),
    onSuccess: (_data, { goalId }) => {
      void qc.invalidateQueries({ queryKey: qk.milestones(goalId) });
      void qc.invalidateQueries({ queryKey: ["milestones"] });
      void qc.invalidateQueries({ queryKey: ["goals"] });
    },
  });
}

export function useReorderMilestones() {
  const qc = useQueryClient();
  return useMutation<
    { milestones: Milestone[] },
    Error,
    { goalId: number; orderedIds: number[] }
  >({
    mutationFn: ({ goalId, orderedIds }) =>
      api.post(`/api/goals/${goalId}/milestones/reorder`, { ordered_ids: orderedIds }),
    onSuccess: (_data, { goalId }) => {
      void qc.invalidateQueries({ queryKey: qk.milestones(goalId) });
      void qc.invalidateQueries({ queryKey: ["milestones"] });
    },
  });
}

// ---- statistics / analytics ------------------------------------------------

export function useStats(period: string, start?: string, end?: string) {
  return useQuery<AnalyticsPayload, Error>({
    queryKey: qk.stats(period, start, end),
    queryFn: () => api.get<AnalyticsPayload>("/api/analytics", { period, start, end }),
    placeholderData: (prev) => prev,
  });
}

export function useInsights(period: string, start?: string, end?: string) {
  return useQuery<InsightsPayload, Error>({
    queryKey: qk.insights(period, start, end),
    queryFn: () => api.get<InsightsPayload>("/api/insights", { period, start, end }),
  });
}

export function useReport(period: string, start?: string, end?: string) {
  return useQuery<ReportPayload, Error>({
    queryKey: qk.report(period),
    queryFn: () => api.get<ReportPayload>("/api/report", { period, start, end }),
    placeholderData: (prev) => prev,
  });
}

// ---- calendar ---------------------------------------------------------------

export function useCalendar(start: string, end: string, enabled = true) {
  return useQuery<CalendarPayload, Error>({
    queryKey: qk.calendar(start, end),
    queryFn: () => api.get<CalendarPayload>("/api/calendar", { start, end }),
    enabled: enabled && Boolean(start && end),
    // Keep the previous range's events on screen while the next one loads —
    // without this the calendar unmounts (spinner) on every pan, which both
    // flashes and loses the events the user is looking at.
    placeholderData: (prev) => prev,
  });
}

// ---- notifications / reminders --------------------------------------------

export function useNotifications() {
  return useQuery<{ notifications: Notification[]; unread: number }, Error>({
    queryKey: qk.notifications,
    queryFn: () => api.get("/api/notifications"),
    refetchInterval: 45_000,
  });
}

export function useDeadlines() {
  return useQuery<DeadlinesPayload, Error>({
    queryKey: qk.deadlines,
    queryFn: () => api.get<DeadlinesPayload>("/api/notifications/deadlines"),
  });
}

export function useReminders() {
  return useQuery<{ reminders: Reminder[] }, Error>({
    queryKey: qk.reminders,
    queryFn: () => api.get<{ reminders: Reminder[] }>("/api/reminders"),
  });
}

function useInvalidateNotifications() {
  const qc = useQueryClient();
  return () => {
    void qc.invalidateQueries({ queryKey: qk.notifications });
    void qc.invalidateQueries({ queryKey: qk.reminders });
    void qc.invalidateQueries({ queryKey: qk.dashboard });
    void qc.invalidateQueries({ queryKey: ["calendar"] });
  };
}

export function useMarkNotificationsRead() {
  const invalidate = useInvalidateNotifications();
  return useMutation<{ marked: number; unread: number }, Error, { ids?: number[] }>({
    mutationFn: (payload) => api.post("/api/notifications/read", payload),
    onSuccess: invalidate,
  });
}

export function useReadNotification() {
  const invalidate = useInvalidateNotifications();
  return useMutation<unknown, Error, number>({
    mutationFn: (id) => api.post(`/api/notifications/${id}/read`),
    onSuccess: invalidate,
  });
}

export function useDismissNotification() {
  const invalidate = useInvalidateNotifications();
  return useMutation<unknown, Error, number>({
    mutationFn: (id) => api.post(`/api/notifications/${id}/dismiss`),
    onSuccess: invalidate,
  });
}

export function useDeleteNotification() {
  const invalidate = useInvalidateNotifications();
  return useMutation<unknown, Error, number>({
    mutationFn: (id) => api.del(`/api/notifications/${id}`, { confirm: true }),
    onSuccess: invalidate,
  });
}

export function useCreateReminder() {
  const invalidate = useInvalidateNotifications();
  return useMutation<{ reminder: Reminder }, Error, Partial<Reminder>>({
    mutationFn: (payload) => api.post("/api/reminders", payload),
    onSuccess: invalidate,
  });
}

export function useUpdateReminder() {
  const invalidate = useInvalidateNotifications();
  return useMutation<{ reminder: Reminder }, Error, { id: number; patch: Partial<Reminder> }>(
    {
      mutationFn: ({ id, patch }) => api.patch(`/api/reminders/${id}`, patch),
      onSuccess: invalidate,
    },
  );
}

export function useDeleteReminder() {
  const invalidate = useInvalidateNotifications();
  return useMutation<unknown, Error, number>({
    mutationFn: (id) => api.del(`/api/reminders/${id}`, { confirm: true }),
    onSuccess: invalidate,
  });
}

export function useSnoozeReminder() {
  const invalidate = useInvalidateNotifications();
  return useMutation<{ reminder: Reminder }, Error, { id: number; minutes: number }>({
    mutationFn: ({ id, minutes }) => api.post(`/api/reminders/${id}/snooze`, { minutes }),
    onSuccess: invalidate,
  });
}

export function useReminderAction() {
  const invalidate = useInvalidateNotifications();
  return useMutation<
    unknown,
    Error,
    { id: number; action: "dismiss" | "complete" }
  >({
    mutationFn: ({ id, action }) => api.post(`/api/reminders/${id}/${action}`),
    onSuccess: invalidate,
  });
}

export function useTickReminders() {
  const invalidate = useInvalidateNotifications();
  return useMutation<{ fired: number; notifications: Notification[] }, Error, void>({
    mutationFn: () => api.post("/api/reminders/tick"),
    onSuccess: invalidate,
  });
}

// ---- settings ---------------------------------------------------------------

export function useSettingsStatus() {
  return useQuery<SettingsStatus, Error>({
    queryKey: qk.status,
    queryFn: () => api.get<SettingsStatus>("/api/settings/status"),
  });
}

export function useResetDatabase() {
  const qc = useQueryClient();
  return useMutation<unknown, Error, void>({
    mutationFn: () => api.post("/api/settings/reset", { confirm: true }),
    onSuccess: () => void qc.invalidateQueries(),
  });
}

export function useSampleData() {
  const qc = useQueryClient();
  return useMutation<
    unknown,
    Error,
    { action: "generate" | "clear"; days?: number }
  >({
    mutationFn: (payload) => api.post("/api/settings/sample-data", payload),
    onSuccess: () => void qc.invalidateQueries(),
  });
}

export function useRestoreBackup() {
  const qc = useQueryClient();
  return useMutation<
    unknown,
    Error,
    { backup: unknown; mode?: "merge" | "replace" }
  >({
    mutationFn: (payload) => api.post("/api/settings/restore", payload),
    onSuccess: () => void qc.invalidateQueries(),
  });
}
