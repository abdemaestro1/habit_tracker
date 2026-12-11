// ---------------------------------------------------------------------------
// API response types — mirror the FastAPI serializers exactly.
// ---------------------------------------------------------------------------

export type TrackingType = "boolean" | "count" | "duration" | "quantity";
export type ScheduleType = "daily" | "weekly";
export type RecordStatus = "completed" | "half_done" | "not_completed" | "skipped";
export type GoalStatus = "not_started" | "in_progress" | "completed" | "paused" | "cancelled";
export type GoalPriority = "low" | "medium" | "high" | "urgent";
/** Habit importance — same four-level scale as goals/milestones. */
export type HabitPriority = GoalPriority;
export type ProgressMode = "manual" | "auto_habits";
export type ReminderType = "once" | "daily" | "weekly" | "monthly" | "before_deadline";
export type ReminderStatus = "pending" | "dismissed" | "completed" | "cancelled";

export interface Category {
  id: number;
  name: string;
}

export interface Habit {
  id: number;
  name: string;
  description: string;
  category_id: number | null;
  category: string | null;
  tracking_type: TrackingType;
  tracking_type_label: string;
  target_value: number | null;
  target_unit: string;
  schedule_type: ScheduleType;
  weekdays: number[];
  schedule_label: string;
  target_label: string;
  priority: HabitPriority;
  priority_label: string;
  /** Optional partitions (e.g. Prayer → Fajr, Dohr, ...). Empty = none. */
  parts: string[];
  created_at: string | null;
  is_archived: boolean;
  is_demo: boolean;
}

export interface HabitRecord {
  id: number;
  habit_id: number;
  date: string;
  status: RecordStatus;
  value: number | null;
  target_value: number | null;
  /** Partition names completed on this day (partitioned habits only). */
  parts_done: string[];
  notes: string;
  created_at: string | null;
  updated_at: string | null;
}

export interface Milestone {
  id: number;
  goal_id: number;
  title: string;
  description: string;
  deadline: string | null;
  is_completed: boolean;
  completed_at: string | null;
  priority: GoalPriority;
  position: number;
  notes: string;
  is_overdue: boolean;
  created_at: string | null;
  updated_at: string | null;
}

export interface GoalMilestoneStats {
  total: number;
  completed: number;
  overdue: number;
  percent: number;
  next: Milestone | null;
}

/** A milestone as returned by GET /api/milestones (goal context attached). */
export interface MilestoneWithGoal extends Milestone {
  goal_title: string;
  goal_status: GoalStatus;
  goal_status_label: string;
  goal_deadline: string | null;
  goal_is_archived: boolean;
}

export interface MilestonesSummary {
  total: number;
  completed: number;
  open: number;
  overdue: number;
  due_soon: number;
  goals: number;
}

export interface MilestonesPayload {
  summary: MilestonesSummary;
  milestones: MilestoneWithGoal[];
}

export interface Goal {
  id: number;
  title: string;
  description: string;
  category_id: number | null;
  category: string | null;
  created_at: string | null;
  start_date: string | null;
  deadline: string | null;
  priority: GoalPriority;
  priority_label: string;
  progress_mode: ProgressMode;
  progress_mode_label: string;
  progress: number;
  manual_progress: number;
  target_value: number | null;
  unit: string;
  status: GoalStatus;
  status_label: string;
  effective_status: string;
  effective_status_label: string;
  is_overdue: boolean;
  notes: string;
  is_archived: boolean;
  milestones?: GoalMilestoneStats;
  habit_ids?: number[];
}

export interface Reminder {
  id: number;
  title: string;
  description: string;
  entity_type: string | null;
  entity_id: number | null;
  reminder_type: ReminderType;
  reminder_type_label: string;
  remind_date: string | null;
  remind_time: string | null;
  repeat_weekday: number | null;
  repeat_day: number | null;
  lead_days: number;
  repeat_until: string | null;
  status: ReminderStatus;
  is_enabled: boolean;
  snooze_until: string | null;
  is_overdue: boolean;
  created_at: string | null;
  updated_at: string | null;
  next_run?: string | null;
}

export interface Notification {
  id: number;
  type: string;
  title: string;
  body: string;
  entity_type: string | null;
  entity_id: number | null;
  reminder_id: number | null;
  created_at: string | null;
  read_at: string | null;
  dismissed_at: string | null;
  is_read: boolean;
}

// ---- dashboard -------------------------------------------------------------

