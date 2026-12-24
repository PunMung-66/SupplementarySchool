import { useCallback, useEffect, useMemo, useState } from "react";
import { ChevronLeft, ChevronRight, ClipboardEdit, Copy, MoveRight, Pencil, RefreshCw, Trash2, X } from "lucide-react";
import { Link } from "react-router-dom";
import { api, baht, fmtQuota, STATUS_LABEL, type MissingFee, type Outstanding, type Attendance, type CheckinRow, type Course, type DayDetail, type Enrollment, PAY_STATUS, type PayStatus, type MonthSummary, type Student, type StudentMonth, type Teacher } from "@/lib/api";
import { CourseAssign, useUsableCourses } from "@/components/CourseAssign";
import { useFeedback } from "@/components/feedback";
import { StatusDot } from "@/components/StatusDot";
import { useTeachers } from "@/lib/useTeachers";
import { notifyAttendanceChanged, useUnassignedCount } from "@/lib/unassigned";
import { addDays, fmtDateOf, fmtThaiDate, fmtTime, hoursLabel, monthGrid, THAI_MONTHS, THAI_WEEKDAYS, todayBkk } from "@/lib/time";
import { checkinLabel, CopyMoveDialog, type CopyMoveMode } from "@/components/CheckinCopyMove";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Select } from "@/components/ui/input";
import { Table, TBody, THead, Td, Th } from "@/components/ui/table";
import { confirmDelete, deleteAttendance, EditAttendanceDialog, ManualCheckinDialog } from "@/components/AttendanceDialogs";
import { SearchBox } from "@/components/SearchBox";
import { DateInput, Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Pager } from "@/pages/StudentsPage";
import { cn } from "@/lib/utils";

