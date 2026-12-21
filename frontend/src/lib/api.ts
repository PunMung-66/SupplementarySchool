export type Role = "admin" | "staff" | "teacher";
export interface User { id: number; username: string; display_name: string; role: Role; is_active: boolean }
export interface Card { id: number; student_id: number; qr_token: string; issued_at: string; revoked_at: string | null; issued_by: number }
export interface Student {
  id: number; student_code: string; nickname: string; first_name: string; last_name: string | null;
  grade: string | null; school: string | null; parent_name: string | null; parent_phone: string | null;
  status: "active" | "inactive"; note: string | null; has_photo: boolean; photo_url: string | null;
  active_card: Card | null; created_at: string; updated_at: string;
}
export type AttStatus = "present" | "leave" | "absent";
export interface Attendance {
  id: number; student_id: number; attend_date: string; status: AttStatus; method: "qr" | "manual";
  check_in_at: string | null; check_out_at: string | null; billable_hours: number | null; fee: number | null;
  note: string | null; created_by: number; created_at: string; forgot_checkout: boolean; edited: boolean;
  student_code: string | null; student_nickname: string | null; student_name: string | null;
}
export interface ScanResult {
  action: "check_in" | "check_out" | "duplicate" | "already_checked_out";
  message: string; student: Student; attendance: Attendance;
}
export interface DaySummary { date: string; present: number; leave: number; absent: number; forgot_checkout: number }
export interface MonthSummary { year: number; month: number; days: DaySummary[]; total_present: number }
export interface DayDetail extends DaySummary { records: Attendance[] }
export interface StudentMonth { student: Student; year: number; month: number; days_present: number; total_hours: number; records: Attendance[] }
export interface AttendanceEdit {
  id: number; attendance_id: number; field: string; old_value: string | null; new_value: string | null;
  reason: string; edited_by: number; edited_by_name: string | null; edited_at: string;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

function detailMessage(body: unknown, fallback: string): string {
  const d = (body as { detail?: unknown })?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d) && d.length) {
    const first = d[0] as { msg?: string };
    return first.msg?.replace(/^Value error, /, "") ?? fallback;
  }
  return fallback;
}

export async function api<T>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, headers, ...rest } = init;
  const res = await fetch(path, {
    credentials: "same-origin",
    ...rest,
    headers: { ...(json !== undefined ? { "Content-Type": "application/json" } : {}), ...headers },
    body: json !== undefined ? JSON.stringify(json) : rest.body,
  });
  if (!res.ok) {
    let body: unknown = null;
    try { body = await res.json(); } catch { /* ignore */ }
    if (res.status === 401 && !path.startsWith("/api/auth/")) window.dispatchEvent(new Event("km:unauthorized"));
    throw new ApiError(res.status, detailMessage(body, `เกิดข้อผิดพลาด (${res.status})`));
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const STATUS_LABEL: Record<AttStatus, string> = { present: "มาเรียน", leave: "ลา", absent: "ขาด" };
export const FIELD_LABEL: Record<string, string> = {
  status: "สถานะ", check_in_at: "เวลาเข้า", check_out_at: "เวลาออก", billable_hours: "ชั่วโมงที่คิด", note: "หมายเหตุ",
};
