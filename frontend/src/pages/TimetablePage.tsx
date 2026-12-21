import { useEffect, useMemo, useState } from "react";
import { useParams } from "react-router-dom";
import { ChevronLeft, ChevronRight, Printer } from "lucide-react";
import { api, type ClassSession, type Teacher } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { addDays, fmtThaiDate, monthGrid, todayBkk, WEEKDAYS_MON, weekStart } from "@/lib/time";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/input";

const MONTHS_TH = ["มกราคม", "กุมภาพันธ์", "มีนาคม", "เมษายน", "พฤษภาคม", "มิถุนายน", "กรกฎาคม", "สิงหาคม", "กันยายน", "ตุลาคม", "พฤศจิกายน", "ธันวาคม"];

/** Per-teacher timetable, weekly or monthly; printable (browser → Save as PDF).
 *  Teachers reach this page for themselves only (the API forces their own teacher_id). */
export default function TimetablePage() {
  const { user } = useAuth();
  const params = useParams();
  const isTeacher = user?.role === "teacher";
  const [teachers, setTeachers] = useState<Teacher[]>([]);
  const [teacherId, setTeacherId] = useState(params.teacherId ?? "");
  const [mode, setMode] = useState<"week" | "month">("week");
  const [anchor, setAnchor] = useState(todayBkk());
  const [sessions, setSessions] = useState<ClassSession[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    if (isTeacher) return;
    void api<Teacher[]>("/api/teachers").then((t) => {
      setTeachers(t);
      setTeacherId((cur) => cur || (t[0] ? String(t[0].id) : ""));
    });
  }, [isTeacher]);

  const [start, end] = useMemo(() => {
    if (mode === "week") { const s = weekStart(anchor); return [s, addDays(s, 6)]; }
    const [y, m] = [Number(anchor.slice(0, 4)), Number(anchor.slice(5, 7))];
    const next = m === 12 ? `${y + 1}-01-01` : `${y}-${String(m + 1).padStart(2, "0")}-01`;
    return [`${anchor.slice(0, 7)}-01`, addDays(next, -1)];
  }, [mode, anchor]);

  useEffect(() => {
    if (!isTeacher && !teacherId) return;
    const q = new URLSearchParams({ start, end });
    if (!isTeacher) q.set("teacher_id", teacherId);
    api<ClassSession[]>(`/api/schedule/sessions?${q}`)
      .then((s) => { setSessions(s); setError(""); })
      .catch((e: Error) => { setSessions([]); setError(e.message); });
  }, [start, end, teacherId, isTeacher]);

  const name = isTeacher ? user?.display_name : teachers.find((t) => String(t.id) === teacherId)?.name;
  const shift = (dir: number) => {
    if (mode === "week") return setAnchor(addDays(anchor, 7 * dir));
    const d = new Date(Date.UTC(Number(anchor.slice(0, 4)), Number(anchor.slice(5, 7)) - 1 + dir, 1));
    setAnchor(d.toISOString().slice(0, 10));
  };
  const active = sessions.filter((s) => s.status === "normal");
  const hours = active.reduce((sum, s) => sum + minutes(s.end_time) - minutes(s.start_time), 0) / 60;

  return (
    <div className="space-y-4">
      <style>{"@page { size: A4 landscape; margin: 10mm; }"}</style>
      <div className="no-print flex flex-wrap items-center gap-2">
        <h1 className="mr-auto text-2xl font-bold">{isTeacher ? "ตารางสอนของฉัน" : "ตารางสอนครู"}</h1>
        {!isTeacher && (
          <Select value={teacherId} onChange={(e) => setTeacherId(e.target.value)} className="w-40">
            {teachers.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
          </Select>
        )}
        <Select value={mode} onChange={(e) => setMode(e.target.value as "week" | "month")} className="w-32">
          <option value="week">รายสัปดาห์</option>
          <option value="month">รายเดือน</option>
        </Select>
        <Button size="icon" variant="outline" onClick={() => shift(-1)} title="ก่อนหน้า"><ChevronLeft className="h-4 w-4" /></Button>
        <Button size="sm" variant="ghost" onClick={() => setAnchor(todayBkk())}>วันนี้</Button>
        <Button size="icon" variant="outline" onClick={() => shift(1)} title="ถัดไป"><ChevronRight className="h-4 w-4" /></Button>
        <Button variant="outline" onClick={() => window.print()}><Printer className="h-4 w-4" />พิมพ์ / PDF</Button>
      </div>
      {error && <p className="text-sm text-destructive">{error}</p>}

      <div>
        <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-xl font-bold">ตารางสอน · {name ?? ""}</h2>
          <div className="text-sm">
            {mode === "week" ? `${fmtThaiDate(start)} – ${fmtThaiDate(end)}` : `${MONTHS_TH[Number(start.slice(5, 7)) - 1]} ${Number(start.slice(0, 4)) + 543}`}
            {" · "}{active.length} คาบ · {hours.toLocaleString("th-TH")} ชม.
          </div>
        </div>
        {mode === "week" ? <WeekTable start={start} sessions={sessions} /> : <MonthTable start={start} sessions={sessions} />}
        <div className="mt-2 text-xs text-muted-foreground">รร.สอนพิเศษครูหมวย · พิมพ์เมื่อ {fmtThaiDate(todayBkk())}</div>
      </div>
    </div>
  );
}