export default function DashboardPage() {
  const today = todayBkk();
  const [ym, setYm] = useState(() => ({ y: Number(today.slice(0, 4)), m: Number(today.slice(5, 7)) }));
  const [selectedDay, setSelectedDay] = useState(today);
  const [month, setMonth] = useState<MonthSummary | null>(null);
  const [day, setDay] = useState<DayDetail | null>(null);
  const [students, setStudents] = useState<Student[]>([]);
  const [studentId, setStudentId] = useState<number | null>(null);
  const [studentMonth, setStudentMonth] = useState<StudentMonth | null>(null);
  const [forgotten, setForgotten] = useState<Attendance[]>([]);
  const [dayOpen, setDayOpen] = useState(false);
  const [dayMoney, setDayMoney] = useState<Map<number, DayMoney>>(new Map());
  const [editing, setEditing] = useState<Attendance | null>(null);
  const [manual, setManual] = useState(false);
  const [missingFees, setMissingFees] = useState<MissingFee[]>([]);
  const [owing, setOwing] = useState<Outstanding[]>([]);
  const [dayQ, setDayQ] = useState("");
  /** "" = all, a course id, "0" = pay per visit, "-1" = course not chosen yet */
  const [courseF, setCourseF] = useState("");
  const [courses, setCourses] = useState<Course[]>([]);
  const [remainingKey, setRemainingKey] = useState(0);
  const [unassigned, setUnassigned] = useState<Attendance[]>([]);
  const onDaySearch = useCallback((v: string) => setDayQ(v), []);
  /** right-click → Copy check-in: the next day clicked gets a copy */
  const [copied, setCopied] = useState<Attendance | null>(null);
  const [copyMove, setCopyMove] = useState<{ mode: CopyMoveMode; record: Attendance; day: string } | null>(null);
  const [menu, setMenu] = useState<{ x: number; y: number; record: Attendance } | null>(null);
  const [dragging, setDragging] = useState<Attendance | null>(null);
  const teachers = useTeachers();
  const { toast } = useFeedback();
  const unassignedCount = useUnassignedCount();

  const reload = useCallback(async () => {
    const cf: Record<string, string> = courseF ? { course_id: courseF } : {};
    const [m, d, f, u, money] = await Promise.all([
      api<MonthSummary>(`/api/dashboard/month?${new URLSearchParams({ year: String(ym.y), month: String(ym.m), ...cf })}`),
      api<DayDetail>(`/api/dashboard/day?${new URLSearchParams({ day: selectedDay, ...(dayQ ? { q: dayQ } : {}), ...cf })}`),
      api<Attendance[]>("/api/attendance/forgotten-checkouts"),
      api<Attendance[]>("/api/attendance/unassigned"),
      api<CheckinRow[]>(`/api/dashboard/day-revenue?day=${selectedDay}`),
    ]);
    setDayMoney(sumMoney(money));
    setRemainingKey((k) => k + 1);
    setUnassigned(u);
    setMonth(m);
    setDay(d);
    setForgotten(f);
    setMissingFees(await api<MissingFee[]>("/api/attendance/missing-fees"));
    setOwing(await api<Outstanding[]>("/api/payments/outstanding"));
    setStudentMonth(studentId ? await api<StudentMonth>(`/api/dashboard/student/${studentId}?year=${ym.y}&month=${ym.m}`) : null);
  }, [ym, selectedDay, studentId, dayQ, courseF]);

  const remove = useCallback(async (r: Attendance) => {
    if (!(await confirmDelete(r))) return;
    try {
      await deleteAttendance(r.id);
      toast("ลบการเช็คชื่อแล้ว");
      notifyAttendanceChanged();
      await reload();
    } catch (e) {
      toast((e as Error).message, "error");
    }
  }, [reload, toast]);

  useEffect(() => { void reload(); }, [reload]);
  // a check-in got its course somewhere else (scan screen, another tab): refresh
  useEffect(() => { const f = () => void reload(); window.addEventListener("km:attendance-changed", f); return () => window.removeEventListener("km:attendance-changed", f); }, [reload]);
  useEffect(() => { api<Student[]>("/api/students").then(setStudents).catch(() => {}); }, []);
  useEffect(() => { api<Course[]>("/api/courses").then((cs) => setCourses(cs.filter((c) => c.is_active))).catch(() => {}); }, []);

  const byDate = useMemo(() => new Map(month?.days.map((d) => [d.date, d]) ?? []), [month]);
  const studentDays = useMemo(() => {
    const m = new Map<string, Attendance[]>();
    for (const r of studentMonth?.records ?? []) m.set(r.attend_date, [...(m.get(r.attend_date) ?? []), r]);
    return m;
  }, [studentMonth]);
  useEffect(() => {
    if (!menu && !copied) return;
    const close = () => setMenu(null);
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") { setMenu(null); setCopied(null); } };
    window.addEventListener("click", close);
    window.addEventListener("keydown", esc);
    return () => { window.removeEventListener("click", close); window.removeEventListener("keydown", esc); };
  }, [menu, copied]);
  const openCopy = (r: Attendance, day?: string) => {
    const next = addDays(r.attend_date, 7);  // a weekly class: the same weekday next week (not past today)
    setCopyMove({ mode: "copy", record: r, day: day ?? (next > today ? today : next) });
  };
  function clickDay(d: string) {
    if (copied) {
      if (d > today) { toast("วันที่ยังไม่ถึง: เช็คชื่อล่วงหน้าไม่ได้", "error"); return; }
      setCopyMove({ mode: "copy", record: copied, day: d });
      setCopied(null);
      return;
    }
    setSelectedDay(d);
    setDayOpen(true);
  }
  function dropOn(d: string) {
    const r = dragging;
    setDragging(null);
    if (!r || d === r.attend_date) return;
    if (d > today) { toast("ย้ายไปวันที่ยังไม่ถึงไม่ได้", "error"); return; }
    setCopyMove({ mode: "move", record: r, day: d });
  }

  function shift(delta: number) {
    setYm(({ y, m }) => {
      const idx = y * 12 + (m - 1) + delta;
      return { y: Math.floor(idx / 12), m: (idx % 12) + 1 };
    });
  }

  const todaySummary = byDate.get(today);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="text-2xl font-bold">Dashboard</h1>
        {unassignedCount > 0 && (
          <button type="button" onClick={() => setCourseF("-1")} className="rounded-full bg-amber-400 px-3 py-0.5 text-sm font-bold text-amber-950 hover:bg-amber-300">
            {unassignedCount} ยังไม่ระบุคอร์ส
          </button>
        )}
        <span className="mr-auto" />
        <Select className="w-56" value={courseF} onChange={(e) => setCourseF(e.target.value)} aria-label="Filter by course">
          <option value="">All courses</option>
          <option value="-1">Unassigned only (ยังไม่ระบุคอร์ส)</option>
          <option value="0">Pay per visit (รายครั้ง)</option>
          {courses.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </Select>
        <Select className="w-64" value={studentId ?? ""} onChange={(e) => setStudentId(e.target.value ? Number(e.target.value) : null)} aria-label="Filter by student">
          <option value="">All students</option>
          {students.map((s) => <option key={s.id} value={s.id}>{s.nickname} · {s.first_name} ({s.student_code})</option>)}
        </Select>
        <Button variant="outline" size="icon" onClick={() => void reload()} title="Reload data" aria-label="Reload data"><RefreshCw className="h-4 w-4" /></Button>
      </div>

      <div className="grid gap-3 sm:grid-cols-4">
        <StatCard label="Present today" value={todaySummary?.present ?? 0} />
        <StatCard label="Leave / absent today" value={`${todaySummary?.leave ?? 0} / ${todaySummary?.absent ?? 0}`} />
        <StatCard label={`Check-ins in ${THAI_MONTHS[ym.m - 1]}`} value={month?.total_present ?? 0} />
        <StatCard label="Forgot to check out" value={forgotten.length} warn={forgotten.length > 0} />
      </div>

      {unassigned.length > 0 && (
        <Card className="border-amber-400">
          <CardHeader>
            <CardTitle className="text-amber-700">⚠ เช็คชื่อที่ยังไม่ระบุคอร์ส ({unassigned.length})</CardTitle>
            <div className="text-sm text-muted-foreground">เลือกคอร์สที่จะตัดชั่วโมง หรือติ๊ก “รายครั้ง” — ระบบจะตัดชั่วโมงเมื่อเลือกคอร์สแล้วเท่านั้น</div>
          </CardHeader>
          <CardContent className="p-0">
            <RecordsTable records={unassigned} teachers={teachers} onEdit={setEditing} onDelete={(r) => void remove(r)} onChanged={() => void reload()} showDate />
          </CardContent>
        </Card>
      )}

      {missingFees.length > 0 && <MissingFeesCard items={missingFees} onSaved={() => void reload()} />}

      {studentMonth && (
        <Card className="border-primary/30 bg-primary/5">
          <CardContent className="flex flex-wrap items-center gap-6 p-4">
            <div>
              <div className="text-lg font-bold">{studentMonth.student.nickname} · {studentMonth.student.first_name} {studentMonth.student.last_name}</div>
              <div className="text-sm text-muted-foreground">{THAI_MONTHS[ym.m - 1]} {ym.y + 543}</div>
            </div>
            <div><span className="text-2xl font-bold">{studentMonth.days_present}</span> วันที่มาเรียน</div>
            <div><span className="text-2xl font-bold">{hoursLabel(studentMonth.total_hours)}</span> รวมชั่วโมง</div>
            <Button variant="ghost" size="sm" className="ml-auto" onClick={() => setStudentId(null)}><X className="h-4 w-4" />Clear filter</Button>
          </CardContent>
        </Card>
      )}

      <div className="space-y-4">
        <Card>
          <CardHeader className="flex-row flex-wrap items-center gap-2">
            <Button variant="ghost" size="icon" onClick={() => shift(-1)} aria-label="Previous month"><ChevronLeft className="h-5 w-5" /></Button>
            <CardTitle className="min-w-40 text-center">{THAI_MONTHS[ym.m - 1]} {ym.y + 543}</CardTitle>
            <Button variant="ghost" size="icon" onClick={() => shift(1)} aria-label="Next month"><ChevronRight className="h-5 w-5" /></Button>
            <span className="mr-auto" />
            <span className="text-sm text-muted-foreground">วันที่เลือก {fmtThaiDate(selectedDay)}</span>
            <Button onClick={() => setManual(true)} title="เช็คชื่อแบบกรอกเอง ใช้วันที่ที่เลือกในปฏิทิน"><ClipboardEdit className="h-4 w-4" />Manual check-in</Button>
          </CardHeader>
          <CardContent>
            {studentId && (
              <div className="mb-2 flex flex-wrap gap-x-4 text-xs text-muted-foreground">
                <span className="text-emerald-700">เขียว = มาเรียน</span>
                <span className="text-amber-700 dark:text-amber-400">ส้ม = ลา</span>
                <span className="text-red-600 dark:text-red-400">แดง = ขาด</span>
                <span>คลิกขวาที่รายการ → Copy check-in แล้วกดวันที่จะวาง · ลากรายการไปวันอื่น = ย้าย (ลงผิดวัน)</span>
              </div>
            )}
            {copied && (
              <div className="mb-2 flex flex-wrap items-center gap-2 rounded-md border border-primary bg-primary/10 px-3 py-2 text-sm">
                <Copy className="h-4 w-4" />คัดลอกแล้ว: <b>{checkinLabel(copied)}</b> ({fmtThaiDate(copied.attend_date)}) — กดวันที่จะวาง
                <Button size="sm" variant="ghost" className="ml-auto" onClick={(e) => { e.stopPropagation(); setCopied(null); }}><X className="h-4 w-4" />Cancel</Button>
              </div>
            )}
            {!studentId && (
              <div className="mb-2 flex flex-wrap gap-x-4 text-xs text-muted-foreground">
                <span><b className="text-primary">ตัวเลข</b> = มาเรียน (คน)</span>
                <span className="text-amber-700 dark:text-amber-400">ลา = ลา / นักเรียนแจ้งยกเลิก</span>
                <span className="text-red-600 dark:text-red-400">ขาด = ไม่มาโดยไม่แจ้ง</span>
              </div>
            )}
            <div className="grid grid-cols-7 gap-1 text-center text-xs text-muted-foreground">
              {THAI_WEEKDAYS.map((w) => <div key={w} className="py-1">{w}</div>)}
            </div>
            <div className="grid grid-cols-7 gap-1">
              {monthGrid(ym.y, ym.m).map((d, i) => {
                if (!d) return <div key={`e${i}`} />;
                const s = byDate.get(d);
                const recs = studentDays.get(d) ?? [];
                const future = d > today;
                return (
                  <div key={d} role="button" tabIndex={0} onClick={() => clickDay(d)} onKeyDown={(e) => { if (e.key === "Enter") clickDay(d); }}
                    onDragOver={(e) => { if (dragging && !future) e.preventDefault(); }} onDrop={(e) => { e.preventDefault(); dropOn(d); }}
                    title={copied ? (future ? "วันที่ยังไม่ถึง" : "กดเพื่อวางเช็คชื่อที่คัดลอกไว้") : !studentId && s && (s.present || s.leave || s.absent) ? `มาเรียน ${s.present} คน · ลา ${s.leave} คน · ขาด ${s.absent} คน — กดเพื่อดู/แก้` : "กดเพื่อดู/แก้เช็คชื่อของวันนี้"}
                    className={cn(
                      "flex min-h-14 cursor-pointer flex-col items-start rounded-lg border p-1.5 text-left transition hover:border-primary",
                      d === selectedDay ? "border-primary ring-2 ring-primary/30" : "border-border",
                      d === today && "bg-blue-50",
                      (copied || dragging) && !future && "border-dashed border-primary/60",
                      (copied || dragging) && future && "opacity-50",
                    )}>
                    <span className="text-xs font-medium">{Number(d.slice(8))}</span>
                    {studentId ? (
                      recs.length > 0 && (
                        <span className="mt-0.5 flex w-full flex-col gap-0.5">
                          {recs.map((r) => (
                            <span key={r.id} draggable onDragStart={(e) => { e.dataTransfer.setData("text/plain", String(r.id)); e.dataTransfer.effectAllowed = "move"; setDragging(r); }}
                              onDragEnd={() => setDragging(null)}
                              onContextMenu={(e) => { e.preventDefault(); e.stopPropagation(); setMenu({ x: e.clientX, y: e.clientY, record: r }); }}
                              title={`${checkinLabel(r)}\nคลิกขวา = Copy check-in · ลากไปวันอื่น = ย้าย`}
                              className={cn("block w-full cursor-grab rounded px-1 py-0.5 text-[10px] leading-tight",
                                r.status === "present" ? "bg-emerald-100 text-emerald-900 dark:bg-emerald-900/40 dark:text-emerald-100"
                                  : r.status === "leave" ? "bg-amber-100 text-amber-900" : "bg-red-100 text-red-900")}>
                              {r.status === "present" ? checkinLabel(r) : `${STATUS_LABEL[r.status]}${r.course_name ? ` · ${r.course_name}` : ""}`}
                            </span>
                          ))}
                        </span>
                      )
                    ) : (
                      s && (s.present > 0 || s.leave > 0 || s.absent > 0) && (
                        <span className="mt-auto flex w-full flex-col items-start gap-0.5">
                          {s.present > 0 && <span className="text-lg font-bold leading-none text-primary">{s.present}<span className="ml-0.5 text-[10px] font-normal text-muted-foreground">คน</span></span>}
                          {(s.leave > 0 || s.absent > 0) && (
                            <span className="flex flex-wrap gap-x-1.5 text-[10px] leading-tight">
                              {s.leave > 0 && <span className="text-amber-700 dark:text-amber-400">ลา {s.leave}</span>}
                              {s.absent > 0 && <span className="text-red-600 dark:text-red-400">ขาด {s.absent}</span>}
                            </span>
                          )}
                        </span>
                      )
                    )}
                    {!studentId && s && s.forgot_checkout > 0 && <span className="text-[10px] text-amber-600">⚠ {s.forgot_checkout}</span>}
                  </div>
                );
              })}
            </div>
          </CardContent>
        </Card>

        <MonthCheckins ym={ym} courseF={courseF} studentId={studentId} teachers={teachers} refreshKey={remainingKey}
          onEdit={setEditing} onDelete={(r) => void remove(r)} onChanged={() => void reload()}
          onCopy={openCopy} onMove={(r) => setCopyMove({ mode: "move", record: r, day: r.attend_date })} />
      </div>

      <Dialog open={dayOpen} onOpenChange={setDayOpen}>
        <DialogContent className="max-h-[90vh] w-[95vw] max-w-6xl overflow-y-auto p-0">
          <DialogHeader className="p-4 pb-0">
            <DialogTitle>Check-ins · {fmtThaiDate(selectedDay)}</DialogTitle>
            <DialogDescription>แก้ไขหรือลบได้ที่นี่เลย · ราคา = ค่าคอร์สที่ใช้ไป (ราคาต่อครั้ง/ชม.) หรือค่าเรียนรายครั้ง</DialogDescription>
            {day && (
              <div className="flex gap-2 text-sm">
                <Badge variant="success">Present {day.present}</Badge>
                <Badge variant="warning">Leave {day.leave}</Badge>
                <Badge variant="danger">Absent {day.absent}</Badge>
                {day.forgot_checkout > 0 && <Badge variant="warning">No check-out {day.forgot_checkout}</Badge>}
              </div>
            )}
            <div className="flex flex-wrap items-center gap-2 pt-2">
              <SearchBox onSearch={onDaySearch} placeholder="Search student, course…" />
              <span className="mr-auto" />
              <Button onClick={() => setManual(true)}><ClipboardEdit className="h-4 w-4" />Manual check-in ({fmtThaiDate(selectedDay)})</Button>
            </div>
          </DialogHeader>
          <div className="overflow-x-auto pb-2">
            <RecordsTable records={(day?.records ?? []).filter((r) => !studentId || r.student_id === studentId)} teachers={teachers}
              money={dayMoney} onEdit={setEditing} onDelete={(r) => void remove(r)} onChanged={() => void reload()}
              onCopy={(r) => { setDayOpen(false); openCopy(r); }} onMove={(r) => { setDayOpen(false); setCopyMove({ mode: "move", record: r, day: r.attend_date }); }} />
          </div>
        </DialogContent>
      </Dialog>

      {forgotten.length > 0 && (
        <Card className="border-amber-300">
          <CardHeader><CardTitle className="text-amber-700">⚠ Forgot to check out</CardTitle></CardHeader>
          <CardContent className="p-0"><RecordsTable records={forgotten} teachers={teachers} onEdit={setEditing} onDelete={(r) => void remove(r)} onChanged={() => void reload()} showDate /></CardContent>
        </Card>
      )}

      {owing.length > 0 && <OutstandingCard items={owing} />}

      <RemainingCard refreshKey={remainingKey} />

      {menu && (
        <div className="fixed z-50 min-w-48 rounded-md border border-border bg-background py-1 text-sm shadow-lg" style={{ left: menu.x, top: menu.y }}
          onClick={(e) => e.stopPropagation()} role="menu">
          <div className="px-3 py-1 text-xs text-muted-foreground">{checkinLabel(menu.record)}</div>
          <button type="button" role="menuitem" className="flex w-full items-center gap-2 px-3 py-1.5 text-left hover:bg-muted"
            onClick={() => { setCopied(menu.record); setMenu(null); }}><Copy className="h-4 w-4" />Copy check-in</button>
          <button type="button" role="menuitem" className="flex w-full items-center gap-2 px-3 py-1.5 text-left hover:bg-muted"
            onClick={() => { setCopyMove({ mode: "move", record: menu.record, day: menu.record.attend_date }); setMenu(null); }}><MoveRight className="h-4 w-4" />Move to another day…</button>
          <button type="button" role="menuitem" className="flex w-full items-center gap-2 px-3 py-1.5 text-left hover:bg-muted"
            onClick={() => { setEditing(menu.record); setMenu(null); }}><Pencil className="h-4 w-4" />Edit</button>
        </div>
      )}
      {copyMove && <CopyMoveDialog mode={copyMove.mode} record={copyMove.record} day={copyMove.day} onClose={() => setCopyMove(null)}
        onSaved={() => { setCopyMove(null); void reload(); }} />}
      {editing && <EditAttendanceDialog record={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); void reload(); }} />}
      {manual && <ManualCheckinDialog defaultDate={selectedDay} onClose={() => setManual(false)} onSaved={() => { setManual(false); void reload(); }} />}
    </div>
  );
}

