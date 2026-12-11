// ---------------------------------------------------------------------------
// `cn()` — the shadcn convention: class names are merged, never concatenated,
// so a caller's override always wins over a component's own defaults.
// ---------------------------------------------------------------------------

import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}
