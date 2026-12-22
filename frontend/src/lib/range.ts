import { addDays, todayBkk } from "./time";

export type RangePreset = "today" | "yesterday" | "this_month" | "last_month" | "this_year" | "custom";
export const RANGE_LABEL: Record<RangePreset, string> = {
  today: "Today", yesterday: "Yesterday", this_month: "This month", last_month: "Last month", this_year: "This year", custom: "Custom",
};

/** [start, end] (inclusive, Bangkok dates) for a preset. Exported for tests. */
export function presetRange(preset: Exclude<RangePreset, "custom">, today = todayBkk()): [string, string] {
  const y = Number(today.slice(0, 4));
  const m = Number(today.slice(5, 7));
  const first = (yy: number, mm: number) => `${yy}-${String(mm).padStart(2, "0")}-01`;
  if (preset === "today") return [today, today];
  if (preset === "yesterday") { const d = addDays(today, -1); return [d, d]; }
  if (preset === "this_year") return [`${y}-01-01`, `${y}-12-31`];
  const [yy, mm] = preset === "this_month" ? [y, m] : m === 1 ? [y - 1, 12] : [y, m - 1];
  const next = mm === 12 ? first(yy + 1, 1) : first(yy, mm + 1);
  return [first(yy, mm), addDays(next, -1)];
}
