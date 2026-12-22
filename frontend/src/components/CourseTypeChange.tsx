import { useCallback, useEffect, useState } from "react";
import { Clock } from "lucide-react";
import { api, baht, fmtQuota, STATUS_LABEL, type Attendance, type Course, type CourseTypeChange, type CourseTypePreview } from "@/lib/api";
import { fmtDateTime, fmtThaiDate, THAI_MONTHS } from "@/lib/time";
import { EditAttendanceDialog } from "@/components/AttendanceDialogs";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Table, TBody, THead, Td, Th } from "@/components/ui/table";
import { cn } from "@/lib/utils";

const monthLabel = (m: string) => `${THAI_MONTHS[Number(m.slice(5)) - 1]} ${Number(m.slice(0, 4)) + 543}`;
const signed = (n: number) => (n > 0 ? `+${baht(n)}` : n < 0 ? `−${baht(-n)}` : "0");
const tone = (n: number) => (n > 0 ? "text-emerald-700" : n < 0 ? "text-red-600" : "text-muted-foreground");

/** Before switching make-up allowed <-> no make-up: which earned-revenue figures change, then Confirm / Cancel. */
export function CourseTypeConfirmDialog({ course, noMakeup, onCancel, onConfirm }: {
  course: Course; noMakeup: boolean; onCancel: () => void; onConfirm: () => Promise<void>;
}) {
  const [p, setP] = useState<CourseTypePreview | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [fixing, setFixing] = useState<Attendance | null>(null);
  const load = useCallback(() => {
    api<CourseTypePreview>(`/api/courses/${course.id}/type-preview?no_makeup=${noMakeup}`).then(setP).catch((e) => setError((e as Error).message));
  }, [course.id, noMakeup]);
  useEffect(load, [load]);

  async function fix(id: number) {
    try { setFixing(await api<Attendance>(`/api/attendance/${id}`)); } catch (e) { setError((e as Error).message); }
  }
  async function confirm() {
    setBusy(true);
    try { await onConfirm(); } catch (e) { setError((e as Error).message); setBusy(false); }
  }

  const to = noMakeup ? "ไม่ชดเชย (No make-up)" : "ชดเชยได้ (Make-up allowed)";
  return (
    <Dialog open onOpenChange={(o) => !o && onCancel()}>
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle>Change to {noMakeup ? "no make-up" : "make-up allowed"}?</DialogTitle>
          <DialogDescription>
            เปลี่ยน {course.name} เป็นแบบ{to} · นักเรียนที่ยังเรียนคอร์สนี้อยู่ทุกคนเปลี่ยนตามทันที (คนที่ End course แล้วไม่เปลี่ยน) ·
            {noMakeup ? " วันลา/ขาดจะหักโควตาและนับเป็นรายได้" : " วันลา/ขาดได้โควตาคืน ไม่นับเป็นรายได้ และเอาไปเรียนชดเชยได้"}
          </DialogDescription>
        </DialogHeader>
        {!p && !error && <p className="text-sm text-muted-foreground">กำลังคำนวณ…</p>}
        {p && (
          <div className="space-y-4 text-sm">
            <div className="grid grid-cols-3 gap-2">
              <Stat label="Earned revenue (เดิม)">{baht(p.total_before)} ฿</Stat>
              <Stat label="Earned revenue (ใหม่)">{baht(p.total_after)} ฿</Stat>
              <Stat label="Change"><span className={tone(p.total_diff)}>{signed(p.total_diff)} ฿</span></Stat>
            </div>
            {p.records === 0 ? (
              <p className="rounded-md bg-muted p-3 text-muted-foreground">
                ไม่มีวันลา/ขาดที่ต้องคิดใหม่ รายได้ไม่เปลี่ยน{p.students ? ` (นักเรียน ${p.students} คนจะเปลี่ยนเป็นแบบใหม่ ใช้กับการลาครั้งต่อไป)` : ""}
              </p>
            ) : (
              <>
                <div>
                  <div className="mb-1 font-semibold">รายได้ (earned revenue) ต่อเดือนที่เปลี่ยน</div>
                  <p className="mb-1 text-xs text-muted-foreground">รวมทั้งโรงเรียนในเดือนนั้น ตามหน้า Reports</p>
                  <Table>
                    <THead><tr><Th>Month</Th><Th className="text-right">Before</Th><Th className="text-right">After</Th><Th className="text-right">Change</Th></tr></THead>
                    <TBody>
                      {p.months.map((m) => (
                        <tr key={m.month}>
                          <Td>{monthLabel(m.month)}</Td>
                          <Td className="text-right font-mono">{baht(m.before)}</Td>
                          <Td className="text-right font-mono">{baht(m.after)}</Td>
                          <Td className={cn("text-right font-mono", tone(m.diff))}>{signed(m.diff)}</Td>
                        </tr>
                      ))}
                    </TBody>
                  </Table>
                </div>
                <div>
                  <div className="mb-1 font-semibold">ต่อนักเรียน (วันลา/ขาด {p.records} รายการ)</div>
                  <p className="mb-1 text-xs text-muted-foreground">นักเรียนที่เปลี่ยนตามทั้งหมด {p.students} คน · แสดงเฉพาะคนที่มีวันลา/ขาด</p>
                  <Table>
                    <THead><tr><Th>Student</Th><Th className="text-right">ลา/ขาด</Th><Th className="text-right">Quota used</Th><Th className="text-right">Revenue</Th></tr></THead>
                    <TBody>
                      {p.by_student.filter((r) => r.records > 0).map((r) => (
                        <tr key={r.enrollment_id}>
                          <Td>{r.nickname} <span className="text-xs text-muted-foreground">{r.student_code}</span></Td>
                          <Td className="text-right">{r.records}</Td>
                          <Td className="text-right text-xs">
                            {fmtQuota(r.units_before, r.quota_unit)} → <b>{fmtQuota(r.units_after, r.quota_unit)}</b>
                            <div className="text-muted-foreground">{r.units_after > r.units_before ? `หักเพิ่ม ${fmtQuota(r.units_after - r.units_before, r.quota_unit)}` : r.units_after < r.units_before ? `คืน ${fmtQuota(r.units_before - r.units_after, r.quota_unit)}` : "-"}</div>
                          </Td>
                          <Td className={cn("text-right font-mono", tone(r.diff))}>{signed(r.diff)}</Td>
                        </tr>
                      ))}
                    </TBody>
                  </Table>
                </div>
              </>
            )}
            {p.missing_times.length > 0 && (
              <div className="rounded-md border border-amber-300 bg-amber-50 p-3 text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-200">
                <div className="font-semibold">วันลา/ขาดที่ยังไม่มีช่วงเวลา ({p.missing_times.length}) — ยังหักชั่วโมงไม่ได้ (นับ 0)</div>
                <p className="text-xs">ใส่เวลาเริ่ม-จบ แล้วตัวเลขด้านบนจะคำนวณใหม่ หรือบันทึกไปก่อนแล้วค่อยใส่ทีหลังก็ได้ (หักตอนใส่เวลา)</p>
                <ul className="mt-2 space-y-1">
                  {p.missing_times.map((m) => (
                    <li key={m.attendance_id} className="flex items-center justify-between gap-2">
                      <span>{fmtThaiDate(m.attend_date)} · {m.nickname} · {STATUS_LABEL[m.status]}</span>
                      <Button type="button" size="sm" variant="outline" onClick={() => void fix(m.attendance_id)}><Clock className="h-4 w-4" />Add time</Button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
        {error && <p className="text-sm text-destructive">{error}</p>}
        <div className="mt-4 flex justify-end gap-2">
          <Button type="button" variant="outline" onClick={onCancel}>Cancel</Button>
          <Button type="button" disabled={!p || busy} onClick={() => void confirm()}>{busy ? "Saving…" : "Confirm & save"}</Button>
        </div>
        {fixing && <EditAttendanceDialog record={fixing} onClose={() => setFixing(null)} onSaved={() => { setFixing(null); setP(null); load(); }} />}
      </DialogContent>
    </Dialog>
  );
}

function Stat({ label, children }: { label: string; children: React.ReactNode }) {
  return <div className="rounded-md border border-border p-2"><div className="text-xs text-muted-foreground">{label}</div><div className="font-semibold">{children}</div></div>;
}

/** Who switched this course's type, and when. */
export function CourseTypeHistory({ courseId }: { courseId: number }) {
  const [rows, setRows] = useState<CourseTypeChange[]>([]);
  useEffect(() => { api<CourseTypeChange[]>(`/api/courses/${courseId}/type-changes`).then(setRows).catch(() => {}); }, [courseId]);
  if (!rows.length) return null;
  return (
    <ul className="mt-1 space-y-0.5 text-xs text-muted-foreground">
      {rows.slice(0, 5).map((r) => (
        <li key={r.id}>
          {fmtDateTime(r.changed_at)} · {r.changed_by_name ?? "-"} เปลี่ยนเป็น{r.no_makeup ? "ไม่ชดเชย" : "ชดเชยได้"}
          {" "}(นักเรียน {r.students} คน, รายได้ {signed(r.earned_change)} ฿)
        </li>
      ))}
    </ul>
  );
}