function StatCard({ label, value, warn }: { label: string; value: number | string; warn?: boolean }) {
  return (
    <Card className={cn(warn && "border-amber-300 bg-amber-50")}>
      <CardContent className="p-4">
        <div className="text-xs text-muted-foreground">{label}</div>
        <div className="text-3xl font-bold">{value}</div>
      </CardContent>
    </Card>
  );
}

/** Courses at a glance; click one to filter the calendar and the day list. */
function RecordsTable({ records, teachers, onEdit, onDelete, onChanged, showDate, money, onCopy, onMove }: {
  records: Attendance[]; teachers: Teacher[]; onEdit: (r: Attendance) => void; onDelete: (r: Attendance) => void;
  onChanged: () => void; showDate?: boolean; money?: Map<number, DayMoney>;
  onCopy?: (r: Attendance) => void; onMove?: (r: Attendance) => void;
}) {
  return (
    <Table>
      <THead>
        <tr>
          {showDate && <Th>Date</Th>}
          <Th>Student</Th><Th>Status</Th><Th>In</Th><Th>Out</Th><Th>Hours</Th><Th>Course / teacher</Th>
          {money && <><Th>Used</Th><Th className="text-right">Amount</Th><Th>Payment</Th></>}
          <Th></Th>
        </tr>
      </THead>
      <TBody>
        {records.map((r) => (
          <tr key={r.id} className={cn(
            r.unassigned ? "bg-amber-50 dark:bg-amber-950/30" : r.status === "present" && "bg-emerald-50/60 dark:bg-emerald-950/20",
            r.forgot_checkout && !r.unassigned && "bg-amber-50/60")}>
            {showDate && <Td className="whitespace-nowrap">{fmtThaiDate(r.attend_date)}</Td>}
            <Td>
              <Link to={`/students/${r.student_id}`} className="font-semibold hover:underline">{r.student_nickname}</Link>
              <div className="text-xs text-muted-foreground">{r.student_code}</div>
            </Td>
            <Td>
              <div className="flex items-center gap-1.5">
                <StatusDot tone={r.status === "present" ? "success" : r.status === "leave" ? "warning" : "danger"} label={STATUS_LABEL[r.status]} />
                {r.forgot_checkout && <StatusDot tone="warning" label="ลืมสแกนออก (No check-out)" />}
                {r.makeup_for_id && <span className="text-[10px] text-muted-foreground" title="เรียนชดเชย">ชดเชย</span>}
              </div>
            </Td>
            <Td>{fmtTime(r.check_in_at)}</Td>
            <Td>{fmtTime(r.check_out_at)}</Td>
            <Td>{r.billable_hours ?? "-"}</Td>
            <Td className="text-xs"><CourseCell r={r} teachers={teachers} onChanged={onChanged} /></Td>
            {money && <MoneyCells r={r} m={money.get(r.id)} />}
            <Td className="whitespace-nowrap text-right">
              <Button size="sm" variant="ghost" onClick={() => onEdit(r)}><Pencil className="h-4 w-4" />Edit</Button>
              {onCopy && <Button size="sm" variant="ghost" onClick={() => onCopy(r)} title="คัดลอกไปวันอื่น (ตัดคอร์สอีกครั้ง)" aria-label="Copy"><Copy className="h-4 w-4" /></Button>}
              {onMove && <Button size="sm" variant="ghost" onClick={() => onMove(r)} title="ย้ายไปวันอื่น (ลงผิดวัน · ไม่ตัดเพิ่ม)" aria-label="Move"><MoveRight className="h-4 w-4" /></Button>}
              <Button size="sm" variant="ghost" className="text-destructive" onClick={() => onDelete(r)} aria-label="Delete"><Trash2 className="h-4 w-4" /></Button>
            </Td>
          </tr>
        ))}
        {!records.length && <tr><Td colSpan={(showDate ? 8 : 7) + (money ? 3 : 0)} className="py-8 text-center text-muted-foreground">No records</Td></tr>}
      </TBody>
    </Table>
  );
}

