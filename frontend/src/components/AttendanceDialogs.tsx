import { useEffect, useRef, useState, type FormEvent } from "react";
import { useFormDraft } from "@/lib/draft";
import { DraftNote } from "@/components/DraftNote";
import { api, fmtQuota, STATUS_LABEL, type AttStatus, type Attendance, type Enrollment, type Student, type Teacher } from "@/lib/api";
import { fmtThaiDate, toLocalInput } from "@/lib/time";
import { useTeachers } from "@/lib/useTeachers";
import { notifyAttendanceChanged } from "@/lib/unassigned";
import { useFeedback } from "@/components/feedback";
import { Trash2 } from "lucide-react";
import { partRowsOf, partsBody, TeacherPicker, type PartRow } from "@/components/TeacherParts";
import { Button } from "@/components/ui/button";
import { DateInput, Field, Input, RequiredNote, Select } from "@/components/ui/input";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";

/** Build the PATCH body: only fields that changed (reason is optional). Exported for tests. */
export function buildEditPayload(
  rec: Pick<Attendance, "status" | "check_in_at" | "check_out_at" | "billable_hours" | "note"> & Partial<Pick<Attendance, "enrollment_id" | "fee" | "teacher_id" | "pay_per_visit">>,
  form: { status: AttStatus; check_in: string; check_out: string; hours: string; note: string; enrollment?: string; fee?: string; teacher?: string; ppv?: boolean },
  reason = "",
): Record<string, unknown> {
  const body: Record<string, unknown> = reason ? { reason } : {};
  if (form.status !== rec.status) body.status = form.status;
  if (form.check_in !== toLocalInput(rec.check_in_at)) body.check_in_at = form.check_in || null;
  if (form.check_out !== toLocalInput(rec.check_out_at)) body.check_out_at = form.check_out || null;
  const oldHours = rec.billable_hours == null ? "" : String(rec.billable_hours);
  if (form.hours !== oldHours) body.billable_hours = form.hours === "" ? null : Number(form.hours);
  if (form.note !== (rec.note ?? "")) body.note = form.note || null;
  if (form.ppv !== undefined && form.ppv !== !!rec.pay_per_visit) body.pay_per_visit = form.ppv;
  if (!form.ppv && form.enrollment !== undefined && form.enrollment !== String(rec.enrollment_id ?? "")) {
    body.enrollment_id = form.enrollment === "" ? null : Number(form.enrollment);
  }
  if (form.fee !== undefined && form.fee !== (rec.fee == null ? "" : String(rec.fee))) body.fee = form.fee === "" ? null : Number(form.fee);
  if (form.teacher !== undefined && form.teacher !== String(rec.teacher_id ?? "")) body.teacher_id = form.teacher === "" ? null : Number(form.teacher);
  return body;
}

