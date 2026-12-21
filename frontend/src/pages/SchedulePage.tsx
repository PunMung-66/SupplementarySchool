import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { Pencil, Plus, Printer, Trash2 } from "lucide-react";
import { api, type Course, type Room, type SchoolClass, type Teacher } from "@/lib/api";
import { fmtThaiDate, todayBkk, WEEKDAYS_MON } from "@/lib/time";
import { useFeedback, useRemove } from "@/components/feedback";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { checkRequired, DateInput, Field, Input, RequiredNote, Select } from "@/components/ui/input";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Table, TBody, THead, Td, Th } from "@/components/ui/table";
import { SchoolBrand } from "@/components/SchoolBrand";

/** Weekly board of the usual classes: which teacher, which room, which day and time.
 *  Information only — check-ins and pay never depend on it. */
export default function SchedulePage() {
  const [filter, setFilter] = useState({ teacher_id: "", room_id: "" });
  const [teachers, setTeachers] = useState<Teacher[]>([]);
  const [rooms, setRooms] = useState<Room[]>([]);
  const [courses, setCourses] = useState<Course[]>([]);
  const [classes, setClasses] = useState<SchoolClass[]>([]);
  const [edit, setEdit] = useState<SchoolClass | "new" | null>(null);
  const remove = useRemove();

  const load = useCallback(async () => {
    const [t, r, c, cl] = await Promise.all([
      api<Teacher[]>("/api/teachers"), api<Room[]>("/api/rooms"), api<Course[]>("/api/courses"), api<SchoolClass[]>("/api/classes"),
    ]);
    setTeachers(t); setRooms(r); setCourses(c); setClasses(cl);
  }, []);
  useEffect(() => { void load(); }, [load]);

  const today = todayBkk();
  const current = useMemo(() => classes.filter((c) => (!c.end_date || c.end_date >= today)), [classes, today]);
  const shown = current.filter((c) => (!filter.teacher_id || String(c.teacher_id) === filter.teacher_id)
    && (!filter.room_id || String(c.room_id) === filter.room_id));
  const todayWd = (new Date(`${today}T00:00:00Z`).getUTCDay() + 6) % 7;

  return (
    <div className="space-y-4">
      <div className="no-print flex flex-wrap items-center gap-2">
        <h1 className="mr-auto text-2xl font-bold">Schedule</h1>
        <Button variant="outline" onClick={() => window.print()}><Printer className="h-4 w-4" />Print</Button>
        <Button onClick={() => setEdit("new")}><Plus className="h-4 w-4" />Add class</Button>
      </div>
      <p className="no-print text-sm text-muted-foreground">
        ตารางนี้ไว้ให้ครูและเจ้าหน้าที่ดูว่าครูคนไหนสอนวันไหน ใช้ห้องไหน เท่านั้น — การตัดชั่วโมงและค่าสอนคิดจากการเช็คชื่อจริง ไม่ได้คิดจากตารางนี้
      </p>
      <div className="print-only hidden"><SchoolBrand showName /></div>

      <Card className="no-print">
        <CardContent className="flex flex-wrap items-end gap-3 p-3">
          <Field label="Teacher">
            <Select value={filter.teacher_id} onChange={(e) => setFilter({ ...filter, teacher_id: e.target.value })}>
              <option value="">All</option>
              {teachers.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
            </Select>
          </Field>
          <Field label="Room">
            <Select value={filter.room_id} onChange={(e) => setFilter({ ...filter, room_id: e.target.value })}>
              <option value="">All</option>
              {rooms.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
            </Select>
          </Field>
        </CardContent>
      </Card>

      <div className="grid gap-2 md:grid-cols-7">
        {WEEKDAYS_MON.map((w, i) => {
          const list = shown.filter((c) => c.weekday === i).sort((a, b) => a.start_time.localeCompare(b.start_time));
          return (
            <div key={w} className={`min-h-32 rounded-lg border p-2 ${i === todayWd ? "border-primary bg-primary/5" : "border-border bg-card"}`}>
              <div className="mb-2 text-xs font-semibold text-muted-foreground">{w}</div>
              <div className="space-y-1.5">
                {list.map((c) => (
                  <button key={c.id} type="button" onClick={() => setEdit(c)}
                    className={`block w-full rounded-md border px-2 py-1 text-left text-xs hover:shadow ${c.conflicts.length ? "border-red-300 bg-red-50 dark:bg-red-950/40" : "border-blue-200 bg-blue-50 dark:border-blue-900 dark:bg-blue-950/40"}`}>
                    <div className="font-semibold">{c.start_time}–{c.end_time}</div>
                    <div>{c.label}</div>
                    <div className="text-muted-foreground">{c.teacher_name}{c.room_name && ` · ${c.room_name}`}</div>
                    {c.conflicts.length > 0 && <div className="font-semibold text-red-700" title={c.conflicts.join("\n")}>⚠ ชนกัน</div>}
                  </button>
                ))}
                {!list.length && <div className="text-xs text-muted-foreground">-</div>}
              </div>
            </div>
          );
        })}
      </div>

      <h2 className="no-print pt-2 text-lg font-semibold">Classes</h2>
      <Card className="no-print">
        <CardContent className="p-0">
          <Table>
            <THead><tr><Th>Class</Th><Th>Day / time</Th><Th>Teacher</Th><Th>Room</Th><Th>Period</Th><Th></Th></tr></THead>
            <TBody>
              {classes.map((c) => (
                <tr key={c.id} className={c.end_date && c.end_date < today ? "opacity-60" : ""}>
                  <Td className="font-semibold">{c.label}{c.name && <div className="text-xs font-normal text-muted-foreground">{c.course_name}</div>}</Td>
                  <Td>{WEEKDAYS_MON[c.weekday]} {c.start_time}–{c.end_time}</Td>
                  <Td>{c.teacher_name}</Td>
                  <Td>{c.room_name ?? "-"}</Td>
                  <Td className="text-xs">{fmtThaiDate(c.start_date)} – {c.end_date ? fmtThaiDate(c.end_date) : "ไม่กำหนด"}</Td>
                  <Td className="whitespace-nowrap text-right">
                    <Button size="sm" variant="ghost" onClick={() => setEdit(c)}><Pencil className="h-4 w-4" />Edit</Button>
                    <Button size="sm" variant="ghost" className="text-destructive" aria-label={`Delete ${c.label}`}
                      onClick={async () => { if (await remove(`/api/classes/${c.id}`, "class", c.label)) void load(); }}>
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </Td>
                </tr>
              ))}
              {!classes.length && <tr><Td colSpan={6} className="text-center text-muted-foreground">ยังไม่มีคลาส</Td></tr>}
            </TBody>
          </Table>
        </CardContent>
      </Card>

      {edit && (
        <ClassDialog cls={edit === "new" ? null : edit} courses={courses} teachers={teachers} rooms={rooms}
          onClose={() => setEdit(null)} onSaved={() => { setEdit(null); void load(); }} />
      )}
    </div>
  );
}

function ClassDialog({ cls, courses, teachers, rooms, onClose, onSaved }: {
  cls: SchoolClass | null; courses: Course[]; teachers: Teacher[]; rooms: Room[]; onClose: () => void; onSaved: () => void;
}) {
  const { toast } = useFeedback();
  const [f, setF] = useState({
    name: cls?.name ?? "",
    course_id: cls ? String(cls.course_id) : "",
    teacher_id: cls ? String(cls.teacher_id) : "",
    room_id: String(cls?.room_id ?? ""),
    weekday: String(cls?.weekday ?? 0),
    start_time: cls?.start_time ?? "16:00",
    end_time: cls?.end_time ?? "18:00",
    start_date: cls?.start_date ?? todayBkk(),
    end_date: cls?.end_date ?? "",
  });
  const [errs, setErrs] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const set = (k: keyof typeof f, v: string) => { setF((p) => ({ ...p, [k]: v })); setErrs((p) => ({ ...p, [k]: "" })); };
  // picking a course suggests its usual teacher
  const pickCourse = (id: string) => {
    const c = courses.find((x) => String(x.id) === id);
    setF((p) => ({ ...p, course_id: id, teacher_id: p.teacher_id || (c?.teacher_id ? String(c.teacher_id) : "") }));
    setErrs((p) => ({ ...p, course_id: "" }));
  };
  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    const missing = checkRequired(f, { course_id: "คอร์ส", teacher_id: "ครู", start_time: "เวลาเริ่ม", end_time: "เวลาเลิก" });
    if (f.start_time && f.end_time && f.end_time <= f.start_time) missing.end_time = "เวลาเลิกต้องหลังเวลาเริ่ม";
    setErrs(missing);
    if (Object.keys(missing).length) return;
    const body = {
      name: f.name || null, teacher_id: Number(f.teacher_id), room_id: f.room_id ? Number(f.room_id) : null,
      weekday: Number(f.weekday), start_time: f.start_time, end_time: f.end_time,
      start_date: f.start_date || null, end_date: f.end_date || null,
    };
    try {
      if (cls) await api(`/api/classes/${cls.id}`, { method: "PATCH", json: body });
      else await api("/api/classes", { method: "POST", json: { ...body, course_id: Number(f.course_id) } });
      toast(cls ? "Saved" : "เพิ่มคลาสแล้ว");
      onSaved();
    } catch (err) {
      setError((err as Error).message);
    }
  }
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{cls ? "Edit class" : "Add class"}</DialogTitle>
          <DialogDescription>ใช้แสดงในตารางเท่านั้น ไม่มีผลกับการเช็คชื่อหรือการตัดชั่วโมง</DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} noValidate className="grid gap-3 sm:grid-cols-2">
          <RequiredNote />
          <Field label="Course" required error={errs.course_id} className="sm:col-start-1">
            <Select value={f.course_id} disabled={!!cls} aria-invalid={!!errs.course_id} onChange={(e) => pickCourse(e.target.value)}>
              <option value="">— เลือกคอร์ส —</option>
              {courses.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </Select>
          </Field>
          <Field label="Class name">
            <Input value={f.name} onChange={(e) => set("name", e.target.value)} placeholder="เช่น คณิต ม.2 กลุ่มเย็น" />
          </Field>
          <Field label="Teacher" required error={errs.teacher_id}>
            <Select value={f.teacher_id} aria-invalid={!!errs.teacher_id} onChange={(e) => set("teacher_id", e.target.value)}>
              <option value="">— เลือกครู —</option>
              {teachers.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
            </Select>
          </Field>
          <Field label="Room">
            <Select value={f.room_id} onChange={(e) => set("room_id", e.target.value)}>
              <option value="">-</option>
              {rooms.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
            </Select>
          </Field>
          <Field label="Day" required>
            <Select value={f.weekday} onChange={(e) => set("weekday", e.target.value)}>
              {WEEKDAYS_MON.map((w, i) => <option key={w} value={i}>{w}</option>)}
            </Select>
          </Field>
          <div className="grid grid-cols-2 gap-2">
            <Field label="Start" required error={errs.start_time}><Input type="time" value={f.start_time} onChange={(e) => set("start_time", e.target.value)} /></Field>
            <Field label="End" required error={errs.end_time}><Input type="time" value={f.end_time} aria-invalid={!!errs.end_time} onChange={(e) => set("end_time", e.target.value)} /></Field>
          </div>
          <Field label="From date"><DateInput value={f.start_date} onChange={(v) => set("start_date", v)} /></Field>
          <Field label="Until date" hint="ว่าง = ไม่กำหนด"><DateInput value={f.end_date} onChange={(v) => set("end_date", v)} /></Field>
          {!teachers.length && <p className="text-sm text-destructive sm:col-span-2">ยังไม่มีรายชื่อครู เพิ่มที่หน้า “Teachers & Rooms” ก่อน</p>}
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
