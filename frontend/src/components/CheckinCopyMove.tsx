import { useState, type FormEvent } from "react";
import { api, STATUS_LABEL, type Attendance } from "@/lib/api";
import { fmtThaiDate, fmtTime, toLocalInput, todayBkk } from "@/lib/time";
import { useTeachers } from "@/lib/useTeachers";
import { notifyAttendanceChanged } from "@/lib/unassigned";
import { useFeedback } from "@/components/feedback";
import { partRowsOf, partsBody, TeacherPicker, type PartRow } from "@/components/TeacherParts";
import { Button } from "@/components/ui/button";
import { DateInput, Field, Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";

export type CopyMoveMode = "copy" | "move";

/** One line for a check-in in the calendar: "16:00–17:00 คณิต · ครูหมวย". */
export function checkinLabel(r: Attendance): string {
  const time = r.check_in_at ? `${fmtTime(r.check_in_at)}${r.check_out_at ? `–${fmtTime(r.check_out_at)}` : ""}` : STATUS_LABEL[r.status];
  const course = r.pay_per_visit ? "รายครั้ง" : r.course_name ?? (r.unassigned ? "ยังไม่ระบุคอร์ส" : "");
  const who = r.teacher_name ? `ครู${r.teacher_name}` : "";
  const rest = [course, who].filter(Boolean).join(" · ");
  return rest ? `${time} ${rest}` : time;
}

/** The request for copying `src` to `day` (a new check-in: same student, status, course, times, teachers). Exported for tests. */
export function copyBody(src: Attendance, day: string, cin: string, cout: string, teacher: string, parts: unknown[] | null) {
  return {
    student_id: src.student_id, attend_date: day, status: src.status,
    enrollment_id: src.pay_per_visit ? null : src.enrollment_id,
    no_package: src.pay_per_visit,
    check_in_at: cin ? `${day}T${cin}:00` : null,
    check_out_at: cout && cin ? `${day}T${cout}:00` : null,
    teacher_id: parts ? null : teacher ? Number(teacher) : null,
    teachers: parts,
  };
}

/** Copy (a new check-in, takes from the course again) or move (the same check-in on another day, nothing taken again).
 *  Times and teachers can be changed before saving; a day still to come is refused. */
export function CopyMoveDialog({ mode, record, day: initialDay, onClose, onSaved }: {
  mode: CopyMoveMode; record: Attendance; day: string; onClose: () => void; onSaved: () => void;
}) {
  const teachers = useTeachers();
  const { toast } = useFeedback();
  const [day, setDay] = useState(initialDay);
  const [cin, setCin] = useState(toLocalInput(record.check_in_at).slice(11, 16));
  const [cout, setCout] = useState(toLocalInput(record.check_out_at).slice(11, 16));
  const [teacher, setTeacher] = useState(String(record.teacher_id ?? ""));
  const oldRows = partRowsOf(record);
  const [multi, setMulti] = useState(oldRows.length > 0);
  const [rows, setRows] = useState<PartRow[]>(oldRows);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const present = record.status === "present";
  const today = todayBkk();

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!day) { setError("กรุณาเลือกวันที่"); return; }
    if (day > today) { setError("วันที่ยังไม่ถึง: เช็คชื่อล่วงหน้าไม่ได้"); return; }
    if (mode === "move" && day === record.attend_date && cin === toLocalInput(record.check_in_at).slice(11, 16)
        && cout === toLocalInput(record.check_out_at).slice(11, 16)) { setError("เลือกวันอื่นที่จะย้ายไป"); return; }
    if (present && !cin) { setError("กรุณากรอกเวลาเข้า"); return; }
    if (record.status === "leave" && (!cin || !cout)) { setError("การลาต้องใส่ช่วงเวลาที่ลา (เวลาเริ่ม และเวลาจบ)"); return; }
    let parts: { teacher_id: number; start_at: string; end_at: string }[] | null = null;
    if (present && multi) {
      const p = partsBody(day, rows);
      if ("error" in p) { setError(p.error); return; }
      parts = p.parts;
    }
    setBusy(true);
    setError("");
    try {
      if (mode === "copy") {
        await api("/api/attendance", { method: "POST", json: copyBody(record, day, cin, cout, teacher, parts) });
        toast(`คัดลอกไปวันที่ ${fmtThaiDate(day)} แล้ว`);
      } else {
        const body: Record<string, unknown> = {
          reason: `ย้ายจากวันที่ ${fmtThaiDate(record.attend_date)}`, attend_date: day,
          check_in_at: cin ? `${day}T${cin}:00` : null, check_out_at: cout && cin ? `${day}T${cout}:00` : null,
        };
        if (parts) body.teachers = parts;
        else {
          if (oldRows.length) body.teachers = [];
          body.teacher_id = teacher ? Number(teacher) : null;
        }
        await api(`/api/attendance/${record.id}`, { method: "PATCH", json: body });
        toast(`ย้ายไปวันที่ ${fmtThaiDate(day)} แล้ว`);
      }
      notifyAttendanceChanged();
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
          <DialogTitle>{mode === "copy" ? "Copy check-in" : "Move check-in"} · {record.student_nickname}</DialogTitle>
          <DialogDescription>
            {checkinLabel(record)} · จากวันที่ {fmtThaiDate(record.attend_date)}
            <br />
            {mode === "copy"
              ? "เพิ่มเช็คชื่อใหม่วันที่เลือก (คอร์สเดิม) · ตัดคอร์สอีกครั้ง · ของเดิมยังอยู่"
              : "ย้ายรายการนี้ไปวันที่เลือก · ไม่ตัดคอร์สเพิ่ม (ใช้แก้ตอนลงผิดวัน)"}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} noValidate className="grid gap-3 sm:grid-cols-2">
          <Field label="Date" required><DateInput value={day} onChange={setDay} /></Field>
          <Field label="Status"><Input value={STATUS_LABEL[record.status]} disabled /></Field>
          <Field label={present ? "Check-in time" : "Leave from"} required={present || record.status === "leave"}>
            <Input type="time" value={cin} onChange={(e) => setCin(e.target.value)} />
          </Field>
          <Field label={present ? "Check-out time" : "Leave to"} required={record.status === "leave"}>
            <Input type="time" value={cout} onChange={(e) => setCout(e.target.value)} />
          </Field>
          <Field label="Course" className="sm:col-span-2">
            <Input value={record.pay_per_visit ? "Pay per visit (รายครั้ง)" : record.course_name ?? "ยังไม่ระบุคอร์ส (เลือกทีหลัง)"} disabled />
          </Field>
          {present && (
            <Field label="Teacher" className="sm:col-span-2">
              <TeacherPicker teachers={teachers} multi={multi} onMulti={setMulti} teacher={teacher} onTeacher={setTeacher}
                rows={rows} onRows={setRows} from={cin} to={cout} />
            </Field>
          )}
          {error && <p className="text-sm text-destructive sm:col-span-2">{error}</p>}
          <div className="flex justify-end gap-2 sm:col-span-2">
            <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
            <Button type="submit" disabled={busy}>{mode === "copy" ? "Copy here" : "Move here"}</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
