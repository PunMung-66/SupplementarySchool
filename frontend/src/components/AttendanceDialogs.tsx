import { useEffect, useState, type FormEvent } from "react";
import { api, FIELD_LABEL, STATUS_LABEL, type AttStatus, type Attendance, type AttendanceEdit, type Student } from "@/lib/api";
import { fmtThaiDate, toLocalInput } from "@/lib/time";
import { Button } from "@/components/ui/button";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";

/** Build the PATCH body: only fields that changed, plus the required reason. Exported for tests. */
export function buildEditPayload(
  rec: Pick<Attendance, "status" | "check_in_at" | "check_out_at" | "billable_hours" | "note">,
  form: { status: AttStatus; check_in: string; check_out: string; hours: string; note: string },
  reason: string,
): Record<string, unknown> {
  const body: Record<string, unknown> = { reason };
  if (form.status !== rec.status) body.status = form.status;
  if (form.check_in !== toLocalInput(rec.check_in_at)) body.check_in_at = form.check_in || null;
  if (form.check_out !== toLocalInput(rec.check_out_at)) body.check_out_at = form.check_out || null;
  const oldHours = rec.billable_hours == null ? "" : String(rec.billable_hours);
  if (form.hours !== oldHours) body.billable_hours = form.hours === "" ? null : Number(form.hours);
  if (form.note !== (rec.note ?? "")) body.note = form.note || null;
  return body;
}

function fmtValue(field: string, v: string | null): string {
  if (v == null || v === "") return "-";
  if (field === "status") return STATUS_LABEL[v as AttStatus] ?? v;
  if (field.endsWith("_at")) return new Date(v).toLocaleString("th-TH", { timeZone: "Asia/Bangkok", dateStyle: "short", timeStyle: "short" });
  return v;
}

export function EditAttendanceDialog({ record, onClose, onSaved }: { record: Attendance; onClose: () => void; onSaved: () => void }) {
  const [form, setForm] = useState({
    status: record.status,
    check_in: toLocalInput(record.check_in_at),
    check_out: toLocalInput(record.check_out_at),
    hours: record.billable_hours == null ? "" : String(record.billable_hours),
    note: record.note ?? "",
  });
  const [reason, setReason] = useState("");
  const [history, setHistory] = useState<AttendanceEdit[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<AttendanceEdit[]>(`/api/attendance/${record.id}/edits`).then(setHistory).catch(() => {});
  }, [record.id]);

  const defaultTime = (t: string) => `${record.attend_date}T${t}`;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!reason.trim()) { setError("ต้องระบุเหตุผลในการแก้ไข"); return; }
    setBusy(true);
    setError("");
    try {
      await api(`/api/attendance/${record.id}`, { method: "PATCH", json: buildEditPayload(record, form, reason.trim()) });
      onSaved();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle>แก้ไขการเช็คชื่อ · {record.student_nickname}</DialogTitle>
          <DialogDescription>{fmtThaiDate(record.attend_date)} · ทุกการแก้ไขจะถูกบันทึกประวัติพร้อมเหตุผล</DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2">
          <Field label="สถานะ">
            <Select value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value as AttStatus })}>
              {Object.entries(STATUS_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </Select>
          </Field>
          <Field label="ชั่วโมงที่คิด (ว่าง = คำนวณจากเวลา)">
            <Input type="number" step="0.5" min="0" max="24" value={form.hours} onChange={(e) => setForm({ ...form, hours: e.target.value })} />
          </Field>
          {form.status === "present" && (
            <>
              <Field label="เวลาเข้า">
                <Input type="datetime-local" value={form.check_in} onFocus={() => !form.check_in && setForm({ ...form, check_in: defaultTime("16:00") })}
                  onChange={(e) => setForm({ ...form, check_in: e.target.value })} />
              </Field>
              <Field label="เวลาออก">
                <Input type="datetime-local" value={form.check_out} onFocus={() => !form.check_out && setForm({ ...form, check_out: defaultTime("18:00") })}
                  onChange={(e) => setForm({ ...form, check_out: e.target.value })} />
              </Field>
            </>
          )}
          <Field label="หมายเหตุ" className="sm:col-span-2"><Input value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} /></Field>
          <Field label="เหตุผลในการแก้ไข *" className="sm:col-span-2">
            <Textarea value={reason} onChange={(e) => setReason(e.target.value)} placeholder="เช่น เด็กสแกนออกช้ากว่าเวลาเลิกจริง" />
          </Field>
          {error && <p className="text-sm text-destructive sm:col-span-2">{error}</p>}
          <div className="flex justify-end gap-2 sm:col-span-2">
            <Button type="button" variant="outline" onClick={onClose}>ยกเลิก</Button>
            <Button type="submit" disabled={busy}>บันทึกการแก้ไข</Button>
          </div>
        </form>
        {history.length > 0 && (
          <div className="mt-5 border-t border-border pt-3">
            <div className="mb-2 text-sm font-semibold">ประวัติการแก้ไข</div>
            <ul className="max-h-48 space-y-1.5 overflow-y-auto text-xs">
              {history.map((h) => (
                <li key={h.id} className="rounded bg-muted px-2 py-1">
                  <span className="font-medium">{FIELD_LABEL[h.field] ?? h.field}</span>: {fmtValue(h.field, h.old_value)} → {fmtValue(h.field, h.new_value)}
                  <div className="text-muted-foreground">
                    “{h.reason}” · {h.edited_by_name} · {new Date(h.edited_at).toLocaleString("th-TH", { timeZone: "Asia/Bangkok", dateStyle: "short", timeStyle: "short" })}
                  </div>
                </li>
              ))}
            </ul>
          </div>
        )}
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
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const t = window.setTimeout(() => {
      api<Student[]>(`/api/students?status=active${q ? `&q=${encodeURIComponent(q)}` : ""}`).then(setStudents).catch(() => {});
    }, 200);
    return () => window.clearTimeout(t);
  }, [q]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!studentId) { setError("กรุณาเลือกนักเรียน"); return; }
    setBusy(true);
    setError("");
    try {
      await api("/api/attendance", {
        method: "POST",
        json: {
          student_id: studentId, attend_date: day, status, note: note || null,
          check_in_at: status === "present" && cin ? `${day}T${cin}:00` : null,
          check_out_at: status === "present" && cout ? `${day}T${cout}:00` : null,
        },
      });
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
          <DialogTitle>เช็คชื่อแบบแมนนวล</DialogTitle>
          <DialogDescription>ใช้เมื่อนักเรียนลืม/ทำบัตรหาย หรือบันทึกย้อนหลัง</DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="space-y-3">
          <Field label="นักเรียน *">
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
            <Field label="วันที่"><Input type="date" value={day} onChange={(e) => setDay(e.target.value)} required /></Field>
            <Field label="สถานะ">
              <Select value={status} onChange={(e) => setStatus(e.target.value as AttStatus)}>
                {Object.entries(STATUS_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </Select>
            </Field>
            {status === "present" && (
              <>
                <Field label="เวลาเข้า *"><Input type="time" value={cin} onChange={(e) => setCin(e.target.value)} required /></Field>
                <Field label="เวลาออก"><Input type="time" value={cout} onChange={(e) => setCout(e.target.value)} /></Field>
              </>
            )}
          </div>
          <Field label="หมายเหตุ"><Input value={note} onChange={(e) => setNote(e.target.value)} placeholder="เช่น ลืมบัตร" /></Field>
          {error && <p className="text-sm text-destructive">{error}</p>}
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={onClose}>ยกเลิก</Button>
            <Button type="submit" disabled={busy}>บันทึก</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