/** Unassigned: the picker right in the row. Assigned: course + remaining, "Change" opens the picker. */
/** Per-visit charge of a check-in (pay-per-visit, or hours beyond the course): tick when the money is received. */
function VisitPaidTick({ r, onChanged }: { r: Attendance; onChanged: () => void }) {
  const { toast } = useFeedback();
  const [busy, setBusy] = useState(false);
  async function set(paid: boolean) {
    setBusy(true);
    try { await api(`/api/attendance/${r.id}/paid`, { method: "PUT", json: { paid } }); onChanged(); }
    catch (e) { toast((e as Error).message, "error"); }
    finally { setBusy(false); }
  }
  return (
    <label className="mt-0.5 flex items-center gap-1.5 whitespace-nowrap" title="ค่าเรียนรายครั้ง · ติ๊กเมื่อได้รับเงิน (ยังไม่จ่ายทั้งหมดดูได้ที่หน้า Payments)">
      <input type="checkbox" checked={r.fee_state === "paid"} disabled={busy} onChange={(e) => void set(e.target.checked)} />
      {r.overflow_hours != null && !r.pay_per_visit ? <span className="text-amber-700">เกินคอร์ส {r.overflow_hours} ชม. · </span> : null}
      {baht(r.fee!)} ฿ {r.fee_state === "paid" ? "Paid" : r.fee_state === "partial" ? `(จ่ายแล้ว ${baht(r.fee_paid ?? 0)})` : <span className="font-medium text-red-600">ยังไม่จ่าย</span>}
    </label>
  );
}

