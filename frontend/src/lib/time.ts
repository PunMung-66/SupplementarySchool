export const TZ = "Asia/Bangkok";

/** "HH:MM" in Bangkok time from an ISO UTC string. */
export function fmtTime(iso: string | null | undefined): string {
  if (!iso) return "-";
  return new Intl.DateTimeFormat("th-TH", { timeZone: TZ, hour: "2-digit", minute: "2-digit", hour12: false }).format(new Date(iso));
}

/** "YYYY-MM-DDTHH:MM" (Bangkok local, for <input type=datetime-local>) from ISO UTC. */
export function toLocalInput(iso: string | null | undefined): string {
  if (!iso) return "";
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false,
  }).formatToParts(new Date(iso));
  const g = (t: string) => parts.find((p) => p.type === t)?.value ?? "";
  const hour = g("hour") === "24" ? "00" : g("hour");
  return `${g("year")}-${g("month")}-${g("day")}T${hour}:${g("minute")}`;
}

/** Today's date (YYYY-MM-DD) in Bangkok. */
export function todayBkk(now: Date = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit" }).format(now);
}

export const THAI_MONTHS = ["มกราคม", "กุมภาพันธ์", "มีนาคม", "เมษายน", "พฤษภาคม", "มิถุนายน", "กรกฎาคม", "สิงหาคม", "กันยายน", "ตุลาคม", "พฤศจิกายน", "ธันวาคม"];
export const THAI_WEEKDAYS = ["อา", "จ", "อ", "พ", "พฤ", "ศ", "ส"];

/** "2026-12-21" -> "21/12/2569" (DD/MM/YYYY, Buddhist year) — the one date format used everywhere. */
export function fmtThaiDate(d: string | null | undefined): string {
  if (!d) return "-";
  const [y, m, day] = d.slice(0, 10).split("-").map(Number);
  if (!y || !m || !day) return "-";
  return `${String(day).padStart(2, "0")}/${String(m).padStart(2, "0")}/${y + 543}`;
}

/** ISO timestamp (UTC) -> Bangkok date in DD/MM/YYYY (Buddhist year). */
export function fmtDateOf(iso: string | null | undefined): string {
  return iso ? fmtThaiDate(todayBkk(new Date(iso))) : "-";
}

/** ISO timestamp -> "21/12/2569 16:05". */
export function fmtDateTime(iso: string | null | undefined): string {
  return iso ? `${fmtDateOf(iso)} ${fmtTime(iso)}` : "-";
}

/** Parse what staff type: "21/12/2569", "21/12/2026", "21-12-69", "2026-12-21" -> "2026-12-21" (or null).
 *  Years above 2400 are Buddhist; two-digit years are Buddhist (69 -> 2569). */
export function parseThaiDate(text: string): string | null {
  const t = text.trim();
  let d: number, m: number, y: number;
  const iso = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(t);
  const dmy = /^(\d{1,2})[/.-](\d{1,2})[/.-](\d{2}|\d{4})$/.exec(t);
  if (iso) [y, m, d] = [Number(iso[1]), Number(iso[2]), Number(iso[3])];
  else if (dmy) [d, m, y] = [Number(dmy[1]), Number(dmy[2]), Number(dmy[3])];
  else return null;
  if (y < 100) y += 2500;
  if (y > 2400) y -= 543;
  const dt = new Date(Date.UTC(y, m - 1, d));
  if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== m - 1 || dt.getUTCDate() !== d) return null;
  return dt.toISOString().slice(0, 10);
}

/** Month grid: leading nulls for weekday offset (Sunday first), then YYYY-MM-DD strings. */
export function monthGrid(year: number, month: number): (string | null)[] {
  const first = new Date(Date.UTC(year, month - 1, 1)).getUTCDay();
  const days = new Date(Date.UTC(year, month, 0)).getUTCDate();
  const cells: (string | null)[] = Array(first).fill(null);
  for (let d = 1; d <= days; d++) cells.push(`${year}-${String(month).padStart(2, "0")}-${String(d).padStart(2, "0")}`);
  return cells;
}

/** 0=Monday .. 6=Sunday (same as the backend) */
export const WEEKDAYS_MON = ["จันทร์", "อังคาร", "พุธ", "พฤหัสบดี", "ศุกร์", "เสาร์", "อาทิตย์"];

export function addDays(day: string, n: number): string {
  const d = new Date(`${day}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

/** Monday of the week containing `day` (YYYY-MM-DD). */
export function weekStart(day: string): string {
  const wd = (new Date(`${day}T00:00:00Z`).getUTCDay() + 6) % 7;
  return addDays(day, -wd);
}

export function hoursLabel(h: number | null | undefined): string {
  if (h == null) return "-";
  return `${Number.isInteger(h) ? h : h.toFixed(1)} ชม.`;
}