function minutes(t: string) {
  const [h, m] = t.split(":").map(Number);
  return h * 60 + m;
}

function Item({ s }: { s: ClassSession }) {
  const cancelled = s.status === "cancelled";
  return (
    <div className={`mb-1 rounded border px-1.5 py-1 text-xs ${cancelled ? "border-dashed text-muted-foreground" : "border-blue-200 bg-blue-50"}`}>
      <div className={`font-semibold ${cancelled ? "line-through" : ""}`}>{s.start_time}–{s.end_time}</div>
      <div className={cancelled ? "line-through" : ""}>{s.label}</div>
      {s.room_name && <div className="text-muted-foreground">{s.room_name}</div>}
      {cancelled && <div className="font-semibold">ยกเลิก</div>}
    </div>
  );
}

function WeekTable({ start, sessions }: { start: string; sessions: ClassSession[] }) {
  return (
    <table className="w-full table-fixed border-collapse text-sm">
      <thead>
        <tr>
          {WEEKDAYS_MON.map((w, i) => (
            <th key={w} className="border border-border bg-muted p-1.5">{w}<div className="text-xs font-normal">{fmtThaiDate(addDays(start, i))}</div></th>
          ))}
        </tr>
      </thead>
      <tbody>
        <tr>
          {WEEKDAYS_MON.map((w, i) => {
            const d = addDays(start, i);
            return <td key={w} className="h-40 border border-border p-1 align-top">{sessions.filter((s) => s.session_date === d).map((s) => <Item key={s.id} s={s} />)}</td>;
          })}
        </tr>
      </tbody>
    </table>
  );
}

function MonthTable({ start, sessions }: { start: string; sessions: ClassSession[] }) {
  // monthGrid is Sunday-first; rebuild it Monday-first to match the rest of the timetable
  const days = monthGrid(Number(start.slice(0, 4)), Number(start.slice(5, 7))).filter(Boolean) as string[];
  const lead = (new Date(`${start}T00:00:00Z`).getUTCDay() + 6) % 7;
  const cells: (string | null)[] = [...Array<null>(lead).fill(null), ...days];
  while (cells.length % 7) cells.push(null);
  const weeks = Array.from({ length: cells.length / 7 }, (_, i) => cells.slice(i * 7, i * 7 + 7));
  return (
    <table className="w-full table-fixed border-collapse text-sm">
      <thead><tr>{WEEKDAYS_MON.map((w) => <th key={w} className="border border-border bg-muted p-1">{w}</th>)}</tr></thead>
      <tbody>
        {weeks.map((wk, i) => (
          <tr key={i}>
            {wk.map((d, j) => (
              <td key={j} className="h-24 border border-border p-1 align-top">
                {d && (
                  <>
                    <div className="text-xs font-semibold text-muted-foreground">{Number(d.slice(8))}</div>
                    {sessions.filter((s) => s.session_date === d).map((s) => <Item key={s.id} s={s} />)}
                  </>
                )}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