function CourseCell({ r, teachers, onChanged }: { r: Attendance; teachers: Teacher[]; onChanged: () => void }) {
  const [open, setOpen] = useState(false);
  const show = r.status === "present" && (r.unassigned || open);
  const options = useUsableCourses(show ? r.student_id : null);
  if (r.status !== "present") return <span className="text-muted-foreground">-</span>;
  if (show) {
    return (
      <div className="space-y-1">
        {r.unassigned && <Badge variant="warning">ยังไม่ระบุคอร์ส</Badge>}
        <CourseAssign compact rec={r} options={options} teachers={teachers} onSaved={() => { setOpen(false); onChanged(); }} />
        {open && <button type="button" className="text-muted-foreground underline" onClick={() => setOpen(false)}>Close</button>}
      </div>
    );
  }
  return (
    <div className="flex items-start gap-2">
      <div>
        {r.pay_per_visit ? (
          <div>รายครั้ง{r.fee == null ? " · คิดเงินตอนสแกนออก" : ""}</div>
        ) : (
          <>
            <div>{r.course_name}</div>
            <div className={r.quota_status === "active" ? "text-muted-foreground" : "font-medium text-amber-700"}>เหลือ {fmtQuota(r.quota_remaining, r.quota_unit)}</div>
          </>
        )}
        <div className="text-muted-foreground">{r.teacher_name ? `ครู${r.teacher_name}` : "School (ไม่มีค่าสอน)"}</div>
        {r.fee != null && r.fee > 0 && <VisitPaidTick r={r} onChanged={onChanged} />}
      </div>
      <button type="button" className="text-primary hover:underline" onClick={() => setOpen(true)}>Change</button>
    </div>
  );
}