export interface DashboardStats {
  active_habits: number;
  today_scheduled: number;
  today_completed: number;
  today_half: number;
  today_remaining: number;
  today_recorded: number;
  completion_rate: number | null;
  coverage: number | null;
  total_duration_minutes: number;
  avg_duration_minutes: number | null;
  streak_current: number;
  streak_longest: number;
  total_completed: number;
  total_scheduled: number;
  total_not_recorded: number;
  first_day: string;
}

export interface TrendPoint {
  date: string;
  label: string;
  rate: number | null;
  completed: number;
  scheduled: number;
  recorded: number;
}

export interface HeatmapDay {
  date: string;
  rate: number | null;
  completed: number;
  scheduled: number;
}

export interface WeekDay {
  date: string;
  label: string;
  completed: number;
  scheduled: number;
  recorded: number;
  rate: number | null;
}

export interface RecentActivity {
  habit_id: number;
  habit_name: string;
  date: string;
  date_label: string;
  status: RecordStatus;
  status_label: string;
  value: number | null;
  unit: string;
  updated_at: string | null;
  is_demo: boolean;
}

export interface GoalUpcomingDeadline {
  id: number;
  title: string;
  deadline: string;
  days_left: number;
  progress: number;
}

export interface NextMilestone {
  goal_id: number;
  goal_title: string;
  id: number;
  title: string;
  deadline: string | null;
}

export interface GoalsOverview {
  active: number;
  completed: number;
  overdue: number;
  paused: number;
  avg_progress: number | null;
  upcoming_deadlines: GoalUpcomingDeadline[];
  next_milestone: NextMilestone | null;
}

export interface UpcomingReminder {
  reminder_id: number;
  title: string;
  type: ReminderType;
  at: string;
  entity_type: string | null;
  entity_id: number | null;
}

export interface DeadlineIndicator {
  entity_type: string;
  entity_id: number;
  title: string;
  date: string;
  days_left: number;
}

export interface DeadlinesPayload {
  upcoming: DeadlineIndicator[];
  overdue: DeadlineIndicator[];
  upcoming_count: number;
  overdue_count: number;
  horizon: string;
}

export interface Dashboard {
  has_habits: boolean;
  has_data: boolean;
  today: string;
  today_label?: string;
  stats: DashboardStats | null;
  trend: TrendPoint[];
  heatmap: HeatmapDay[];
  heatmap_weeks?: number;
  week: WeekDay[];
  recent: RecentActivity[];
  goals: GoalsOverview;
  upcoming: UpcomingReminder[];
  due_today: UpcomingReminder[];
  deadlines: DeadlinesPayload;
  unread_notifications: number;
}

// ---- tracker ---------------------------------------------------------------

export interface TrackerHistoryDay {
  date: string;
  status: RecordStatus | "not_recorded";
}

export interface TrackerItem {
  habit: Habit;
  scheduled: boolean;
  record: HabitRecord | null;
  history: TrackerHistoryDay[];
}

export interface TrackerDay {
  date: string;
  date_label: string;
  is_today: boolean;
  habits: TrackerItem[];
  statuses: Record<RecordStatus, string>;
}

// ---- statistics / analytics ------------------------------------------------

export interface Period {
  id: string;
  label: string;
  start: string;
  end: string;
}

export interface HabitSummary {
  habit: Habit;
  habit_id: number;
  scheduled: number;
  completed: number;
  half_done: number;
  not_completed: number;
  skipped: number;
  not_recorded: number;
  recorded: number;
  coverage: number | null;
  completion_rate: number | null;
  streak_current: number;
  streak_longest: number;
  duration_minutes: number;
  duration_sessions: number;
  actual_sum: number;
  target_sum: number;
  attainment_rate: number | null;
  daily: { date: string; status: string; value: number | null }[];
}

export interface Totals {
  habits: number;
  scheduled: number;
  completed: number;
  half_done: number;
  not_completed: number;
  skipped: number;
  not_recorded: number;
  recorded: number;
  duration_minutes: number;
  duration_sessions: number;
  actual_sum: number;
  target_sum: number;
  active_days?: number;
  coverage: number | null;
  completion_rate: number | null;
  streaks?: { current: number; longest: number };
}

export interface StatsPayload {
  period: Period;
  totals: Totals;
  habits: HabitSummary[];
  weekday?: { name: string; completed: number; scheduled: number; rate: number | null }[];
}

// ---- analytics --------------------------------------------------------------

