import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, ArrowRightLeft, Camera, History, Pencil, Plus, SlidersHorizontal, Trash2, Wallet } from "lucide-react";
import {
  api, baht, fmtQuota, LEDGER_REASON, PAY_METHOD, PAY_STATUS, STATUS_LABEL, UNIT_LABEL,
  type Coverage, type PayMethod, type Course, type Enrollment, type LedgerRow, type Student, type StudentMonth,
} from "@/lib/api";
import { fmtDateOf, fmtDateTime, fmtThaiDate, fmtTime, hoursLabel, THAI_MONTHS, todayBkk } from "@/lib/time";
import { useTeachers } from "@/lib/useTeachers";
import { useFeedback, useRemove } from "@/components/feedback";
import { StudentFormDialog } from "@/pages/StudentsPage";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { checkRequired, DateInput, Field, Input, RequiredNote, Select } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Table, TBody, THead, Td, Th } from "@/components/ui/table";
import { StudentAvatar } from "@/components/StudentAvatar";
import { StatusDot } from "@/components/StatusDot";
import { PackageBadge } from "@/components/PackageBadge";
import { useAuth } from "@/lib/auth";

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
  const [switching, setSwitching] = useState<Enrollment | null>(null);
  const { toast, confirm } = useFeedback();
  const photoInput = useRef<HTMLInputElement>(null);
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
  const remove = useRemove();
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
            <input ref={photoInput} type="file" accept="image/*" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) void uploadPhoto(f); e.target.value = ""; }} />
            <div className="flex gap-1">
              <Button size="sm" variant="ghost" onClick={() => photoInput.current?.click()}><Camera className="h-4 w-4" />{student.photo_url ? "Replace" : "Upload"}</Button>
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
          <Button variant="outline" className="ml-auto self-start" onClick={() => setEditInfo(true)}><Pencil className="h-4 w-4" />Edit info</Button>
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
              <tr><Th>Course</Th><Th>Teacher</Th><Th className="whitespace-nowrap">Bought · Valid until</Th><Th>Used</Th><Th>Payment</Th><Th></Th></tr>
            </THead>
            <TBody>
              {packages.filter((p) => showArchived || !p.is_archived).map((p) => (
                <tr key={p.id} className={p.is_archived ? "opacity-50" : ""}>
                  <Td className="min-w-44">
                    <div className="font-semibold">{p.course_name}{p.is_archived && <Badge variant="muted" className="ml-1">removed</Badge>}</div>
                    <div className="text-xs text-muted-foreground">{p.subject ?? "ทุกวิชา"}{p.note ? ` · ${p.note}` : ""}</div>
                  </Td>
                  <Td>{p.teacher_name ?? <span className="text-muted-foreground">-</span>}</Td>
                  <Td className="whitespace-nowrap text-xs">{fmtDateOf(p.purchased_at)}<div className="text-muted-foreground">ถึง {lastValidDay(p.expires_at)}</div></Td>
                  <Td className="whitespace-nowrap text-xs">
                    {fmtQuota(p.used, p.quota_unit)} / {fmtQuota(p.quota_total, p.quota_unit)}
                    <div className="mt-0.5"><PackageBadge status={p.status} remaining={p.remaining} unit={p.quota_unit} /></div>
                  </Td>
                  <Td><PaymentCell pkg={p} onClick={() => setPayOf(p)} /></Td>
                  <Td className="whitespace-nowrap text-right">
                    {!p.is_archived && <Button size="sm" variant="outline" onClick={() => setSwitching(p)} title="เปลี่ยนเป็นคอร์สอื่น (เช็คชื่อเก่ายังอยู่กับคอร์สเดิม)"><ArrowRightLeft className="h-4 w-4" />Change</Button>}
                    {!p.is_archived && <Button size="sm" variant="ghost" onClick={() => setEditPkg(p)} title="Edit" aria-label="Edit"><Pencil className="h-4 w-4" /></Button>}
                    <Button size="sm" variant="ghost" onClick={() => setPayOf(p)} title="Payments" aria-label="Payments"><Wallet className="h-4 w-4" /></Button>
                    <Button size="sm" variant="ghost" onClick={() => setLedgerOf(p)} title="History" aria-label="History"><History className="h-4 w-4" /></Button>
                    {!p.is_archived && <Button size="sm" variant="ghost" onClick={() => setAdjusting(p)} title="Adjust hours" aria-label="Adjust"><SlidersHorizontal className="h-4 w-4" /></Button>}
                    {!p.is_archived && (
                      <Button size="sm" variant="ghost" className="text-destructive" aria-label={`Remove ${p.course_name}`}
                        onClick={async () => { if (await remove(`/api/enrollments/${p.id}`, "course from this student", p.course_name)) void load(); }}>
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
                    <Td>{r.fee != null ? `${r.fee} ฿` : "-"}</Td>
                  </tr>
                ))}
                {!month.records.length && <tr><Td colSpan={8} className="py-6 text-center text-muted-foreground">ไม่มีรายการ</Td></tr>}
              </TBody>
            </Table>
          </CardContent>
        </Card>
      )}

      {selling && <SellDialog studentId={student.id} onClose={() => setSelling(false)} onSaved={() => { setSelling(false); void load(); }} />}
      {switching && <SellDialog studentId={student.id} replacing={switching} onClose={() => setSwitching(null)} onSaved={() => { setSwitching(null); void load(); }} />}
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
  const teachers = useTeachers();
  const { toast } = useFeedback();
  const [courseId, setCourseId] = useState("");
  const [price, setPrice] = useState("");
  const [quota, setQuota] = useState("");
  const [note, setNote] = useState("");
  const [paidNow, setPaidNow] = useState("");
  const [method, setMethod] = useState<PayMethod | "">("cash");
  const [teacherId, setTeacherId] = useState("");
  const [errs, setErrs] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  useEffect(() => { api<Course[]>("/api/courses?active_only=true").then(setCourses).catch(() => {}); }, []);
  const course = courses.find((c) => String(c.id) === courseId);

  function choose(id: string) {
    setCourseId(id);
    setErrs({});
    const c = courses.find((x) => String(x.id) === id);
    setPrice(c ? String(c.price) : "");
    setPaidNow(c ? String(c.price) : "");
    setQuota(c ? String(c.quota_amount) : "");
    setTeacherId(c?.teacher_id ? String(c.teacher_id) : "");
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    const missing = checkRequired({ courseId, price, quota }, { courseId: "คอร์ส", price: "ราคา", quota: "จำนวนชั่วโมง/ครั้ง" });
    setErrs(missing);
    if (Object.keys(missing).length) return;
    try {
      const enr = await api<Enrollment>(`/api/students/${studentId}/enrollments`, {
        method: "POST", json: {
          course_id: Number(courseId), price: Number(price), paid_now: Number(paidNow || 0), payment_method: method || null,
          quota_total: Number(quota), note: note || null },
      });
      // this student's own teacher, when it differs from the course's usual one
      if (teacherId && Number(teacherId) !== course?.teacher_id) {
        await api(`/api/enrollments/${enr.id}`, { method: "PATCH", json: { teacher_id: Number(teacherId) } });
      }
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
              <Field label="Teacher" hint="ครูของนักเรียนคนนี้ในคอร์สนี้ (ค่าเริ่มต้น = ครูประจำคอร์ส)">
                <Select value={teacherId} onChange={(e) => setTeacherId(e.target.value)}>
                  <option value="">— ไม่ระบุ —</option>
                  {teachers.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
                </Select>
              </Field>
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

/** Edit one of the student's courses: price, last day of use, teacher, note. */
function EditPackageDialog({ pkg, onClose, onSaved }: { pkg: Enrollment; onClose: () => void; onSaved: () => void }) {
  const teachers = useTeachers();
  const { toast } = useFeedback();
  const [f, setF] = useState({
    price: String(pkg.price), expires_on: lastValidIso(pkg.expires_at), teacher_id: pkg.teacher_id ? String(pkg.teacher_id) : "", note: pkg.note ?? "",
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
        price: Number(f.price), expires_on: f.expires_on || null, teacher_id: f.teacher_id ? Number(f.teacher_id) : null, note: f.note || null,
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
          <Field label="Teacher" className="sm:col-span-2" hint="ว่าง = ใช้ครูประจำคอร์ส">
            <Select value={f.teacher_id} onChange={(e) => setF({ ...f, teacher_id: e.target.value })}>
              <option value="">— ครูประจำคอร์ส —</option>
              {teachers.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
            </Select>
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
  const { user } = useAuth();
  const [cov, setCov] = useState<Coverage | null>(null);
  const [amount, setAmount] = useState("");
  const [method, setMethod] = useState<PayMethod | "">("cash");
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    const c = await api<Coverage>(`/api/enrollments/${pkg.id}/coverage`);
    setCov(c);
    setAmount(c.enrollment.outstanding > 0 ? String(c.enrollment.outstanding) : "");
  }, [pkg.id]);
  useEffect(() => { void load(); }, [load]);

  async function pay(e: FormEvent) {
    e.preventDefault();
    setError("");
    try {
      await api(`/api/enrollments/${pkg.id}/payments`, { method: "POST", json: { amount: Number(amount), method: method || null, note: note || null } });
      setNote("");
      await load();
      onChanged();
    } catch (err) {
      setError((err as Error).message);
    }
  }
  async function voidPayment(id: number) {
    const reason = window.prompt("Void this payment? Reason (optional) · เหตุผล (ไม่บังคับ)", "");
    if (reason === null) return;
    try {
      await api(`/api/payments/${id}/void`, { method: "POST", json: { reason } });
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
                        {!p.voided_at && user?.role === "admin" && <Button size="sm" variant="ghost" onClick={() => void voidPayment(p.id)}>Cancel</Button>}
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