/** To-do: present without a package and without a fee. Enter the fee right here (audited like any edit). */
function MissingFeesCard({ items, onSaved }: { items: MissingFee[]; onSaved: () => void }) {
  const [fees, setFees] = useState<Record<number, string>>({});
  const [error, setError] = useState("");
  async function save(id: number) {
    setError("");
    try {
      await api(`/api/attendance/${id}`, { method: "PATCH", json: { fee: Number(fees[id]) } });
      onSaved();
    } catch (err) {
      setError((err as Error).message);
    }
  }
  return (
    <Card className="border-amber-300">
      <CardHeader><CardTitle className="text-amber-700">💰 ค่าเรียนรายครั้งที่ยังไม่ได้กรอก ({items.length})</CardTitle></CardHeader>
      <CardContent className="p-0">
        {error && <p className="px-4 text-sm text-destructive">{error}</p>}
        <Table>
          <THead><tr><Th>Date</Th><Th>Student</Th><Th>Check-in</Th><Th>Hours</Th><Th>Fee (฿)</Th></tr></THead>
          <TBody>
            {items.map((m) => (
              <tr key={m.attendance_id}>
                <Td>{fmtThaiDate(m.attend_date)}</Td>
                <Td><Link to={`/students/${m.student_id}`} className="font-semibold hover:underline">{m.nickname}</Link> <span className="text-xs text-muted-foreground">{m.student_code}</span></Td>
                <Td>{fmtTime(m.check_in_at)}</Td>
                <Td>{m.billable_hours ?? "-"}</Td>
                <Td>
                  <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); void save(m.attendance_id); }}>
                    <Input type="number" min="0" step="0.01" required className="h-8 w-28" value={fees[m.attendance_id] ?? ""}
                      onChange={(e) => setFees({ ...fees, [m.attendance_id]: e.target.value })} aria-label={`ค่าเรียน ${m.nickname}`} />
                    <Button size="sm" type="submit">Save</Button>
                  </form>
                </Td>
              </tr>
            ))}
          </TBody>
        </Table>
      </CardContent>
    </Card>
  );
}

