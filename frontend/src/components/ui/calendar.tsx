"use client";

// ---------------------------------------------------------------------------
// Calendar — a react-day-picker wrapper in the shadcn shape (DayPicker +
// a full `classNames` map + a custom Chevron), restyled with ActionLog's own
// design tokens so it matches every other control in the app.
//
// Notes
//  * react-day-picker v10 ships its own stylesheet; we deliberately do NOT
//    import it — every visual is expressed through `classNames` here, so no
//    global `.rdp-*` rules leak into the rest of the app.
//  * Day cells are `<td>`s carrying `data-selected` / `data-today` / …, so the
//    button inside is styled with a descendant selector.
//  * Every button DayPicker renders already has `type="button"` — safe inside
//    our <form>-based modals.
// ---------------------------------------------------------------------------

import {
  DayPicker,
  getDefaultClassNames,
  type ChevronProps,
  type DayPickerProps,
} from "react-day-picker";
import { cn } from "@/lib/utils";

export type { DayPickerProps };

const CHEVRON_PATH: Record<string, string> = {
  up: "M6 15l6-6 6 6",
  down: "M6 9l6 6 6-6",
  left: "M15 18l-6-6 6-6",
  right: "M9 18l6-6-6-6",
};

export function Calendar({ className, classNames, ...props }: DayPickerProps) {
  const base = getDefaultClassNames();

  return (
    <DayPicker
      showOutsideDays
      {...props}
      className={cn("w-fit select-none", className)}
      components={{ Chevron: CalendarChevron, ...props.components }}
      classNames={{
        root: cn("w-fit", base.root),
        months: cn("relative flex flex-col", base.months),
        month: cn("flex w-full flex-col", base.month),
        nav: cn("flex w-full items-center justify-between gap-1", base.nav),
        button_previous: cn(
          "btn btn-ghost btn-sm size-8 p-0",
          base.button_previous,
        ),
        button_next: cn("btn btn-ghost btn-sm size-8 p-0", base.button_next),
        month_caption: cn(
          "flex h-9 items-center justify-center px-9",
          base.month_caption,
        ),
        caption_label: cn("text-sm font-bold", base.caption_label),
        dropdowns: cn("flex items-center justify-center gap-1.5", base.dropdowns),
        dropdown_root: cn(
          "relative rounded-md border border-[var(--line-strong)]",
          base.dropdown_root,
        ),
        dropdown: cn(
          "absolute inset-0 w-full cursor-pointer bg-[var(--input-bg)] text-[var(--foreground)]",
          base.dropdown,
        ),
        month_grid: cn("w-full border-collapse", base.month_grid),
        weekdays: cn(base.weekdays),
        weekday: cn(
          "pb-1 text-center text-[0.66rem] font-bold uppercase tracking-wide text-[var(--faint)]",
          base.weekday,
        ),
        weeks: cn(base.weeks),
        week: cn(base.week),
        day: cn("p-0 text-center align-middle", base.day),
        day_button: cn(
          "mx-auto flex size-8 cursor-pointer items-center justify-center rounded-full",
          "text-[0.8rem] font-medium tabular-nums text-[var(--foreground)]",
          "transition-colors hover:bg-[var(--surface-2)]",
          base.day_button,
        ),
        today: cn("[&>button]:font-bold [&>button]:text-[var(--brand)]", base.today),
        selected: cn(
          "[&>button]:bg-[var(--brand)] [&>button]:text-[var(--brand-fg)]",
          "hover:[&>button]:bg-[var(--brand-strong)]",
          base.selected,
        ),
        range_start: cn(
          "[&>button]:rounded-r-none [&>button]:bg-[var(--brand)] [&>button]:text-[var(--brand-fg)]",
          base.range_start,
        ),
        range_end: cn(
          "[&>button]:rounded-l-none [&>button]:bg-[var(--brand)] [&>button]:text-[var(--brand-fg)]",
          base.range_end,
        ),
        range_middle: cn(
          "[&>button]:rounded-none [&>button]:bg-[var(--brand-soft)]",
          base.range_middle,
        ),
        outside: cn("text-[var(--faint)] opacity-60", base.outside),
        disabled: cn("opacity-40", base.disabled),
        focused: cn(
          "[&>button]:ring-2 [&>button]:ring-[var(--brand)]",
          base.focused,
        ),
        hidden: cn("invisible", base.hidden),
        ...classNames,
      }}
    />
  );
}

/** DayPicker hands the chevron its own props — keep the SVG contract. */
function CalendarChevron({
  className,
  size = 18,
  orientation = "left",
}: ChevronProps) {
  return (
    <svg
      className={cn("shrink-0", className)}
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden
    >
      <path d={CHEVRON_PATH[orientation] ?? CHEVRON_PATH.left} />
    </svg>
  );
}
