import { useEffect, useState } from "react";
import { api, fmtQuota, type Attendance, type Enrollment, type Teacher } from "@/lib/api";
import { notifyAttendanceChanged } from "@/lib/unassigned";
import { useFeedback } from "@/components/feedback";
import { Input, Select } from "@/components/ui/input";
import { cn } from "@/lib/utils";

/** Which course a check-in uses (or pay-per-visit), and who taught it. Every change is saved at once:
 *  choosing a course deducts it, switching moves the deduction, pay-per-visit deducts nothing and sets a fee. */
export function CourseAssign({ rec, options, teachers, onSaved, compact }: {
  rec: Attendance; options: Enrollment[]; teachers: Teacher[]; onSaved: (rec: Attendance) => void; compact?: boolean;
}) {
  const { toast } = useFeedback();
  const [busy, setBusy] = useState(false);
  const [fee, setFee] = useState(rec.fee == null ? "" : String(rec.fee));
  useEffect(() => setFee(rec.fee == null ? "" : String(rec.fee)), [rec.fee]);

  async function patch(body: Record<string, unknown>) {
    setBusy(true);
    try {
      const out = await api<Attendance>(`/api/attendance/${rec.id}`, { method: "PATCH", json: body });
      onSaved(out);
      notifyAttendanceChanged();
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(false);
    }
  }
  // keep the current course selectable even when it is no longer "usable" (e.g. used up by this very visit)
  const opts = rec.enrollment_id && !options.some((o) => o.id === rec.enrollment_id)
    ? [{ id: rec.enrollment_id, course_name: rec.course_name ?? "คอร์สเดิม", remaining: rec.quota_remaining, quota_unit: rec.quota_unit } as Enrollment, ...options]
    : options;
  const teacherKnown = rec.teacher_id == null || teachers.some((t) => t.id === rec.teacher_id);

  return (
    <div className={cn("flex flex-wrap items-center gap-2", compact ? "text-xs" : "text-sm")}>
      <Select aria-label="Course" value={rec.enrollment_id ?? ""} disabled={busy || rec.pay_per_visit}
        className={cn(compact ? "h-8 w-48 text-xs" : "w-64", rec.unassigned && "border-amber-500 ring-2 ring-amber-300")}
        onChange={(e) => e.target.value && void patch({ enrollment_id: Number(e.target.value) })}>
        <option value="">{rec.pay_per_visit ? "— (รายครั้ง) —" : "— เลือกคอร์ส —"}</option>
        {opts.map((o) => <option key={o.id} value={o.id}>{o.course_name}{o.remaining != null ? ` · เหลือ ${fmtQuota(o.remaining, o.quota_unit)}` : ""}</option>)}
      </Select>
      <label className="flex items-center gap-1.5 whitespace-nowrap">
        <input type="checkbox" checked={rec.pay_per_visit} disabled={busy}
          onChange={(e) => void patch({ pay_per_visit: e.target.checked })} />
        Pay per visit (รายครั้ง)
      </label>
      {rec.pay_per_visit && (
        <label className="flex items-center gap-1 whitespace-nowrap">
          Fee
          <Input aria-label="Fee" type="number" min={0} value={fee} disabled={busy} placeholder="คิดตอนสแกนออก"
            className={compact ? "h-8 w-24 text-xs" : "w-28"} onChange={(e) => setFee(e.target.value)}
            onBlur={() => { const v = fee === "" ? null : Number(fee); if (v !== rec.fee) void patch({ fee: v }); }} />
          ฿
        </label>
      )}
      <Select aria-label="Teacher" value={rec.teacher_id ?? ""} disabled={busy} className={compact ? "h-8 w-32 text-xs" : "w-40"}
        onChange={(e) => void patch({ teacher_id: e.target.value ? Number(e.target.value) : null })}>
        <option value="">— ครู —</option>
        {!teacherKnown && <option value={rec.teacher_id!}>{rec.teacher_name ?? "ครูเดิม"}</option>}
        {teachers.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
      </Select>
    </div>
  );
}

/** A student's courses that can be used today (for pickers outside the scan screen). */
export function useUsableCourses(studentId: number | null): Enrollment[] {
  const [list, setList] = useState<Enrollment[]>([]);
  useEffect(() => {
    if (!studentId) { setList([]); return; }
    api<Enrollment[]>(`/api/students/${studentId}/enrollments`)
      .then((xs) => setList(xs.filter((e) => !e.is_archived && (e.status === "active" || e.status === "low"))))
      .catch(() => setList([]));
  }, [studentId]);
  return list;
}