/** Students who still owe money; red = already taken classes that are not paid for. */
function OutstandingCard({ items }: { items: Outstanding[] }) {
  return (
    <Card className="border-red-200">
      <CardHeader>
        <div className="flex items-center justify-between gap-2">
          <CardTitle>ค้างชำระค่าคอร์ส ({items.length} คน)</CardTitle>
          <Link to="/payments" className="text-sm text-primary hover:underline">Payments page →</Link>
        </div>
        <div className="text-sm text-muted-foreground">เรียงจากคนที่เรียนเกินยอดที่จ่ายมากที่สุด · ชี้ที่คอร์สเพื่อดูยอดจ่ายแต่ละคอร์ส</div>
      </CardHeader>
      <CardContent className="p-0">
        <Table>
          <THead><tr><Th>Student</Th><Th>Courses</Th><Th className="text-right">Outstanding</Th><Th className="text-right" title="ค่าเรียนที่เรียนไปแล้วแต่ยังไม่ได้จ่าย">Taken, not paid</Th></tr></THead>
          <TBody>
            {items.map((o) => (
              <tr key={o.student_id}>
                <Td className="whitespace-nowrap"><Link to={`/students/${o.student_id}`} className="font-semibold text-primary hover:underline">{o.nickname}</Link> <span className="font-mono text-[11px] text-muted-foreground">{o.student_code}</span></Td>
                <Td className="max-w-72 truncate text-xs" title={o.packages.map((p) => `${p.course_name}: จ่าย ${baht(p.paid_total)}/${baht(p.price)}`).join("\n")}>
                  {[...new Set(o.packages.map((p) => p.course_name))].join(", ")}
                </Td>
                <Td className="text-right font-mono">{baht(o.outstanding)}</Td>
                <Td className={cn("text-right font-mono", o.uncovered_value > 0 && "font-bold text-red-600")}>{o.uncovered_value > 0 ? baht(o.uncovered_value) : "-"}</Td>
              </tr>
            ))}
          </TBody>
        </Table>
      </CardContent>
    </Card>
  );
}

/** Money of one check-in (a course check-in with overflow has two parts: course + per visit). */
interface DayMoney { used: string; amount: number; state: PayStatus }

function sumMoney(rows: CheckinRow[]): Map<number, DayMoney> {
  const out = new Map<number, DayMoney>();
  const worse = (a: PayStatus, b: PayStatus): PayStatus => (a === b ? a : a === "paid" ? b : b === "paid" ? a : "partial");
  for (const r of rows) {
    const used = r.kind === "package" && r.unit ? fmtQuota(r.units, r.unit) : "";
    const prev = out.get(r.attendance_id);
    out.set(r.attendance_id, prev
      ? { used: prev.used || used, amount: prev.amount + r.amount, state: worse(prev.state, r.pay_state) }
      : { used, amount: r.amount, state: r.pay_state });
  }
  return out;
}

function MoneyCells({ r, m }: { r: Attendance; m: DayMoney | undefined }) {
  if (r.status !== "present" || r.unassigned || !m) {
    return (
      <>
        <Td className="text-muted-foreground">-</Td>
        <Td className="text-right text-muted-foreground">-</Td>
        <Td className="text-xs text-muted-foreground">{r.unassigned ? "รอเลือกคอร์ส" : r.status === "present" && r.pay_per_visit && r.fee == null ? "รอใส่ราคา" : "-"}</Td>
      </>
    );
  }
  return (
    <>
      <Td className="whitespace-nowrap text-xs">{m.used || "-"}</Td>
      <Td className="text-right font-mono">{baht(m.amount)}</Td>
      <Td><StatusDot tone={m.state === "paid" ? "success" : m.state === "partial" ? "warning" : "danger"} label={PAY_STATUS[m.state].label} /></Td>
    </>
  );
}