export function EditAttendanceDialog({ record, onClose, onSaved }: { record: Attendance; onClose: () => void; onSaved: () => void }) {
  const [form, setForm] = useState({
    status: record.status,
    check_in: toLocalInput(record.check_in_at),
    check_out: toLocalInput(record.check_out_at),
    hours: record.billable_hours == null ? "" : String(record.billable_hours),
    note: record.note ?? "",
    enrollment: String(record.enrollment_id ?? ""),
    fee: record.fee == null ? "" : String(record.fee),
    teacher: String(record.teacher_id ?? ""),
    ppv: record.pay_per_visit,
  });
  const [packages, setPackages] = useState<Enrollment[]>([]);
  const teachers = useTeachers();
  const { toast } = useFeedback();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const oldRows = partRowsOf(record);
  const [multi, setMulti] = useState(oldRows.length > 0);
  const [rows, setRows] = useState<PartRow[]>(oldRows);

  useEffect(() => {
    api<Enrollment[]>(`/api/students/${record.student_id}/enrollments`).then(setPackages).catch(() => {});
  }, [record.id, record.student_id]);

  const defaultTime = (t: string) => `${record.attend_date}T${t}`;
  const editNoMakeup = !form.ppv && !!packages.find((p) => String(p.id) === form.enrollment)?.no_makeup;

  async function submit(e: FormEvent) {
    e.preventDefault();
    const body = buildEditPayload(record, multi ? { ...form, teacher: String(record.teacher_id ?? "") } : form);
    if (form.status === "present" && multi) {
      const p = partsBody((form.check_in || record.attend_date).slice(0, 10), rows);
      if ("error" in p) { setError(p.error); return; }
      if (JSON.stringify(rows) !== JSON.stringify(oldRows)) body.teachers = p.parts;
    } else if (oldRows.length) {
      body.teachers = [];
      if (form.teacher !== "") body.teacher_id = Number(form.teacher);
      else body.teacher_id = null;
    }
    setBusy(true);
    setError("");
    try {
      await api(`/api/attendance/${record.id}`, { method: "PATCH", json: body });
      notifyAttendanceChanged();
      toast("Saved");
      onSaved();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!(await confirmDelete(record))) return;
    setBusy(true);
    try {
      await deleteAttendance(record.id);
      notifyAttendanceChanged();
      toast("ลบการเช็คชื่อแล้ว");
      onSaved();
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle>Edit check-in · {record.student_nickname}</DialogTitle>
          <DialogDescription>{fmtThaiDate(record.attend_date)}</DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2">
          <Field label="Status">
            <Select value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value as AttStatus })}>
              {Object.entries(STATUS_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </Select>
          </Field>
          {form.status === "present" ? (
            <Field label="Billable hours (blank = from times)">
              <Input type="number" step="0.5" min="0" max="24" value={form.hours} onChange={(e) => setForm({ ...form, hours: e.target.value })} />
            </Field>
          ) : (
            <p className="self-end pb-2 text-xs text-muted-foreground">
              {editNoMakeup ? "คอร์สไม่ชดเชย: ลา/ขาดหักโควตาเหมือนมาเรียน (ชั่วโมงตามช่วงเวลาที่ลา)" : "ลา/ขาด: ไม่หักโควตา (ชดเชยได้)"}
            </p>
          )}
          <Field label={form.status === "present" ? "Check-in time" : "Leave from (เวลาเริ่มที่ลา)"} required={form.status === "leave"}>
            <DateTimeInput value={form.check_in} fallback={defaultTime("16:00")} onChange={(v) => setForm({ ...form, check_in: v })} />
          </Field>
          <Field label={form.status === "present" ? "Check-out time" : "Leave to (เวลาจบที่ลา)"} required={form.status === "leave"}>
            <DateTimeInput value={form.check_out} fallback={defaultTime("18:00")} onChange={(v) => setForm({ ...form, check_out: v })} />
          </Field>
          <Field label="Course" hint={form.ppv ? "จ่ายรายครั้ง: ไม่ตัดชั่วโมง" : form.enrollment === "" ? "ยังไม่ระบุคอร์ส — ยังไม่ตัดชั่วโมง" : undefined}>
            <Select value={form.ppv ? "" : form.enrollment} disabled={form.ppv} onChange={(e) => setForm({ ...form, enrollment: e.target.value })}>
              <option value="">— ยังไม่ระบุ —</option>
              {packages.filter((p) => !p.is_archived || p.id === record.enrollment_id).map((p) => (
                <option key={p.id} value={p.id}>{p.course_name} (เหลือ {fmtQuota(p.remaining, p.quota_unit)})</option>
              ))}
            </Select>
            <label className="mt-1 flex items-center gap-1.5 text-sm">
              <input type="checkbox" checked={form.ppv} onChange={(e) => setForm({ ...form, ppv: e.target.checked })} />Pay per visit (รายครั้ง)
            </label>
          </Field>
          {form.ppv ? (
            <Field label="Fee (฿)" hint="ว่าง = คิดอัตโนมัติจากอัตรารายชั่วโมง × ชั่วโมง">
              <Input type="number" min="0" value={form.fee} onChange={(e) => setForm({ ...form, fee: e.target.value })} />
            </Field>
          ) : <div />}
          {form.status === "present" ? (
            <Field label="Teacher" hint={multi ? undefined : "ครูที่สอนครั้งนี้ (ครูสอนแทน = เลือกคนนั้น)"} className={multi ? "sm:col-span-2" : undefined}>
              <TeacherPicker teachers={teachers} multi={multi} onMulti={setMulti} teacher={form.teacher} onTeacher={(v) => setForm({ ...form, teacher: v })}
                rows={rows} onRows={setRows} from={form.check_in.slice(11, 16)} to={form.check_out.slice(11, 16)} />
            </Field>
          ) : (
            <Field label="Teacher" hint="ครูที่สอนครั้งนี้ (ครูสอนแทน = เลือกคนนั้น)">
              <TeacherSelect teachers={teachers} value={form.teacher} onChange={(v) => setForm({ ...form, teacher: v })} />
            </Field>
          )}
          <Field label="Note" className="sm:col-span-2"><Input value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} /></Field>
          {error && <p className="text-sm text-destructive sm:col-span-2">{error}</p>}
          <div className="flex justify-between gap-2 sm:col-span-2">
            <Button type="button" variant="destructive" disabled={busy} onClick={() => void remove()}><Trash2 className="h-4 w-4" />Delete</Button>
            <div className="flex gap-2">
              <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
              <Button type="submit" disabled={busy}>Save</Button>
            </div>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export function ManualCheckinDialog({ defaultDate, onClose, onSaved }: { defaultDate: string; onClose: () => void; onSaved: () => void }) {
  const [students, setStudents] = useState<Student[]>([]);
  const [q, setQ] = useState("");
  const [studentId, setStudentId] = useState<number | null>(null);
  const [day, setDay] = useState(defaultDate);
  const [status, setStatus] = useState<AttStatus>("present");
  const [cin, setCin] = useState("16:00");
  const [cout, setCout] = useState("");
  const [note, setNote] = useState("");
  const [packages, setPackages] = useState<Enrollment[]>([]);
  const [pkg, setPkg] = useState("auto");
  const [fee, setFee] = useState("");
  const [teacher, setTeacher] = useState("");
  const [multi, setMulti] = useState(false);
  const [rows, setRows] = useState<PartRow[]>([]);
  const teachers = useTeachers();
  const { toast } = useFeedback();
  const [leaves, setLeaves] = useState<Attendance[]>([]);
  const [makeupFor, setMakeupFor] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const usable = packages.filter((p) => !p.is_archived && (p.status === "active" || p.status === "low"));

  const keepPicksFor = useRef<number | null>(null);  // a restored draft sets the student and its course together: don't reset the course
  const draft = useFormDraft("manual-checkin", { q, studentId, day, status, cin, cout, note, pkg, fee, teacher, makeupFor }, (d) => {
    keepPicksFor.current = d.studentId;
    setQ(d.q); setStudentId(d.studentId); setDay(d.day); setStatus(d.status); setCin(d.cin); setCout(d.cout);
    setNote(d.note); setPkg(d.pkg); setFee(d.fee); setTeacher(d.teacher); setMakeupFor(d.makeupFor);
  });
  useEffect(() => {
    if (!studentId) { setPackages([]); setLeaves([]); return; }
    if (keepPicksFor.current === studentId) keepPicksFor.current = null;
    else { setPkg("auto"); setMakeupFor(""); }
    api<Enrollment[]>(`/api/students/${studentId}/enrollments`).then(setPackages).catch(() => {});
    api<Attendance[]>(`/api/students/${studentId}/makeup-candidates`).then(setLeaves).catch(() => {});
  }, [studentId]);

  useEffect(() => {
    const t = window.setTimeout(() => {
      api<Student[]>(`/api/students?status=active${q ? `&q=${encodeURIComponent(q)}` : ""}`).then(setStudents).catch(() => {});
    }, 200);
    return () => window.clearTimeout(t);
  }, [q]);

  const chosen = pkg !== "auto" && pkg !== "none" ? usable.find((p) => String(p.id) === pkg) : pkg === "auto" && usable.length === 1 ? usable[0] : undefined;
  const noMakeup = !!chosen?.no_makeup;
  // every leave says which hours were missed; an absence too in an hour-based no-make-up course
  const needLeaveTime = status === "leave" || (status === "absent" && noMakeup && chosen?.quota_unit === "hour");

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!studentId) { setError("กรุณาเลือกนักเรียน"); return; }
    if (!day) { setError("กรุณากรอกวันที่"); return; }
    if (status === "present" && !cin) { setError("กรุณากรอกเวลาเข้า"); return; }
    if (needLeaveTime && (!cin || !cout)) { setError("กรุณาใส่ช่วงเวลาที่ลา (เวลาเริ่ม และเวลาจบ)"); return; }
    let parts: { teacher_id: number; start_at: string; end_at: string }[] | null = null;
    if (status === "present" && multi) {
      const p = partsBody(day, rows);
      if ("error" in p) { setError(p.error); return; }
      parts = p.parts;
    }
    setBusy(true);
    setError("");
    try {
      await api("/api/attendance", {
        method: "POST",
        json: {
          student_id: studentId, attend_date: day, status, note: note || null,
          enrollment_id: pkg !== "auto" && pkg !== "none" ? Number(pkg) : null,
          no_package: pkg === "none",
          fee: fee === "" ? null : Number(fee),
          teacher_id: teacher && !parts ? Number(teacher) : null,
          teachers: parts,
          makeup_for_id: status === "present" && makeupFor ? Number(makeupFor) : null,
          check_in_at: cin && (status === "present" || cout) ? `${day}T${cin}:00` : null,
          check_out_at: cout && cin ? `${day}T${cout}:00` : null,
        },
      });
      draft.clear();
      notifyAttendanceChanged();
      toast("บันทึกการเช็คชื่อแล้ว");
      onSaved();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Manual check-in</DialogTitle>
          <DialogDescription>ใช้เมื่อนักเรียนลืม/ทำบัตรหาย หรือบันทึกย้อนหลัง</DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} noValidate className="space-y-3">
          <DraftNote draft={draft} />
          <RequiredNote />
          <Field label="Student" required>
            <Input placeholder="ค้นหาชื่อ / ชื่อเล่น / รหัส" value={q} onChange={(e) => setQ(e.target.value)} />
            <div className="mt-1 max-h-40 overflow-y-auto rounded-md border border-border">
              {students.map((s) => (
                <button type="button" key={s.id} onClick={() => setStudentId(s.id)}
                  className={`block w-full px-3 py-1.5 text-left text-sm hover:bg-muted ${studentId === s.id ? "bg-primary/10 font-semibold" : ""}`}>
                  {s.nickname} · {s.first_name} {s.last_name} <span className="text-xs text-muted-foreground">{s.student_code}</span>
                </button>
              ))}
              {!students.length && <div className="px-3 py-2 text-sm text-muted-foreground">ไม่พบ</div>}
            </div>
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Date" required><DateInput value={day} onChange={setDay} /></Field>
            <Field label="Status">
              <Select value={status} onChange={(e) => setStatus(e.target.value as AttStatus)}>
                {Object.entries(STATUS_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </Select>
            </Field>
            {status === "present" ? (
              <>
                <Field label="Check-in time" required><Input type="time" value={cin} onChange={(e) => setCin(e.target.value)} /></Field>
                <Field label="Check-out time"><Input type="time" value={cout} onChange={(e) => setCout(e.target.value)} /></Field>
              </>
            ) : (
              <>
                <Field label="Leave from" required={needLeaveTime}><Input type="time" value={cin} onChange={(e) => setCin(e.target.value)} /></Field>
                <Field label="Leave to" required={needLeaveTime}><Input type="time" value={cout} onChange={(e) => setCout(e.target.value)} /></Field>
                <p className={`col-span-2 text-xs ${noMakeup ? "text-amber-700" : "text-muted-foreground"}`}>
                  {noMakeup
                    ? `คอร์สไม่ชดเชย: ลา/ขาดหักโควตาเหมือนมาเรียน${chosen?.quota_unit === "hour" ? " ตามจำนวนชั่วโมงของช่วงเวลาที่ลา" : " 1 ครั้ง"} และเรียนชดเชยไม่ได้`
                    : status === "leave" ? "ใส่ช่วงเวลาที่ลาทุกครั้ง (คอร์สชดเชยได้: ลาไม่หักโควตา เรียนชดเชยได้)" : "ขาด: ช่วงเวลาใส่หรือไม่ใส่ก็ได้ (คอร์สชดเชยได้ ไม่หักโควตา)"}
                </p>
              </>
            )}
          </div>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Course" hint={pkg === "auto" ? "มีคอร์สเดียว = ใช้คอร์สนั้น · ไม่มี = รายครั้ง · หลายคอร์ส = เลือกทีหลังได้" : undefined}>
              <Select value={pkg} onChange={(e) => setPkg(e.target.value)}>
                <option value="auto">อัตโนมัติ / เลือกทีหลัง</option>
                <option value="none">Pay per visit (รายครั้ง)</option>
                {usable.map((p) => <option key={p.id} value={p.id}>{p.course_name} (เหลือ {fmtQuota(p.remaining, p.quota_unit)})</option>)}
              </Select>
            </Field>
            {pkg === "none" ? (
              <Field label="Fee (฿)" hint="ว่าง = อัตรารายชั่วโมง × ชั่วโมง"><Input type="number" min="0" value={fee} onChange={(e) => setFee(e.target.value)} /></Field>
            ) : <div />}
            {!(status === "present" && multi) && (
              <Field label="Teacher" hint="ว่าง = ไม่ระบุ (School · ไม่มีค่าสอน)">
                {status === "present"
                  ? <TeacherPicker teachers={teachers} multi={false} onMulti={setMulti} teacher={teacher} onTeacher={setTeacher} rows={rows} onRows={setRows} from={cin} to={cout} />
                  : <TeacherSelect teachers={teachers} value={teacher} onChange={setTeacher} />}
              </Field>
            )}
          </div>
          {status === "present" && multi && (
            <Field label="Teachers">
              <TeacherPicker teachers={teachers} multi onMulti={setMulti} teacher={teacher} onTeacher={setTeacher} rows={rows} onRows={setRows} from={cin} to={cout} />
            </Field>
          )}
          {status === "present" && leaves.length > 0 && (
            <Field label="Make-up for a leave day">
              <Select value={makeupFor} onChange={(e) => setMakeupFor(e.target.value)}>
                <option value="">— ไม่ใช่การชดเชย —</option>
                {leaves.map((l) => <option key={l.id} value={l.id}>ลาวันที่ {fmtThaiDate(l.attend_date)}{l.course_name ? ` · ${l.course_name}` : ""}</option>)}
              </Select>
            </Field>
          )}
          <Field label="Note"><Input value={note} onChange={(e) => setNote(e.target.value)} placeholder="เช่น ลืมบัตร" /></Field>
          {error && <p className="text-sm text-destructive">{error}</p>}
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
            <Button type="submit" disabled={busy}>Save</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function TeacherSelect({ teachers, value, onChange }: { teachers: Teacher[]; value: string; onChange: (v: string) => void }) {
  return (
    <Select value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">— ไม่ระบุ —</option>
      {teachers.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
    </Select>
  );
}

/** Ask before deleting a check-in (quota it used is given back). */
export async function confirmDelete(rec: Pick<Attendance, "attend_date" | "student_nickname">): Promise<boolean> {
  return window.confirm(`Delete this check-in?\nลบการเช็คชื่อของ ${rec.student_nickname ?? ""} วันที่ ${fmtThaiDate(rec.attend_date)}\n(ถ้าตัดโควตาไปแล้ว ระบบจะคืนโควตาให้)`);
}

export async function deleteAttendance(id: number): Promise<void> {
  await api(`/api/attendance/${id}`, { method: "DELETE" });
}

/** "YYYY-MM-DDTHH:MM" as a DD/MM/YYYY date box + a 24h time box. */
function DateTimeInput({ value, onChange, fallback }: { value: string; onChange: (v: string) => void; fallback: string }) {
  const [d, t] = value ? [value.slice(0, 10), value.slice(11, 16)] : ["", ""];
  const set = (nd: string, nt: string) => onChange(nd && nt ? `${nd}T${nt}` : nd ? `${nd}T${fallback.slice(11, 16)}` : "");
  return (
    <div className="flex gap-1">
      <DateInput value={d} onChange={(nd) => set(nd, t)} className="flex-1" />
      <Input type="time" value={t} className="w-28" onFocus={() => !value && onChange(fallback)} onChange={(e) => set(d || fallback.slice(0, 10), e.target.value)} />
    </div>
  );
}
