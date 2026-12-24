import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { useFormDraft } from "@/lib/draft";
import { DraftNote } from "@/components/DraftNote";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, Camera, CircleStop, History, Pencil, Plus, SlidersHorizontal, Trash2, Upload, Wallet } from "lucide-react";
import { CameraCaptureDialog } from "@/components/CameraCapture";
import {
  api, baht, fmtQuota, LEDGER_REASON, PAY_METHOD, PAY_STATUS, STATUS_LABEL, UNIT_LABEL,
  type Coverage, type PayMethod, type Course, type EndCourse, type Enrollment, type LedgerRow, type Student, type StudentMonth,
} from "@/lib/api";
import { fmtDateOf, fmtDateTime, fmtThaiDate, fmtTime, hoursLabel, THAI_MONTHS, todayBkk } from "@/lib/time";
import { useFeedback } from "@/components/feedback";
import { StudentFormDialog } from "@/pages/StudentsPage";
import { PaymentActions } from "@/components/PaymentActions";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { checkRequired, DateInput, Field, Input, RequiredNote, Select } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Table, TBody, THead, Td, Th } from "@/components/ui/table";
import { StudentAvatar } from "@/components/StudentAvatar";
import { StatusDot } from "@/components/StatusDot";
import { PackageBadge } from "@/components/PackageBadge";
import { TypeToConfirmDialog } from "@/components/TypeToConfirm";

/** expires_at is the first instant the course is invalid -> the last valid day (ISO date) */
const lastValidIso = (iso: string | null) => (iso ? todayBkk(new Date(new Date(iso).getTime() - 1)) : "");
const lastValidDay = (iso: string | null) => (iso ? fmtThaiDate(lastValidIso(iso)) : "ไม่หมดอายุ");