/** What each active student has left, per course: used up / expired / low first. */
function RemainingCard({ refreshKey }: { refreshKey: number }) {
  const [rows, setRows] = useState<Enrollment[] | null>(null);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [q, setQ] = useState("");
  const onSearch = useCallback((v: string) => { setQ(v); setPage(1); }, []);
  useEffect(() => {
    const params = new URLSearchParams({ page: String(page), page_size: "20", ...(q ? { q } : {}) });
    void api<{ items: Enrollment[]; total: number }>(`/api/enrollments/remaining?${params}`).then((r) => { setRows(r.items); setTotal(r.total); });
  }, [q, page, refreshKey]);
  const TONE = { used_up: "danger", expired: "danger", low: "warning", active: "success", ended: "muted" } as const;
  const LABEL = { used_up: "หมดแล้ว", expired: "หมดอายุ", low: "ใกล้หมด", active: "ปกติ", ended: "จบคอร์ส" } as const;
  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle>Courses left per student ({total})</CardTitle>
          <SearchBox onSearch={onSearch} placeholder="Search student, course…" />
        </div>
        <div className="text-sm text-muted-foreground">นักเรียนแต่ละคนเหลือคอร์สอีกเท่าไร · คนที่หมดแล้ว หมดอายุ หรือใกล้หมดขึ้นก่อน</div>
      </CardHeader>
      <CardContent className="p-0">
        <Table>
          <THead><tr><Th>Student</Th><Th>Course</Th><Th className="text-right">Left</Th><Th>Status</Th><Th>Valid until</Th></tr></THead>
          <TBody>
            {(rows ?? []).map((p) => (
              <tr key={p.id}>
                <Td><Link className="font-semibold text-primary hover:underline" to={`/students/${p.student_id}`}>{p.student_nickname}</Link> <span className="text-xs text-muted-foreground">{p.student_code}</span></Td>
                <Td>{p.course_name}{p.no_makeup && <Badge variant="warning" className="ml-1">ไม่ชดเชย</Badge>}</Td>
                <Td className="whitespace-nowrap text-right font-semibold">{fmtQuota(p.remaining, p.quota_unit)}</Td>
                <Td><StatusDot tone={TONE[p.status]} label={LABEL[p.status]} showLabel /></Td>
                <Td className="whitespace-nowrap text-xs">{p.expires_at ? fmtDateOf(p.expires_at) : "-"}</Td>
              </tr>
            ))}
            {rows && !rows.length && <tr><Td colSpan={5} className="py-8 text-center text-muted-foreground">ไม่มีคอร์ส</Td></tr>}
          </TBody>
        </Table>
        <Pager page={page} total={total} size={20} onPage={setPage} />
      </CardContent>
    </Card>
  );
}

/** Every check-in of the month in the calendar, newest first, 20 a page: search a student, pick a day, edit right here. */
function MonthCheckins({ ym, courseF, studentId, teachers, refreshKey, onEdit, onDelete, onChanged, onCopy, onMove }: {
  ym: { y: number; m: number }; courseF: string; studentId: number | null; teachers: Teacher[]; refreshKey: number;
  onEdit: (r: Attendance) => void; onDelete: (r: Attendance) => void; onChanged: () => void;
  onCopy: (r: Attendance) => void; onMove: (r: Attendance) => void;
}) {
  const [q, setQ] = useState("");
  const [day, setDay] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<{ items: Attendance[]; total: number; money: CheckinRow[] } | null>(null);
  const onSearch = useCallback((v: string) => { setQ(v); setPage(1); }, []);
  const monthKey = `${ym.y}-${String(ym.m).padStart(2, "0")}`;
  useEffect(() => { setPage(1); setDay(""); }, [monthKey]);
  useEffect(() => { setPage(1); }, [courseF, studentId]);
  useEffect(() => {
    const params = new URLSearchParams({ year: String(ym.y), month: String(ym.m), page: String(page), page_size: "20" });
    if (q) params.set("q", q);
    if (day && day.startsWith(monthKey)) params.set("day", day);
    if (courseF) params.set("course_id", courseF);
    if (studentId) params.set("student_id", String(studentId));
    void api<{ items: Attendance[]; total: number; money: CheckinRow[] }>(`/api/dashboard/records?${params}`).then(setData);
  }, [ym, monthKey, q, day, page, courseF, studentId, refreshKey]);
  const money = useMemo(() => sumMoney(data?.money ?? []), [data]);
  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center gap-2">
          <CardTitle className="mr-auto">Check-ins · {THAI_MONTHS[ym.m - 1]} {ym.y + 543} ({data?.total ?? 0})</CardTitle>
          <SearchBox onSearch={onSearch} placeholder="Search student, course, teacher…" />
          <DateInput value={day} onChange={(v) => { setDay(v ?? ""); setPage(1); }} className="w-40" aria-label="Day" />
          {day && <Button variant="ghost" size="sm" onClick={() => { setDay(""); setPage(1); }}><X className="h-4 w-4" />All days</Button>}
        </div>
        <div className="text-sm text-muted-foreground">เช็คชื่อทั้งเดือน แก้ไขหรือลบได้เลย ไม่ต้องเปิดทีละวัน · กดวันในปฏิทินเพื่อดูเฉพาะวันนั้น</div>
      </CardHeader>
      <CardContent className="p-0">
        <RecordsTable records={data?.items ?? []} teachers={teachers} money={money} showDate
          onEdit={onEdit} onDelete={onDelete} onChanged={onChanged} onCopy={onCopy} onMove={onMove} />
        <Pager page={page} total={data?.total ?? 0} size={20} onPage={setPage} />
      </CardContent>
    </Card>
  );
}