export interface CompactPeriodStats {
  label: string;
  start: string;
  end: string;
  scheduled: number;
  completed: number;
  half_done: number;
  not_completed: number;
  skipped: number;
  not_recorded: number;
  recorded: number;
  rate: number | null;
  coverage: number | null;
  duration_minutes: number;
  week_start?: string;
  [key: string]: unknown;
}

export interface AnalyticsPayload {
  period: Period & { kind: string; display: string };
  previous_period: { start: string; end: string; display: string };
  totals: Totals;
  previous_totals: Totals;
  deltas: ReportDeltas;
  habits: HabitSummary[];
  daily: { date: string; completed: number; half_done: number; not_completed: number; skipped: number; not_recorded: number; rate: number | null }[];
  weekday: { name: string; completed: number; half_done?: number; scheduled: number; rate: number | null }[];
  weekly: CompactPeriodStats[];
  monthly: CompactPeriodStats[];
  distribution: {
    name: string;
    completed: number;
    half_done: number;
    not_completed: number;
    skipped: number;
    not_recorded: number;
    rate: number | null;
  }[];
  time_investment: { name: string; minutes: number; sessions: number; avg: number | null }[];
  charts: { trend: TrendPoint[]; heatmap: HeatmapDay[] };
  presets?: { id: string; label: string; kind: string }[];
}

// ---- reports ----------------------------------------------------------------

export interface ReportDeltas extends Record<string, number | null> {
  scheduled: number;
  completed: number;
  half_done: number;
  not_completed: number;
  skipped: number;
  not_recorded: number;
  recorded: number;
  duration_minutes: number;
  active_days: number;
  completion_rate: number | null;
}

export interface ReportHabitBrief {
  name: string;
  category: string | null;
  completion_rate?: number | null;
  completed?: number;
  scheduled?: number;
  [key: string]: unknown;
}

export interface ReportTrend {
  direction: string;
  text: string;
  [key: string]: unknown;
}

/** The report API returns trends as plain strings. */
export type ReportTrendLine = string | ReportTrend;

export interface ReportPayload {
  period: Period & { kind: string; display: string };
  previous_period: { start: string; end: string; display: string };
  totals: Totals;
  previous_totals: Totals;
  deltas: ReportDeltas;
  habits: HabitSummary[];
  best_habits: ReportHabitBrief[];
  lowest_habits: ReportHabitBrief[];
  weekdays: { name: string; completed: number; scheduled: number; rate: number | null }[];
  most_active_weekdays: { name: string; rate: number | null; completed: number; scheduled: number }[];
  trends: ReportTrendLine[];
  charts: {
    trend: TrendPoint[];
    distribution: {
      name: string;
      completed: number;
      half_done: number;
      not_completed: number;
      skipped: number;
      not_recorded: number;
      rate: number | null;
    }[];
    heatmap: HeatmapDay[];
    weekday: { name: string; completed: number; half_done?: number; scheduled: number; rate: number | null }[];
  };
  generated_at: string;
}

export const PERIOD_PRESETS: { id: string; label: string }[] = [
  { id: "today", label: "Today" },
  { id: "last_7_days", label: "Last 7 days" },
  { id: "this_week", label: "This week" },
  { id: "last_week", label: "Last week" },
  { id: "this_month", label: "This month" },
  { id: "last_month", label: "Last month" },
  { id: "last_30_days", label: "Last 30 days" },
];

export interface CalendarEvent {
  id: string;
  type: string;
  title: string;
  date: string;
  time?: string | null;
  status?: string;
  entity_type?: string | null;
  entity_id?: number | null;
  color?: string | null;
  // Optional context the API attaches per event type — used by the calendar's
  // detail / day-summary modals.
  habit_id?: number;
  category?: string | null;
  recorded?: boolean;
  value?: number | null;
  goal_id?: number;
  goal_title?: string;
  milestone_id?: number;
  reminder_id?: number;
  overdue?: boolean;
}

export interface CalendarPayload {
  start: string;
  end: string;
  events: CalendarEvent[];
  event_types: string[];
  counts?: Record<string, number>;
}

export interface Insight {
  kind: string;
  text: string;
  numbers: Record<string, unknown>;
  severity: "info" | "warning" | "error";
}

export interface InsightsPayload {
  period: Period;
  previous_period?: { start: string; end: string };
  insights: Insight[];
  note?: string;
  generated_at: string;
}

export interface SettingsStatus {
  habits: number;
  records: number;
  categories: number;
  archived: number;
  demo: boolean;
}

// ---- errors ----------------------------------------------------------------

/** Legacy Flask error contract: {"errors": ["..."]} */
export interface ApiErrorBody {
  errors: string[];
}
