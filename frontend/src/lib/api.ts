export type Role = "admin" | "staff" | "teacher";
export interface User { id: number; username: string; display_name: string; role: Role; is_active: boolean; teacher_id: number | null }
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
  enrollment_id: number | null; makeup_for_id: number | null; session_id: number | null; teacher_id: number | null;
  course_name: string | null; quota_unit: QuotaUnit | null; quota_remaining: number | null; quota_status: PackageStatus | null;
  /** true = "pay per visit" (no package, a fee instead) */
  pay_per_visit: boolean;
  /** present, no course and not pay-per-visit yet: staff still has to pick */
  unassigned: boolean;
  teacher_name: string | null;
  /** hours beyond what was left on the course: charged per visit (fee), the course stays at 0 */
  overflow_hours: number | null;
  deduct_hours?: number | null; no_makeup?: boolean;
  /** per-visit charge (fee > 0): paid so far and state */
  fee_paid: number | null;
  fee_state: PayStatus | null;
  /** "Multiple teachers": who taught which part (empty = teacher_id taught all of it) */
  teachers?: TeacherPart[];
}
export interface TeacherPart { teacher_id: number; teacher_name: string | null; start_at: string; end_at: string; hours: number }
export interface ScanResult {
  action: "check_in" | "check_out" | "duplicate" | "already_checked_out";
  message: string; student: Student; attendance: Attendance; quota: Enrollment | null; warnings: string[];
  /** the student's usable courses today (for the course picker) */
  options: Enrollment[];
}
export interface DaySummary { date: string; present: number; leave: number; absent: number; forgot_checkout: number }
export interface MonthSummary { year: number; month: number; days: DaySummary[]; total_present: number }
export interface DayDetail extends DaySummary { records: Attendance[] }
export interface StudentMonth { student: Student; year: number; month: number; days_present: number; total_hours: number; records: Attendance[] }
export interface AttendanceEdit {
  id: number; attendance_id: number; field: string; old_value: string | null; new_value: string | null;
  reason: string; edited_by: number; edited_by_name: string | null; edited_at: string;
}

export type QuotaUnit = "session" | "hour";
export type PackageStatus = "active" | "low" | "used_up" | "expired" | "ended";
export interface Course {
  id: number; name: string; subject: string | null; level: string | null; price: number;
  quota_unit: QuotaUnit; quota_amount: number; valid_days: number | null; absent_deducts: boolean; no_makeup: boolean; is_active: boolean;
  teacher_id: number | null; teacher_name: string | null;
}
export interface RemoveResult { deleted: boolean; archived: boolean; message: string }
export interface Enrollment {
  id: number; student_id: number; course_id: number; quota_total: number; price: number;
  purchased_at: string; expires_at: string | null; note: string | null; class_id: number | null; class_label: string | null;
  course_name: string; subject: string | null; quota_unit: QuotaUnit; remaining: number; used: number; status: PackageStatus;
  student_code: string | null; student_nickname: string | null;
  unit_price: number; paid_total: number; refunded: number; outstanding: number; pay_status: PayStatus;
  paid_units: number; uncovered_units: number; uncovered_value: number;
  teacher_id: number | null; teacher_name: string | null; is_archived: boolean; ended_at: string | null;
  no_makeup: boolean;
}
export interface EndCourse {
  enrollment_id: number; course_name: string; price: number; paid: number; used_units: number; unit: QuotaUnit;
  unit_price: number; used_value: number; quota_total: number; remaining: number; refund: number; owed: number; ended: boolean;
}
export type PayStatus = "paid" | "partial" | "unpaid";
export const PAY_STATUS: Record<PayStatus, { label: string; variant: "success" | "warning" | "danger" }> = {
  paid: { label: "จ่ายครบ", variant: "success" },
  partial: { label: "ผ่อนอยู่", variant: "warning" },
  unpaid: { label: "ยังไม่จ่าย", variant: "danger" },
};
export type PayMethod = "cash" | "transfer" | "other";
export const PAY_METHOD: Record<PayMethod, string> = { cash: "เงินสด", transfer: "โอน", other: "อื่น ๆ" };
export interface Payment {
  id: number; enrollment_id: number | null; attendance_id: number | null; amount: number; paid_at: string; method: PayMethod | null; note: string | null;
  received_by: number; received_by_name: string | null; created_at: string;
  voided_at: string | null; voided_by_name: string | null; void_reason: string | null;
}
export interface UsageCoverage {
  attendance_id: number; attend_date: string; units: number; cumulative: number; value: number; covered_units: number;
  state: PayStatus;
}
export interface Coverage { enrollment: Enrollment; payments: Payment[]; usage: UsageCoverage[]; prepaid_units: number }
/** A per-visit charge: a pay-per-visit check-in, or the hours of a course check-in beyond the course. */
export interface VisitCharge {
  attendance_id: number; student_id: number; date: string; course_name: string | null; hours: number | null;
  overflow_hours: number | null; fee: number; paid: number; outstanding: number; state: PayStatus; last_paid_at: string | null;
}
export interface VisitPayments { charge: VisitCharge; payments: Payment[] }
export interface PaymentBoardRow {
  student_id: number; student_code: string; nickname: string; full_name: string; student_status: "active" | "inactive";
  price: number; paid: number; outstanding: number; uncovered_value: number; last_paid_at: string | null;
  state: PayStatus; studied_today_unpaid: boolean; packages: Enrollment[]; visits: VisitCharge[];
}
export interface Outstanding {
  student_id: number; student_code: string; nickname: string; outstanding: number; uncovered_value: number; packages: Enrollment[];
  visits: VisitCharge[];
}
export interface LedgerRow {
  id: number; enrollment_id: number; delta: number; reason: "purchase" | "attend" | "adjust" | "refund";
  attendance_id: number | null; note: string | null; created_by: number; created_by_name: string | null;
  created_at: string; attend_date: string | null; balance: number; amount: number | null;
}

