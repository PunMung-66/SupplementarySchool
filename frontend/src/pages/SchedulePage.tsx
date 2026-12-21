import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { ChevronLeft, ChevronRight, Pencil, Plus } from "lucide-react";
import { api, type ClassSession, type Course, type Room, type SchoolClass, type Student, type Teacher } from "@/lib/api";
import { addDays, fmtThaiDate, todayBkk, WEEKDAYS_MON, weekStart } from "@/lib/time";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Field, Input, Select } from "@/components/ui/input";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Table, TBody, THead, Td, Th } from "@/components/ui/table";
import { SessionDialog } from "@/components/SessionDialog";

/** Weekly calendar of every session + recurring class management. */
export default function SchedulePage() {
  const [week, setWeek] = useState(() => weekStart(todayBkk()));
  const [filter, setFilter] = useState({ teacher_id: "", room_id: "", student_id: "" });
  const [sessions, setSessions] = useState<ClassSession[]>([]);
  const [teachers, setTeachers] = useState<Teacher[]>([]);
  const [rooms, setRooms] = useState<Room[]>([]);
  const [students, setStudents] = useState<Student[]>([]);
  const [courses, setCourses] = useState<Course[]>([]);
  const [classes, setClasses] = useState<SchoolClass[]>([]);
  const [open, setOpen] = useState<ClassSession | null>(null);
  const [editClass, setEditClass] = useState<SchoolClass | "new" | null>(null);
  const [newSession, setNewSession] = useState(false);

  const loadRefs = useCallback(async () => {
    const [t, r, s, c, cl] = await Promise.all([
      api<Teacher[]>("/api/teachers"), api<Room[]>("/api/rooms"), api<Student[]>("/api/students"),
      api<Course[]>("/api/courses"), api<SchoolClass[]>("/api/classes"),
    ]);
    setTeachers(t); setRooms(r); setStudents(s); setCourses(c); setClasses(cl);
  }, []);
  const loadWeek = useCallback(async () => {
    const q = new URLSearchParams({ start: week, end: addDays(week, 6) });
    Object.entries(filter).forEach(([k, v]) => v && q.set(k, v));
    setSessions(await api<ClassSession[]>(`/api/schedule/sessions?${q}`));
  }, [week, filter]);
  useEffect(() => { void loadRefs(); }, [loadRefs]);
  useEffect(() => { void loadWeek(); }, [loadWeek]);

  const days = useMemo(() => Array.from({ length: 7 }, (_, i) => addDays(week, i)), [week]);
  const today = todayBkk();
  const refresh = () => { setOpen(null); setEditClass(null); setNewSession(false); void loadRefs(); void loadWeek(); };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="mr-auto text-2xl font-bold">ตารางเรียน</h1>
        <Button variant="outline" onClick={() => setNewSession(true)}><Plus className="h-4 w-4" />คาบพิเศษ / ชดเชย</Button>
        <Button onClick={() => setEditClass("new")}><Plus className="h-4 w-4" />เพิ่มคลาสประจำ</Button>
      </div>

      <Card>
        <CardContent className="flex flex-wrap items-end gap-3 p-3">
          <div className="flex items-center gap-1">
            <Button size="icon" variant="outline" onClick={() => setWeek(addDays(week, -7))} title="สัปดาห์ก่อน"><ChevronLeft className="h-4 w-4" /></Button>
            <div className="min-w-56 text-center text-sm font-semibold">{fmtThaiDate(week)} – {fmtThaiDate(addDays(week, 6))}</div>
            <Button size="icon" variant="outline" onClick={() => setWeek(addDays(week, 7))} title="สัปดาห์ถัดไป"><ChevronRight className="h-4 w-4" /></Button>
            <Button size="sm" variant="ghost" onClick={() => setWeek(weekStart(today))}>สัปดาห์นี้</Button>
          </div>
          <Field label="ครู">
            <Select value={filter.teacher_id} onChange={(e) => setFilter({ ...filter, teacher_id: e.target.value })}>
              <option value="">ทั้งหมด</option>
              {teachers.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
            </Select>
          </Field>
          <Field label="ห้อง">
            <Select value={filter.room_id} onChange={(e) => setFilter({ ...filter, room_id: e.target.value })}>
              <option value="">ทั้งหมด</option>
              {rooms.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
            </Select>
          </Field>
          <Field label="นักเรียน">
            <Select value={filter.student_id} onChange={(e) => setFilter({ ...filter, student_id: e.target.value })}>
              <option value="">ทั้งหมด</option>
              {students.map((s) => <option key={s.id} value={s.id}>{s.nickname} ({s.student_code})</option>)}
            </Select>
          </Field>
        </CardContent>
      </Card>

      <div className="grid gap-2 md:grid-cols-7">
        {days.map((d, i) => {
          const list = sessions.filter((s) => s.session_date === d);
          return (
            <div key={d} className={`min-h-32 rounded-lg border p-2 ${d === today ? "border-primary bg-primary/5" : "border-border bg-white"}`}>
              <div className="mb-2 text-xs font-semibold text-muted-foreground">{WEEKDAYS_MON[i]} {Number(d.slice(8))}</div>
              <div className="space-y-1.5">
                {list.map((s) => <SessionChip key={s.id} s={s} onClick={() => setOpen(s)} />)}
                {!list.length && <div className="text-xs text-muted-foreground">-</div>}
              </div>
            </div>
          );
        })}
      </div>

      <h2 className="pt-2 text-lg font-semibold">คลาสประจำ (สร้างคาบให้อัตโนมัติทุกสัปดาห์)</h2>
      <Card>
        <CardContent className="p-0">
          <Table>
            <THead><tr><Th>คลาส</Th><Th>วัน/เวลา</Th><Th>ครู</Th><Th>ห้อง</Th><Th>ช่วงวันที่</Th><Th>นักเรียน</Th><Th></Th></tr></THead>
            <TBody>
              {classes.map((c) => (
                <tr key={c.id}>
                  <Td className="font-semibold">{c.label}{c.name && <div className="text-xs font-normal text-muted-foreground">{c.course_name}</div>}</Td>
                  <Td>{WEEKDAYS_MON[c.weekday]} {c.start_time}–{c.end_time}</Td>
                  <Td>{c.teacher_name}</Td>
                  <Td>{c.room_name ?? "-"}</Td>
                  <Td className="text-xs">{fmtThaiDate(c.start_date)} – {c.end_date ? fmtThaiDate(c.end_date) : "ไม่กำหนด"}</Td>
                  <Td>{c.student_count}</Td>
                  <Td><Button size="sm" variant="ghost" onClick={() => setEditClass(c)}><Pencil className="h-4 w-4" />แก้ไข</Button></Td>
                </tr>
              ))}
              {!classes.length && <tr><Td colSpan={7} className="text-center text-muted-foreground">ยังไม่มีคลาส</Td></tr>}
            </TBody>
          </Table>
        </CardContent>
      </Card>
      <p className="text-xs text-muted-foreground">นักเรียนจะอยู่ในคลาสเมื่อกำหนด “คลาสประจำ” ให้แพ็กเกจของเขาที่หน้านักเรียน</p>

      {open && <SessionDialog session={open} teachers={teachers} rooms={rooms} onClose={() => setOpen(null)} onSaved={refresh} />}
      {editClass && (
        <ClassDialog cls={editClass === "new" ? null : editClass} courses={courses} teachers={teachers} rooms={rooms}
          onClose={() => setEditClass(null)} onSaved={refresh} />
      )}
      {newSession && <OneOffDialog classes={classes} teachers={teachers} rooms={rooms} onClose={() => setNewSession(false)} onSaved={refresh} />}
    </div>
  );
}

function SessionChip({ s, onClick }: { s: ClassSession; onClick?: () => void }) {
  const cancelled = s.status === "cancelled";
  const tone = cancelled
    ? "border-dashed border-border bg-muted text-muted-foreground"
    : s.conflicts.length ? "border-red-300 bg-red-50" : "border-blue-200 bg-blue-50";
  return (
    <button type="button" onClick={onClick} className={`block w-full rounded-md border px-2 py-1 text-left text-xs hover:shadow ${tone}`}>
      <div className={`font-semibold ${cancelled ? "line-through" : ""}`}>{s.start_time}–{s.end_time}</div>
      <div className={cancelled ? "line-through" : ""}>{s.label}</div>
      <div className="text-muted-foreground">{s.teacher_name}{s.room_name && ` · ${s.room_name}`}</div>
      {cancelled && <div className="font-semibold">ยกเลิก</div>}
      {s.conflicts.length > 0 && !cancelled && <div className="font-semibold text-red-700">⚠ ชนกัน</div>}
      {s.note && <div className="italic text-muted-foreground">{s.note}</div>}
    </button>
  );
}

function ClassDialog({ cls, courses, teachers, rooms, onClose, onSaved }: {
  cls: SchoolClass | null; courses: Course[]; teachers: Teacher[]; rooms: Room[]; onClose: () => void; onSaved: () => void;
}) {
  const [f, setF] = useState({
    name: cls?.name ?? "",
    course_id: String(cls?.course_id ?? courses.find((c) => c.is_active)?.id ?? ""),
    teacher_id: String(cls?.teacher_id ?? teachers.find((t) => t.is_active)?.id ?? ""),
    room_id: String(cls?.room_id ?? ""),
    weekday: String(cls?.weekday ?? 0),
    start_time: cls?.start_time ?? "16:00",
    end_time: cls?.end_time ?? "18:00",
    start_date: cls?.start_date ?? todayBkk(),
    end_date: cls?.end_date ?? "",
  });
  const [error, setError] = useState("");
  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    const body = {
      name: f.name || null, teacher_id: Number(f.teacher_id), room_id: f.room_id ? Number(f.room_id) : null,
      weekday: Number(f.weekday), start_time: f.start_time, end_time: f.end_time,
      start_date: f.start_date, end_date: f.end_date || null,
    };
    try {
      if (cls) await api(`/api/classes/${cls.id}`, { method: "PATCH", json: body });
      else await api("/api/classes", { method: "POST", json: { ...body, course_id: Number(f.course_id) } });
      onSaved();
    } catch (err) {
      setError((err as Error).message);
    }
  }
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{cls ? "แก้ไขคลาสประจำ" : "เพิ่มคลาสประจำ"}</DialogTitle>
          <DialogDescription>
            {cls ? "มีผลกับคาบที่ยังไม่ถูกสร้าง ส่วนคาบที่มีในปฏิทินแล้วให้แก้ทีละคาบ" : "ระบบจะสร้างคาบให้ทุกสัปดาห์ตามวันและเวลานี้"}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2">
          <Field label="คอร์ส">
            <Select value={f.course_id} disabled={!!cls} onChange={(e) => setF({ ...f, course_id: e.target.value })}>
              {courses.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </Select>
          </Field>
          <Field label="ชื่อคลาส (ไม่ใส่ = ชื่อคอร์ส)">
            <Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="เช่น คณิต ม.2 กลุ่มเย็น" />
          </Field>
          <Field label="ครู">
            <Select value={f.teacher_id} onChange={(e) => setF({ ...f, teacher_id: e.target.value })}>
              {teachers.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
            </Select>
          </Field>
          <Field label="ห้อง">
            <Select value={f.room_id} onChange={(e) => setF({ ...f, room_id: e.target.value })}>
              <option value="">-</option>
              {rooms.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
            </Select>
          </Field>
          <Field label="วัน">
            <Select value={f.weekday} onChange={(e) => setF({ ...f, weekday: e.target.value })}>
              {WEEKDAYS_MON.map((w, i) => <option key={w} value={i}>{w}</option>)}
            </Select>
          </Field>
          <div className="grid grid-cols-2 gap-2">
            <Field label="เริ่ม"><Input type="time" value={f.start_time} onChange={(e) => setF({ ...f, start_time: e.target.value })} /></Field>
            <Field label="เลิก"><Input type="time" value={f.end_time} onChange={(e) => setF({ ...f, end_time: e.target.value })} /></Field>
          </div>
          <Field label="เริ่มวันที่"><Input type="date" value={f.start_date} onChange={(e) => setF({ ...f, start_date: e.target.value })} /></Field>
          <Field label="ถึงวันที่ (ไม่ใส่ = ไม่กำหนด)"><Input type="date" value={f.end_date} onChange={(e) => setF({ ...f, end_date: e.target.value })} /></Field>
          {!teachers.length && <p className="text-sm text-destructive sm:col-span-2">ยังไม่มีรายชื่อครู เพิ่มที่หน้า “ครู / ห้อง” ก่อน</p>}
          {error && <p className="text-sm text-destructive sm:col-span-2">{error}</p>}
          <div className="flex justify-end gap-2 sm:col-span-2">
            <Button type="button" variant="outline" onClick={onClose}>ยกเลิก</Button>
            <Button type="submit" disabled={!f.teacher_id || !f.course_id}>บันทึก</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function OneOffDialog({ classes, teachers, rooms, onClose, onSaved }: {
  classes: SchoolClass[]; teachers: Teacher[]; rooms: Room[]; onClose: () => void; onSaved: () => void;
}) {
  const [f, setF] = useState({
    title: "", class_id: "", teacher_id: String(teachers[0]?.id ?? ""), room_id: "",
    session_date: todayBkk(), start_time: "10:00", end_time: "12:00", note: "",
  });
  const [error, setError] = useState("");
  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    try {
      await api("/api/schedule/sessions", {
        method: "POST",
        json: {
          ...f, title: f.title || null, note: f.note || null, class_id: f.class_id ? Number(f.class_id) : null,
          teacher_id: Number(f.teacher_id), room_id: f.room_id ? Number(f.room_id) : null,
        },
      });
      onSaved();
    } catch (err) {
      setError((err as Error).message);
    }
  }
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>เพิ่มคาบพิเศษ / คาบชดเชย</DialogTitle>
          <DialogDescription>คาบครั้งเดียว ไม่ซ้ำทุกสัปดาห์</DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2">
          <Field label="ชื่อคาบ"><Input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} placeholder="เช่น ติวสอบกลางภาค" /></Field>
          <Field label="ของคลาส (ถ้ามี)">
            <Select value={f.class_id} onChange={(e) => setF({ ...f, class_id: e.target.value })}>
              <option value="">- ไม่ผูกคลาส -</option>
              {classes.map((c) => <option key={c.id} value={c.id}>{c.label} ({WEEKDAYS_MON[c.weekday]})</option>)}
            </Select>
          </Field>
          <Field label="ครู">
            <Select value={f.teacher_id} onChange={(e) => setF({ ...f, teacher_id: e.target.value })}>
              {teachers.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
            </Select>
          </Field>
          <Field label="ห้อง">
            <Select value={f.room_id} onChange={(e) => setF({ ...f, room_id: e.target.value })}>
              <option value="">-</option>
              {rooms.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
            </Select>
          </Field>
          <Field label="วันที่"><Input type="date" value={f.session_date} onChange={(e) => setF({ ...f, session_date: e.target.value })} /></Field>
          <div className="grid grid-cols-2 gap-2">
            <Field label="เริ่ม"><Input type="time" value={f.start_time} onChange={(e) => setF({ ...f, start_time: e.target.value })} /></Field>
            <Field label="เลิก"><Input type="time" value={f.end_time} onChange={(e) => setF({ ...f, end_time: e.target.value })} /></Field>
          </div>
          <Field label="หมายเหตุ" className="sm:col-span-2"><Input value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} /></Field>
          {error && <p className="text-sm text-destructive sm:col-span-2">{error}</p>}
          <div className="flex justify-end gap-2 sm:col-span-2">
            <Button type="button" variant="outline" onClick={onClose}>ยกเลิก</Button>
            <Button type="submit" disabled={!f.teacher_id}>บันทึก</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