export default function StudentDetailPage() {
  const id = Number(useParams().id);
  const [student, setStudent] = useState<Student | null>(null);
  const [packages, setPackages] = useState<Enrollment[]>([]);
  const [month, setMonth] = useState<StudentMonth | null>(null);
  const [selling, setSelling] = useState(false);
  const [adjusting, setAdjusting] = useState<Enrollment | null>(null);
  const [ledgerOf, setLedgerOf] = useState<Enrollment | null>(null);
  const [payOf, setPayOf] = useState<Enrollment | null>(null);
  const [editPkg, setEditPkg] = useState<Enrollment | null>(null);
  const [editInfo, setEditInfo] = useState(false);
  const [showArchived, setShowArchived] = useState(false);
  const [ending, setEnding] = useState<Enrollment | null>(null);
  const [deletingPkg, setDeletingPkg] = useState<Enrollment | null>(null);
  const [deletingStudent, setDeletingStudent] = useState(false);
  const navigate = useNavigate();
  const { toast, confirm } = useFeedback();
  const photoInput = useRef<HTMLInputElement>(null);
  const [shooting, setShooting] = useState(false);
  async function uploadPhoto(file: File) {
    try {
      const fd = new FormData();
      fd.append("file", file);
      await api(`/api/students/${id}/photo`, { method: "POST", body: fd });
      toast("อัปโหลดรูปแล้ว");
      await load();
    } catch (e) { toast((e as Error).message, "error"); }
  }
  async function removePhoto() {
    if (!(await confirm({ title: "Remove photo?", body: "ลบรูปของนักเรียนคนนี้ (บัตรที่พิมพ์ไปแล้วไม่เปลี่ยน)" }))) return;
    try { await api(`/api/students/${id}/photo`, { method: "DELETE" }); toast("ลบรูปแล้ว"); await load(); }
    catch (e) { toast((e as Error).message, "error"); }
  }

  const today = todayBkk();
  const [y, m] = [Number(today.slice(0, 4)), Number(today.slice(5, 7))];

  const load = useCallback(async () => {
    const [s, p, mo] = await Promise.all([
      api<Student>(`/api/students/${id}`),
      api<Enrollment[]>(`/api/students/${id}/enrollments`),
      api<StudentMonth>(`/api/dashboard/student/${id}?year=${y}&month=${m}`),
    ]);
    setStudent(s);
    setPackages(p);
    setMonth(mo);
  }, [id, y, m]);
  useEffect(() => { void load(); }, [load]);

  if (!student) return <div className="p-6 text-muted-foreground">Loading…</div>;
  const active = packages.filter((p) => !p.is_archived && (p.status === "active" || p.status === "low"));
  const archivedCount = packages.filter((p) => p.is_archived).length;

  return (
    <div className="space-y-4">
      <Button asChild variant="ghost" size="sm"><Link to="/students"><ArrowLeft className="h-4 w-4" />Students</Link></Button>
      <Card>
        <CardContent className="flex flex-wrap items-center gap-5 p-5">
          <div className="flex flex-col items-center gap-1">
            <StudentAvatar url={student.photo_url} className="h-40 w-32" />
            {shooting && <CameraCaptureDialog onClose={() => setShooting(false)} onCapture={uploadPhoto} />}
            <input ref={photoInput} type="file" accept="image/*" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) void uploadPhoto(f); e.target.value = ""; }} />
            <div className="flex gap-1">
              <Button size="sm" variant="ghost" onClick={() => photoInput.current?.click()} title="เลือกรูปจากไฟล์"><Upload className="h-4 w-4" />{student.photo_url ? "Replace" : "Upload"}</Button>
              <Button size="sm" variant="ghost" onClick={() => setShooting(true)} title="ถ่ายรูปด้วยกล้อง"><Camera className="h-4 w-4" />Camera</Button>
              {student.photo_url && <Button size="sm" variant="ghost" className="text-destructive" onClick={() => void removePhoto()} aria-label="Remove photo"><Trash2 className="h-4 w-4" /></Button>}
            </div>
          </div>
          <div className="space-y-1">
            <div className="text-3xl font-bold">{student.nickname}</div>
            <div>{student.first_name} {student.last_name}</div>
            <div className="text-sm text-muted-foreground">
              {student.student_code} · {[student.grade, student.school].filter(Boolean).join(" · ") || "-"}
            </div>
            <div className="text-sm text-muted-foreground">ผู้ปกครอง: {[student.parent_name, student.parent_phone].filter(Boolean).join(" · ") || "-"}</div>
            {student.note && <div className="text-sm">{student.note}</div>}
            {student.status !== "active" && <Badge variant="muted">Inactive</Badge>}
          </div>
          <div className="ml-auto flex gap-2 self-start">
            <Button variant="outline" onClick={() => setEditInfo(true)}><Pencil className="h-4 w-4" />Edit info</Button>
            <Button variant="ghost" className="text-destructive" onClick={() => setDeletingStudent(true)}><Trash2 className="h-4 w-4" />Delete student</Button>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex-row flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle>Courses</CardTitle>
            <div className="text-sm text-muted-foreground">
              {active.length ? `${active.length} คอร์สที่ใช้ได้` : "ยังไม่มีคอร์สที่ใช้ได้ — มาเรียนจะคิดเป็นรายครั้ง"}
            </div>
          </div>
          <div className="flex items-center gap-3">
            {archivedCount > 0 && (
              <label className="flex items-center gap-1.5 text-sm text-muted-foreground">
                <input type="checkbox" checked={showArchived} onChange={(e) => setShowArchived(e.target.checked)} />Show removed ({archivedCount})
              </label>
            )}
            <Button onClick={() => setSelling(true)}><Plus className="h-4 w-4" />Add course</Button>
          </div>
        </CardHeader>
        <CardContent className="p-0">
          <Table>
            <THead>
              <tr><Th>Course</Th><Th className="whitespace-nowrap">Bought · Valid until</Th><Th>Used</Th><Th>Payment</Th><Th></Th></tr>
            </THead>
            <TBody>
              {packages.filter((p) => showArchived || !p.is_archived).map((p) => (
                <tr key={p.id} className={p.is_archived ? "opacity-50" : ""}>
                  <Td className="min-w-44">
                    <div className="font-semibold">{p.course_name}{p.no_makeup && <Badge variant="warning" className="ml-1">ไม่ชดเชย</Badge>}{p.is_archived && <Badge variant="muted" className="ml-1">removed</Badge>}</div>
                    <div className="text-xs text-muted-foreground">{p.subject ?? "ทุกวิชา"}{p.note ? ` · ${p.note}` : ""}</div>
                  </Td>
                  <Td className="whitespace-nowrap text-xs">{fmtDateOf(p.purchased_at)}<div className="text-muted-foreground">ถึง {lastValidDay(p.expires_at)}</div></Td>
                  <Td className="whitespace-nowrap text-xs">
                    {fmtQuota(p.used, p.quota_unit)} / {fmtQuota(p.quota_total, p.quota_unit)}
                    <div className="mt-0.5"><PackageBadge status={p.status} remaining={p.remaining} unit={p.quota_unit} /></div>
                  </Td>
                  <Td><PaymentCell pkg={p} onClick={() => setPayOf(p)} /></Td>
                  <Td className="whitespace-nowrap text-right">
                    {!p.is_archived && !p.ended_at && <Button size="sm" variant="outline" onClick={() => setEnding(p)} title="จบคอร์สนี้ คิดยอดที่เรียนไปจริง แล้วคืนเงินส่วนที่เหลือ (หรือเก็บส่วนที่ยังค้าง)"><CircleStop className="h-4 w-4" />End course</Button>}
                    {!p.is_archived && !p.ended_at && <Button size="sm" variant="ghost" onClick={() => setEditPkg(p)} title="Edit" aria-label="Edit"><Pencil className="h-4 w-4" /></Button>}
                    <Button size="sm" variant="ghost" onClick={() => setPayOf(p)} title="Payments" aria-label="Payments"><Wallet className="h-4 w-4" /></Button>
                    <Button size="sm" variant="ghost" onClick={() => setLedgerOf(p)} title="History" aria-label="History"><History className="h-4 w-4" /></Button>
                    {!p.is_archived && !p.ended_at && <Button size="sm" variant="ghost" onClick={() => setAdjusting(p)} title="Adjust hours" aria-label="Adjust"><SlidersHorizontal className="h-4 w-4" /></Button>}
                    {!p.is_archived && (
                      <Button size="sm" variant="ghost" className="text-destructive" aria-label={`Remove ${p.course_name}`}
                        onClick={() => setDeletingPkg(p)}>
                        <Trash2 className="h-4 w-4" />
                      </Button>
                    )}
                  </Td>
                </tr>
              ))}
              {!packages.length && <tr><Td colSpan={6} className="py-8 text-center text-muted-foreground">ยังไม่มีคอร์ส (จ่ายรายครั้ง)</Td></tr>}
            </TBody>
          </Table>
        </CardContent>
      </Card>

      {month && (
        <Card>
          <CardHeader>
            <CardTitle>การเรียนเดือน{THAI_MONTHS[m - 1]} {y + 543}</CardTitle>
            <div className="text-sm text-muted-foreground">มาเรียน {month.days_present} วัน · รวม {hoursLabel(month.total_hours)}</div>
          </CardHeader>
          <CardContent className="p-0">
            <Table>
              <THead><tr><Th>Date</Th><Th>Status</Th><Th>In</Th><Th>Out</Th><Th>Hours</Th><Th>Course</Th><Th>Teacher</Th><Th>Fee</Th></tr></THead>
              <TBody>
                {month.records.map((r) => (
                  <tr key={r.id}>
                    <Td>{fmtThaiDate(r.attend_date)}</Td>
                    <Td>{STATUS_LABEL[r.status]}{r.makeup_for_id && <Badge variant="default" className="ml-1">ชดเชย</Badge>}</Td>
                    <Td>{fmtTime(r.check_in_at)}</Td>
                    <Td>{fmtTime(r.check_out_at)}</Td>
                    <Td>{r.billable_hours ?? "-"}</Td>
                    <Td>{r.course_name ?? (r.unassigned ? <Badge variant="warning">ยังไม่ระบุคอร์ส</Badge> : <span className="text-muted-foreground">จ่ายรายครั้ง</span>)}</Td>
                    <Td>{r.teacher_name ?? "-"}</Td>
                    <Td className="whitespace-nowrap">
                      {r.fee != null && r.fee > 0
                        ? <StatusDot tone={r.fee_state === "paid" ? "success" : r.fee_state === "partial" ? "warning" : "danger"} showLabel
                            label={`${baht(r.fee)} ฿${r.overflow_hours != null && !r.pay_per_visit ? ` (เกินคอร์ส ${r.overflow_hours} ชม.)` : ""} · ${r.fee_state === "paid" ? "จ่ายแล้ว" : "ยังไม่จ่าย"}`} />
                        : "-"}
                    </Td>
                  </tr>
                ))}
                {!month.records.length && <tr><Td colSpan={8} className="py-6 text-center text-muted-foreground">ไม่มีรายการ</Td></tr>}
              </TBody>
            </Table>
          </CardContent>
        </Card>
      )}

      {selling && <SellDialog studentId={student.id} onClose={() => setSelling(false)} onSaved={() => { setSelling(false); void load(); }} />}
      {ending && <EndCourseDialog pkg={ending} onClose={() => setEnding(null)} onDone={() => { setEnding(null); void load(); }} />}
      {deletingPkg && (
        <TypeToConfirmDialog title={`Remove ${deletingPkg.course_name}?`} name={deletingPkg.course_name}
          body={<p>เอาคอร์สนี้ออกจาก {student.nickname} · ถ้าเคยเช็คชื่อหรือจ่ายเงินแล้ว ระบบจะซ่อนไว้ (ประวัติและรายงานยังอยู่) · ถ้าเรียนไม่ครบ ควรใช้ <b>End course</b> เพื่อคิดเงินคืนแทน</p>}
          onClose={() => setDeletingPkg(null)}
          onConfirm={async () => {
            const r = await api<{ message: string }>(`/api/enrollments/${deletingPkg.id}`, { method: "DELETE" });
            toast(r.message);
            setDeletingPkg(null);
            await load();
          }} />
      )}
      {deletingStudent && (
        <TypeToConfirmDialog title={`Delete ${student.nickname}?`} name={student.nickname}
          body={<>
            <p>นักเรียนจะหายจากรายชื่อ การค้นหา และการเช็คชื่อ แต่ประวัติเช็คชื่อ การจ่ายเงิน และรายงานยังเก็บไว้ (รายได้และค่าสอนครูไม่เปลี่ยน)</p>
            <p>ถ้ายังค้างจ่ายอยู่จะลบไม่ได้ ต้องเก็บเงินให้ครบก่อน</p>
          </>}
          onClose={() => setDeletingStudent(false)}
          onConfirm={async () => {
            await api(`/api/students/${student.id}`, { method: "DELETE" });
            toast(`ลบ ${student.nickname} แล้ว`);
            navigate("/students");
          }} />
      )}
      {adjusting && <AdjustDialog pkg={adjusting} onClose={() => setAdjusting(null)} onSaved={() => { setAdjusting(null); void load(); }} />}
      {ledgerOf && <LedgerDialog pkg={ledgerOf} onClose={() => setLedgerOf(null)} />}
      {payOf && <PaymentsDialog pkg={payOf} onClose={() => setPayOf(null)} onChanged={() => void load()} />}
      {editPkg && <EditPackageDialog pkg={editPkg} onClose={() => setEditPkg(null)} onSaved={() => { setEditPkg(null); void load(); }} />}
      {editInfo && <StudentFormDialog student={student} onClose={() => setEditInfo(false)} onSaved={() => { setEditInfo(false); void load(); }} />}
    </div>
  );
}