export const UNIT_LABEL: Record<QuotaUnit, string> = { session: "ครั้ง", hour: "ชม." };
export const PACKAGE_STATUS: Record<PackageStatus, { label: string; variant: "success" | "warning" | "danger" | "muted" }> = {
  active: { label: "ใช้งานได้", variant: "success" },
  low: { label: "ใกล้หมด", variant: "warning" },
  used_up: { label: "หมดแล้ว", variant: "danger" },
  expired: { label: "หมดอายุ", variant: "muted" },
  ended: { label: "จบคอร์สแล้ว", variant: "muted" },
};
export const LEDGER_REASON: Record<LedgerRow["reason"], string> = { purchase: "ซื้อแพ็กเกจ", attend: "เรียน", adjust: "ปรับยอด", refund: "คืนเงิน" };

export function fmtQuota(n: number | null | undefined, unit: QuotaUnit | null | undefined): string {
  if (n == null) return "-";
  return `${Number.isInteger(n) ? n : n.toFixed(1)} ${unit ? UNIT_LABEL[unit] : ""}`.trim();
}

export interface Teacher { id: number; name: string; phone: string | null; pay_type: "hour" | "session"; pay_rate: number; is_active: boolean }
export interface Room { id: number; name: string; capacity: number | null }
export interface SchoolClass {
  id: number; name: string | null; course_id: number; teacher_id: number; room_id: number | null; weekday: number;
  start_time: string; end_time: string; start_date: string; end_date: string | null;
  label: string; course_name: string; teacher_name: string; room_name: string | null; student_count: number;
  conflicts: string[];
}
export interface CourseBoardRow {
  course_id: number | null; course_name: string; teacher_name: string | null;
  active_students: number; checkins_today: number; checkins_month: number; hours_month: number;
  low: number; used_up_or_expired: number; unpaid: number;
}
export interface SchoolSettings { visit_rate: number }

