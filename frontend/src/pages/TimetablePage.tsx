import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { Printer } from "lucide-react";
import { api, type SchoolClass, type Teacher } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtThaiDate, todayBkk, WEEKDAYS_MON } from "@/lib/time";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/input";
import { SchoolBrand } from "@/components/SchoolBrand";

const minutes = (t: string) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3, 5));

/** One teacher's usual weekly classes (information only); printable (browser → Save as PDF).
 *  Teachers see only their own (the API enforces it). */
export default function TimetablePage() {
  const { user } = useAuth();
  const params = useParams();
  const isTeacher = user?.role === "teacher";
  const [teachers, setTeachers] = useState<Teacher[]>([]);
  const [teacherId, setTeacherId] = useState(params.teacherId ?? "");
  const [classes, setClasses] = useState<SchoolClass[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    if (isTeacher) return;
    void api<Teacher[]>("/api/teachers").then((t) => {
      setTeachers(t);
      setTeacherId((cur) => cur || (t[0] ? String(t[0].id) : ""));
    });
  }, [isTeacher]);

  useEffect(() => {
    if (!isTeacher && !teacherId) return;
    api<SchoolClass[]>(`/api/timetable${isTeacher ? "" : `?teacher_id=${teacherId}`}`)
      .then((c) => { setClasses(c); setError(""); })
      .catch((e: Error) => { setClasses([]); setError(e.message); });
  }, [teacherId, isTeacher]);

  const today = todayBkk();
  const current = classes.filter((c) => !c.end_date || c.end_date >= today);
  const name = isTeacher ? user?.display_name : teachers.find((t) => String(t.id) === teacherId)?.name;
  const hours = current.reduce((s, c) => s + minutes(c.end_time) - minutes(c.start_time), 0) / 60;

  return (
    <div className="space-y-4">
      <style>{"@page { size: A4 landscape; margin: 10mm; }"}</style>
      <div className="no-print flex flex-wrap items-center gap-2">
        <h1 className="mr-auto text-2xl font-bold">{isTeacher ? "My timetable" : "Teacher timetable"}</h1>
        {!isTeacher && (
          <Select value={teacherId} onChange={(e) => setTeacherId(e.target.value)} className="w-44">
            {teachers.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
          </Select>
        )}
        <Button variant="outline" onClick={() => window.print()}><Printer className="h-4 w-4" />Print / PDF</Button>
      </div>
      {error && <p className="text-sm text-destructive">{error}</p>}

      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-3">
          <SchoolBrand imgClassName="h-12 w-12" hideName />
          <div>
            <div className="text-xl font-bold">ตารางสอน {name ?? ""}</div>
            <div className="text-sm text-muted-foreground">ตารางประจำสัปดาห์ · {current.length} คลาส · {hours.toFixed(1)} ชม./สัปดาห์</div>
          </div>
        </div>
        <div className="text-xs text-muted-foreground">พิมพ์ {fmtThaiDate(today)}</div>
      </div>

      <table className="w-full table-fixed border-collapse text-sm">
        <thead>
          <tr>{WEEKDAYS_MON.map((w) => <th key={w} className="border border-border bg-muted p-1.5">{w}</th>)}</tr>
        </thead>
        <tbody>
          <tr className="align-top">
            {WEEKDAYS_MON.map((w, i) => (
              <td key={w} className="h-40 border border-border p-1">
                {current.filter((c) => c.weekday === i).sort((a, b) => a.start_time.localeCompare(b.start_time)).map((c) => (
                  <div key={c.id} className="print-break mb-1 rounded border border-blue-200 bg-blue-50 p-1 text-xs dark:border-blue-900 dark:bg-blue-950/40">
                    <div className="font-semibold">{c.start_time}–{c.end_time}</div>
                    <div>{c.label}</div>
                    {c.room_name && <div className="text-muted-foreground">ห้อง {c.room_name}</div>}
                  </div>
                ))}
              </td>
            ))}
          </tr>
        </tbody>
      </table>
      {!current.length && !error && <p className="text-sm text-muted-foreground">ยังไม่มีคลาสประจำ</p>}
    </div>
  );
}