/** Add a course to the student (a package: hours/sessions, price, what was paid today). */
/** Add a course — or, with `replacing`, change a course: the new one is added and the old one is taken off
 *  (archived when it has check-ins or payments, so old check-ins and money stay as they were). */
function SellDialog({ studentId, replacing, onClose, onSaved }: { studentId: number; replacing?: Enrollment; onClose: () => void; onSaved: () => void }) {
  const [courses, setCourses] = useState<Course[]>([]);
  const { toast } = useFeedback();
  const [courseId, setCourseId] = useState("");
  const [price, setPrice] = useState("");
  const [quota, setQuota] = useState("");
  const [note, setNote] = useState("");
  const [paidNow, setPaidNow] = useState("");
  const [method, setMethod] = useState<PayMethod | "">("cash");
  const [errs, setErrs] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const draft = useFormDraft(`sell:${studentId}:${replacing?.id ?? "new"}`, { courseId, price, quota, note, paidNow, method }, (d) => {
    setCourseId(d.courseId); setPrice(d.price); setQuota(d.quota); setNote(d.note); setPaidNow(d.paidNow); setMethod(d.method);
  });
  useEffect(() => { api<Course[]>("/api/courses?active_only=true").then(setCourses).catch(() => {}); }, []);
  const course = courses.find((c) => String(c.id) === courseId);

  function choose(id: string) {
    setCourseId(id);
    setErrs({});
    const c = courses.find((x) => String(x.id) === id);
    setPrice(c ? String(c.price) : "");
    setPaidNow(c ? String(c.price) : "");
    setQuota(c ? String(c.quota_amount) : "");
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    const missing = checkRequired({ courseId, price, quota }, { courseId: "คอร์ส", price: "ราคา", quota: "จำนวนชั่วโมง/ครั้ง" });
    setErrs(missing);
    if (Object.keys(missing).length) return;
    try {
      await api<Enrollment>(`/api/students/${studentId}/enrollments`, {
        method: "POST", json: {
          course_id: Number(courseId), price: Number(price), paid_now: Number(paidNow || 0), payment_method: method || null,
          quota_total: Number(quota), note: note || null },
      });
      draft.clear();
      if (replacing) {
        await api(`/api/enrollments/${replacing.id}`, { method: "DELETE" });
        toast(`เปลี่ยนจาก ${replacing.course_name} เป็น ${course?.name ?? ""} แล้ว`);
      } else {
        toast(`เพิ่มคอร์ส ${course?.name ?? ""} แล้ว`);
      }
      onSaved();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{replacing ? `Change course · ${replacing.course_name}` : "Add course"}</DialogTitle>
          <DialogDescription>
            {replacing
              ? <>คอร์สเดิมจะถูกปิด (เหลือ {fmtQuota(replacing.remaining, replacing.quota_unit)}, ค้างจ่าย {baht(replacing.outstanding)} ฿) — เช็คชื่อเก่ายังผูกกับคอร์สเดิม รายได้คิดตามที่เรียนไปจริง และยอดค้างของคอร์สเดิมยังดูได้ที่หน้า Payments</>
              : "เพิ่มชั่วโมง/ครั้งให้ทันที และตัดเมื่อเช็คชื่อแล้วเลือกคอร์สนี้"}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} noValidate className="space-y-3">
          <DraftNote draft={draft} />
          <RequiredNote />
          <Field label="Course" required error={errs.courseId}>
            <Select value={courseId} aria-invalid={!!errs.courseId} onChange={(e) => choose(e.target.value)}>
              <option value="">— Select course —</option>
              {courses.map((c) => <option key={c.id} value={c.id}>{c.name} · {c.quota_amount} {UNIT_LABEL[c.quota_unit]} · {c.price.toLocaleString("th-TH")} ฿</option>)}
            </Select>
          </Field>
          {course && (
            <>
              <div className="grid grid-cols-2 gap-3">
                <Field label="Price (฿)" required error={errs.price}><Input type="number" min="0" value={price} aria-invalid={!!errs.price} onChange={(e) => { setPrice(e.target.value); setPaidNow(e.target.value); }} /></Field>
                <Field label={`Amount (${UNIT_LABEL[course.quota_unit]})`} required error={errs.quota}><Input type="number" min="0.5" step="0.5" value={quota} aria-invalid={!!errs.quota} onChange={(e) => setQuota(e.target.value)} /></Field>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <Field label="Paid today (฿)"><Input type="number" min="0" max={price || undefined} step="0.01" value={paidNow} onChange={(e) => setPaidNow(e.target.value)} /></Field>
                <Field label="Method">
                  <Select value={method} onChange={(e) => setMethod(e.target.value as PayMethod | "")}>
                    {Object.entries(PAY_METHOD).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                    <option value="">Not set</option>
                  </Select>
                </Field>
              </div>
              {Number(paidNow || 0) < Number(price || 0) && (
                <p className="text-xs text-amber-700">ผ่อนชำระ: ค้างอีก {baht(Number(price) - Number(paidNow || 0))} บาท — บันทึกงวดถัดไปได้ที่ปุ่ม “Payments”</p>
              )}
              <p className="text-xs text-muted-foreground">{course.valid_days ? `ใช้ได้ ${course.valid_days} วันนับจากวันนี้ (แก้วันหมดอายุได้ทีหลัง)` : "ไม่มีวันหมดอายุ"}</p>
            </>
          )}
          <Field label="Note"><Input value={note} onChange={(e) => setNote(e.target.value)} placeholder="เช่น โปรโมชัน" /></Field>
          {error && <p className="text-sm text-destructive">{error}</p>}
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
            <Button type="submit">{replacing ? "Change course" : "Add course"}</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/** Edit one of the student's courses: price, last day of use, note. (The teacher is picked at each check-in.) */
function EditPackageDialog({ pkg, onClose, onSaved }: { pkg: Enrollment; onClose: () => void; onSaved: () => void }) {
  const { toast } = useFeedback();
  const [f, setF] = useState({
    price: String(pkg.price), expires_on: lastValidIso(pkg.expires_at), note: pkg.note ?? "",
  });
  const [errs, setErrs] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    const missing = checkRequired(f, { price: "ราคา" });
    setErrs(missing);
    if (Object.keys(missing).length) return;
    try {
      await api(`/api/enrollments/${pkg.id}`, { method: "PATCH", json: {
        price: Number(f.price), expires_on: f.expires_on || null, note: f.note || null,
      } });
      toast("Saved");
      onSaved();
    } catch (err) {
      setError((err as Error).message);
    }
  }
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Edit course · {pkg.course_name}</DialogTitle>
          <DialogDescription>จ่ายแล้ว {baht(pkg.paid_total)} ฿ · เหลือ {fmtQuota(pkg.remaining, pkg.quota_unit)} — แก้จำนวนชั่วโมงใช้ปุ่ม “Adjust”</DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} noValidate className="grid gap-3 sm:grid-cols-2">
          <RequiredNote />
          <Field label="Price (฿)" required error={errs.price} className="sm:col-start-1">
            <Input type="number" min={0} value={f.price} aria-invalid={!!errs.price} onChange={(e) => setF({ ...f, price: e.target.value })} />
          </Field>
          <Field label="Valid until" hint="วันสุดท้ายที่ใช้ได้ · ว่าง = ไม่หมดอายุ">
            <DateInput value={f.expires_on} onChange={(v) => setF({ ...f, expires_on: v })} />
          </Field>
          <Field label="Note" className="sm:col-span-2"><Input value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} /></Field>
          {f.expires_on && f.expires_on < todayBkk() && <p className="text-xs text-amber-700 sm:col-span-2">วันนี้เลยวันหมดอายุแล้ว — คอร์สนี้จะไม่ถูกใช้ตอนเช็คชื่อ (หมดอายุหลัง {fmtThaiDate(f.expires_on)})</p>}
          {error && <p className="text-sm text-destructive sm:col-span-2">{error}</p>}
          <div className="flex justify-end gap-2 sm:col-span-2">
            <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
            <Button type="submit">Save</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function AdjustDialog({ pkg, onClose, onSaved }: { pkg: Enrollment; onClose: () => void; onSaved: () => void }) {
  const [delta, setDelta] = useState("");
  const [kind, setKind] = useState<"adjust" | "refund">("adjust");
  const [amount, setAmount] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState("");

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    try {
      await api(`/api/enrollments/${pkg.id}/adjust`, { method: "POST", json: {
        delta: Number(delta || 0), kind, note, amount: kind === "refund" && amount ? Number(amount) : null,
      } });
      onSaved();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Adjust quota · {pkg.course_name}</DialogTitle>
          <DialogDescription>คงเหลือตอนนี้ {fmtQuota(pkg.remaining, pkg.quota_unit)} · ใส่ค่าบวกเพื่อเพิ่ม ค่าลบเพื่อลด</DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <Field label={`Amount (${UNIT_LABEL[pkg.quota_unit]})`} required><Input type="number" step="0.5" value={delta} onChange={(e) => setDelta(e.target.value)} required={kind !== "refund"} placeholder={kind === "refund" ? "เช่น -2 (0 = ไม่ลดโควตา)" : "เช่น 2 หรือ -1"} /></Field>
            <Field label="Type">
              <Select value={kind} onChange={(e) => setKind(e.target.value as "adjust" | "refund")}>
                <option value="adjust">Adjust</option>
                <option value="refund">Refund</option>
              </Select>
            </Field>
          </div>
          {kind === "refund" && (
            <Field label="Refund amount (฿)"><Input type="number" min="0" step="0.01" value={amount} onChange={(e) => setAmount(e.target.value)} placeholder="หักออกจากรายได้ในรายงาน" /></Field>
          )}
          <Field label="Reason"><Input value={note} onChange={(e) => setNote(e.target.value)} placeholder="เช่น แถมให้ 1 ครั้ง" /></Field>
          {error && <p className="text-sm text-destructive">{error}</p>}
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
            <Button type="submit">Save</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function LedgerDialog({ pkg, onClose }: { pkg: Enrollment; onClose: () => void }) {
  const [rows, setRows] = useState<LedgerRow[]>([]);
  useEffect(() => { api<LedgerRow[]>(`/api/enrollments/${pkg.id}/ledger`).then(setRows).catch(() => {}); }, [pkg.id]);
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle>Quota history · {pkg.course_name}</DialogTitle>
          <DialogDescription>ทุกการเคลื่อนไหวถูกบันทึกถาวร การแก้ไขจะเป็นรายการปรับยอดใหม่ ไม่ลบของเดิม</DialogDescription>
        </DialogHeader>
        <Table>
          <THead><tr><Th>When</Th><Th>Type</Th><Th>Class date</Th><Th className="text-right">Amount</Th><Th className="text-right">Remaining</Th><Th>Note</Th><Th>By</Th></tr></THead>
          <TBody>
            {rows.map((r) => (
              <tr key={r.id}>
                <Td className="whitespace-nowrap text-xs">{fmtDateTime(r.created_at)}</Td>
                <Td>{LEDGER_REASON[r.reason]}</Td>
                <Td>{r.attend_date ? fmtThaiDate(r.attend_date) : "-"}</Td>
                <Td className={`text-right font-mono ${r.delta < 0 ? "text-red-600" : "text-emerald-700"}`}>{r.delta > 0 ? "+" : ""}{r.delta}</Td>
                <Td className="text-right font-mono">{r.balance}</Td>
                <Td className="text-xs">{r.note}{r.amount != null && <span className="ml-1 font-semibold text-red-600">คืน {r.amount.toLocaleString("th-TH")} ฿</span>}</Td>
                <Td className="text-xs">{r.created_by_name}</Td>
              </tr>
            ))}
          </TBody>
        </Table>
      </DialogContent>
    </Dialog>
  );
}

function PaymentCell({ pkg, onClick }: { pkg: Enrollment; onClick: () => void }) {
  const st = PAY_STATUS[pkg.pay_status];
  return (
    <button type="button" onClick={onClick} className="whitespace-nowrap text-left text-xs hover:underline">
      <StatusDot tone={pkg.pay_status === "paid" ? "success" : pkg.pay_status === "partial" ? "warning" : "danger"} label={st.label} showLabel />
      <div className="pl-4 font-mono text-muted-foreground">{baht(pkg.paid_total)} / {baht(pkg.price)} ฿</div>
      {pkg.uncovered_units > 0 && (
        <div className="pl-4 font-semibold text-red-600">เรียนเกินยอดจ่าย {fmtQuota(pkg.uncovered_units, pkg.quota_unit)}</div>
      )}
    </button>
  );
}

const USE_STATE = {
  paid: { label: "จ่ายแล้ว", variant: "success" },
  partial: { label: "จ่ายบางส่วน", variant: "warning" },
  unpaid: { label: "ยังไม่จ่าย", variant: "danger" },
} as const;

/** Installments of one package: record a payment, history (void = owner only), and which classes are paid for. */
function PaymentsDialog({ pkg, onClose, onChanged }: { pkg: Enrollment; onClose: () => void; onChanged: () => void }) {
  const [cov, setCov] = useState<Coverage | null>(null);
  const [amount, setAmount] = useState("");
  const [method, setMethod] = useState<PayMethod | "">("cash");
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  // staff type the amount received (starts empty)
  const draft = useFormDraft(`pay:enrollment:${pkg.id}`, { amount, method, note }, (d) => { setAmount(d.amount); setMethod(d.method); setNote(d.note); });
  const load = useCallback(async () => {
    const c = await api<Coverage>(`/api/enrollments/${pkg.id}/coverage`);
    setCov(c);
  }, [pkg.id]);
  useEffect(() => { void load(); }, [load]);

  async function pay(e: FormEvent) {
    e.preventDefault();
    setError("");
    if (!(Number(amount || 0) > 0)) { setError("กรุณากรอกจำนวนเงิน (มากกว่า 0)"); return; }
    try {
      await api(`/api/enrollments/${pkg.id}/payments`, { method: "POST", json: { amount: Number(amount), method: method || null, note: note || null } });
      draft.clear();
      setNote("");
      setAmount("");
      setMethod("cash");
      await load();
      onChanged();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  const e = cov?.enrollment;
  const unit = UNIT_LABEL[pkg.quota_unit];
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-3xl">
        <DialogHeader>
          <DialogTitle>Payments · {pkg.course_name}</DialogTitle>
          <DialogDescription>
            ราคา {baht(pkg.price)} ฿ ÷ {pkg.quota_total} {unit} = {e ? baht(e.unit_price) : "-"} ฿ ต่อ{unit} · จ่ายเงินแล้วจะนับครอบคลุมครั้งที่เรียนเก่าสุดก่อน ส่วนที่เหลือทบไปครั้งถัดไป
          </DialogDescription>
        </DialogHeader>
        {e && cov && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-2 text-sm sm:grid-cols-4">
              <Mini label="Status"><Badge variant={PAY_STATUS[e.pay_status].variant}>{PAY_STATUS[e.pay_status].label}</Badge></Mini>
              <Mini label="Paid">{baht(e.paid_total)} ฿</Mini>
              <Mini label="Outstanding"><span className={e.outstanding > 0 ? "text-red-600" : ""}>{baht(e.outstanding)} ฿</span></Mini>
              <Mini label="Prepaid left">{fmtQuota(cov.prepaid_units, pkg.quota_unit)}</Mini>
            </div>

            {e.outstanding > 0 && <DraftNote draft={draft} />}
            {e.outstanding > 0 && (
              <form onSubmit={pay} className="grid items-end gap-2 rounded-lg border p-3 sm:grid-cols-[1fr_1fr_2fr_auto]">
                <Field label="Amount received (฿)" required><Input type="number" min="0.01" step="0.01" max={e.outstanding} value={amount} onChange={(ev) => setAmount(ev.target.value)} required /></Field>
                <Field label="Method">
                  <Select value={method} onChange={(ev) => setMethod(ev.target.value as PayMethod | "")}>
                    {Object.entries(PAY_METHOD).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                    <option value="">Not set</option>
                  </Select>
                </Field>
                <Field label="Note"><Input value={note} onChange={(ev) => setNote(ev.target.value)} placeholder="เช่น งวดที่ 2" /></Field>
                <Button type="submit">Record payment</Button>
              </form>
            )}
            {error && <p className="text-sm text-destructive">{error}</p>}

            <div>
              <div className="mb-1 font-semibold">ประวัติการชำระ</div>
              <Table>
                <THead><tr><Th>Date</Th><Th className="text-right">Amount</Th><Th>Method</Th><Th>Note</Th><Th>Received by</Th><Th></Th></tr></THead>
                <TBody>
                  {cov.payments.map((p) => (
                    <tr key={p.id} className={p.voided_at ? "text-muted-foreground line-through" : ""}>
                      <Td className="whitespace-nowrap text-xs">{fmtDateTime(p.paid_at)}</Td>
                      <Td className="text-right font-mono">{baht(p.amount)}</Td>
                      <Td>{p.method ? PAY_METHOD[p.method] : "-"}</Td>
                      <Td className="text-xs">{p.note}{p.voided_at && <span className="ml-1 no-underline">(ยกเลิก: {p.void_reason} · {p.voided_by_name})</span>}</Td>
                      <Td className="text-xs">{p.received_by_name}</Td>
                      <Td className="text-right">
                        <PaymentActions p={p} onChanged={async () => { await load(); onChanged(); }} />
                      </Td>
                    </tr>
                  ))}
                  {!cov.payments.length && <tr><Td colSpan={6} className="py-4 text-center text-muted-foreground">ยังไม่มีการชำระ</Td></tr>}
                </TBody>
              </Table>
            </div>

            <div>
              <div className="mb-1 font-semibold">ครั้งที่เรียนแล้ว · จ่ายครอบคลุมถึงครั้งไหน</div>
              <Table>
                <THead><tr><Th>#</Th><Th>Class date</Th><Th className="text-right">ใช้ ({unit})</Th><Th className="text-right">Value</Th><Th>Payment</Th></tr></THead>
                <TBody>
                  {cov.usage.map((u, i) => (
                    <tr key={u.attendance_id} className={u.state === "unpaid" ? "bg-red-50" : u.state === "partial" ? "bg-amber-50" : ""}>
                      <Td>{i + 1}</Td>
                      <Td>{fmtThaiDate(u.attend_date)}</Td>
                      <Td className="text-right font-mono">{u.units}</Td>
                      <Td className="text-right font-mono">{baht(u.value)}</Td>
                      <Td>
                        <Badge variant={USE_STATE[u.state].variant}>{USE_STATE[u.state].label}</Badge>
                        {u.state === "partial" && <span className="ml-1 text-xs">จ่ายแล้ว {u.covered_units} {unit}</span>}
                      </Td>
                    </tr>
                  ))}
                  {!cov.usage.length && <tr><Td colSpan={5} className="py-4 text-center text-muted-foreground">ยังไม่ได้เรียน</Td></tr>}
                </TBody>
              </Table>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}

function Mini({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="rounded-lg border p-2">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="font-semibold">{children}</div>
    </div>
  );
}

/** End a course early: paid vs what was used (check-ins x price per unit) -> refund, or still owed. */
function EndCourseDialog({ pkg, onClose, onDone }: { pkg: Enrollment; onClose: () => void; onDone: () => void }) {
  const { toast } = useFeedback();
  const [p, setP] = useState<EndCourse | null>(null);
  const [note, setNote] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { api<EndCourse>(`/api/enrollments/${pkg.id}/end`).then(setP).catch((e: Error) => setErr(e.message)); }, [pkg.id]);
  async function end() {
    setBusy(true);
    setErr("");
    try {
      const r = await api<EndCourse>(`/api/enrollments/${pkg.id}/end`, { method: "POST", json: { note: note || null } });
      toast(r.refund > 0 ? `จบคอร์สแล้ว · คืนเงิน ${baht(r.refund)} ฿` : r.owed > 0 ? `จบคอร์สแล้ว · ยังค้าง ${baht(r.owed)} ฿` : "จบคอร์สแล้ว");
      onDone();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const unit = UNIT_LABEL[pkg.quota_unit];
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>End course · {pkg.course_name}</DialogTitle>
          <DialogDescription>คิดเงินจากที่เรียนไปจริงตามเช็คชื่อ ส่วนที่เหลือของคอร์สจะถูกตัดออก และคอร์สนี้จะเลือกตอนเช็คชื่อไม่ได้อีก</DialogDescription>
        </DialogHeader>
        {p && (
          <div className="space-y-3 text-sm">
            <table className="w-full">
              <tbody className="[&_td]:py-1">
                <tr><td>จ่ายมาแล้ว</td><td className="text-right font-mono">{baht(p.paid)} ฿</td></tr>
                <tr><td>{usedLine(p, unit)}</td><td className="text-right font-mono">{baht(p.used_value)} ฿</td></tr>
                <tr><td>ตัดส่วนที่เหลือออก</td><td className="text-right">{fmtQuota(p.remaining, p.unit)}</td></tr>
                <tr className="border-t border-border text-base font-bold">
                  {p.refund > 0
                    ? <><td className="pt-2 text-emerald-700">ต้องคืนเงิน</td><td className="pt-2 text-right font-mono text-emerald-700">{baht(p.refund)} ฿</td></>
                    : p.owed > 0
                      ? <><td className="pt-2 text-red-600">ยังค้างจ่าย (ยังอยู่ในหน้า Payments)</td><td className="pt-2 text-right font-mono text-red-600">{baht(p.owed)} ฿</td></>
                      : <><td className="pt-2">พอดี ไม่ต้องคืน ไม่ค้าง</td><td className="pt-2 text-right font-mono">0 ฿</td></>}
                </tr>
              </tbody>
            </table>
            {p.refund > 0 && <p className="text-muted-foreground">ระบบบันทึกเป็น "คืนเงิน" ให้ (รายงานเงินเข้าจะหักให้) ถ้าผู้ปกครองจะเอาเงินนี้ไปต่อคอร์สใหม่ ให้เพิ่มคอร์สใหม่แล้วบันทึกการจ่ายตามจริง</p>}
            <Field label="Note"><Input value={note} onChange={(e) => setNote(e.target.value)} placeholder="เช่น ย้ายไปเรียนคอร์สอื่น" /></Field>
          </div>
        )}
        {err && <p className="text-sm text-destructive">{err}</p>}
        <div className="flex justify-end gap-2">
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button onClick={() => void end()} disabled={!p || busy}><CircleStop className="h-4 w-4" />End course</Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

/** "เรียนไป 24 ชม. จาก 24 ชม. (ใช้ครบ)": money is price × used / quota, never the rounded price per hour. */
function usedLine(p: EndCourse, unit: string) {
  const used = fmtQuota(p.used_units, p.unit), all = fmtQuota(p.quota_total, p.unit);
  if (p.quota_total > 0 && p.used_units >= p.quota_total) return <>เรียนไป {used} จาก {all} (ใช้ครบ = ราคาคอร์ส)</>;
  return <>เรียนไป {used} จาก {all} ของราคา {baht(p.price)} ฿ <span className="text-xs text-muted-foreground">(≈ {baht(p.unit_price)} ฿/{unit})</span></>;
}