export interface RevenueLine {
  date: string; kind: "payment" | "fee" | "refund"; amount: number; student_id: number; student_code: string; nickname: string;
  course_name: string | null; teacher_name: string | null; ref_id: number; note: string | null;
}
interface ProfitFields { earned: number; teacher_pay: number; hours: number; profit: number; profit_per_hour: number | null }
export interface RevenueGroup extends ProfitFields { key: string; payments: number; fees: number; refunds: number; net: number; count: number }
export interface Revenue extends ProfitFields {
  start: string; end: string; payments: number; fees: number; refunds: number; net: number; outstanding: number;
  by_day: RevenueGroup[]; by_course: RevenueGroup[]; by_teacher: RevenueGroup[]; lines: RevenueLine[]; debtors: Outstanding[];
}
/** One line per check-in the teacher taught. */
export interface PayLine {
  date: string; attendance_id: number; student_id: number; student_code: string; nickname: string; course_name: string | null;
  check_in: string | null; check_out: string | null; hours: number | null; amount: number; note: string | null; paid: boolean;
}
export interface PayAdjustment {
  id: number; teacher_id: number; year: number; month: number; amount: number; reason: string; created_by_name: string | null;
  created_at: string; voided_at: string | null; voided_by_name: string | null; void_reason: string | null;
}
export interface TeacherPay {
  teacher_id: number; name: string; pay_type: "hour" | "session"; pay_rate: number; checkins: number; hours: number;
  base: number; adjustments_total: number; total: number; lines: PayLine[]; adjustments: PayAdjustment[];
}
export interface PayReport { year: number; month: number; until: string; teachers: TeacherPay[]; total: number }
export interface MissingFee {
  attendance_id: number; attend_date: string; student_id: number; student_code: string; nickname: string;
  check_in_at: string | null; billable_hours: number | null;
}
export interface MoneySummary {
  year: number; month: number; payments: number; fees: number; refunds: number; net: number;
  earned: number; teacher_pay: number; profit: number; outstanding: number;
}
export const REVENUE_KIND: Record<RevenueLine["kind"], string> = { payment: "รับชำระค่าคอร์ส", fee: "ค่าเรียนรายครั้ง", refund: "คืนเงิน" };
export interface CourseRevenueRow {
  course: string; students: number; checkins: number; hours: number; earned: number; teacher_pay: number; net: number;
}
export interface CourseRevenue { start: string; end: string; rows: CourseRevenueRow[]; total: CourseRevenueRow }
export interface CheckinRow {
  attendance_id: number; date: string; student_id: number; student_code: string; nickname: string; course_name: string;
  kind: "package" | "visit"; teacher_name: string | null; hours: number | null; units: number; unit: QuotaUnit | null;
  amount: number; pay_state: PayStatus;
}
export interface CheckinReport { start: string; end: string; rows: CheckinRow[]; total: number; unpaid_total: number }
export const ROLE_LABEL: Record<Role, string> = { admin: "เจ้าของ / ผู้ดูแล", staff: "เจ้าหน้าที่", teacher: "ครู" };

export function baht(n: number): string {
  return n.toLocaleString("th-TH", { minimumFractionDigits: 0, maximumFractionDigits: 2 });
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
  enrollment_id: "คอร์ส", fee: "ค่าเรียน (รายครั้ง)", pay_per_visit: "จ่ายรายครั้ง", makeup_for_id: "ชดเชยของวันลา", teacher_id: "ครูผู้สอน",
};

/** what switching a course between make-up allowed / no make-up (ไม่ชดเชย) changes */
export interface CourseTypePreview {
  course_id: number; no_makeup: boolean; students: number; records: number;
  months: { month: string; before: number; after: number; diff: number }[];
  by_student: { enrollment_id: number; student_id: number; student_code: string; nickname: string; quota_unit: QuotaUnit;
    records: number; units_before: number; units_after: number; revenue_before: number; revenue_after: number; diff: number }[];
  total_before: number; total_after: number; total_diff: number;
  missing_times: { attendance_id: number; student_id: number; nickname: string; attend_date: string; status: AttStatus }[];
}
export interface CourseTypeChange {
  id: number; no_makeup: boolean; students: number; records: number; earned_change: number;
  changed_by_name: string | null; changed_at: string;
}

// ---------- Clean up (admin) ----------
export type CleanupState = "done" | "studying" | "owing" | "open";
export interface CleanupRow {
  enrollment_id: number; student_id: number; student_code: string | null; nickname: string | null;
  status: PackageStatus; state: CleanupState; reason: string; owed: number;
}
export interface CleanupCourse {
  course_id: number; name: string; is_archived: boolean; students: number; done_students: number; blocking_students: number;
  enrollments: number; checkins: number; payments: number; cash: number; classes: number;
  first_date: string | null; last_date: string | null; purgeable: boolean; blockers: string[]; rows: CleanupRow[];
}
export interface CoursePurge {
  id: number; course_id: number; course_name: string; students: number; enrollments: number; checkins: number; payments: number;
  cash: number; earned: number; first_date: string | null; last_date: string | null; backup_file: string | null;
  excel_file: string | null; purged_by: number; purged_by_name: string | null; purged_at: string;
}
export interface PurgeResult { purges: CoursePurge[]; backup_file: string | null; excel_file: string | null; message: string }
/** What the admin types to delete: the course name, or "ลบ N คอร์ส" for several (same rule as the API). */
export function purgeConfirmText(names: string[]): string {
  return names.length === 1 ? names[0] : `ลบ ${names.length} คอร์ส`;
}
