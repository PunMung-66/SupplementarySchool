import { useCallback, useEffect, useMemo, useState } from "react";
import { ChevronLeft, ChevronRight, ClipboardEdit, Pencil, Trash2, X } from "lucide-react";
import { Link } from "react-router-dom";
import { api, baht, fmtQuota, STATUS_LABEL, type MissingFee, type Outstanding, type Attendance, type CourseBoardRow, type DayDetail, type Enrollment, type MonthSummary, type Student, type StudentMonth, type Teacher } from "@/lib/api";
import { CourseAssign, useUsableCourses } from "@/components/CourseAssign";
import { useFeedback } from "@/components/feedback";
import { StatusDot } from "@/components/StatusDot";
import { useTeachers } from "@/lib/useTeachers";
import { notifyAttendanceChanged, useUnassignedCount } from "@/lib/unassigned";
import { fmtThaiDate, fmtTime, hoursLabel, monthGrid, THAI_MONTHS, THAI_WEEKDAYS, todayBkk } from "@/lib/time";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Select } from "@/components/ui/input";
import { Table, TBody, THead, Td, Th } from "@/components/ui/table";
import { confirmDelete, deleteAttendance, EditAttendanceDialog, ManualCheckinDialog } from "@/components/AttendanceDialogs";
import { SearchBox } from "@/components/SearchBox";
import { Input } from "@/components/ui/input";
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
  /** null = not checked yet: the list is loaded only when staff press "Check" */
  const [alerts, setAlerts] = useState<Enrollment[] | null>(null);
  const [alertsBusy, setAlertsBusy] = useState(false);
  const checkAlerts = useCallback(async () => {
    setAlertsBusy(true);
    try { setAlerts(await api<Enrollment[]>("/api/enrollments/alerts")); } finally { setAlertsBusy(false); }
  }, []);
  const [editing, setEditing] = useState<Attendance | null>(null);
  const [manual, setManual] = useState(false);
  const [missingFees, setMissingFees] = useState<MissingFee[]>([]);
  const [owing, setOwing] = useState<Outstanding[]>([]);
  const [dayQ, setDayQ] = useState("");
  /** "" = all, a course id, "0" = pay per visit, "-1" = course not chosen yet */
  const [courseF, setCourseF] = useState("");
  const [board, setBoard] = useState<CourseBoardRow[]>([]);
  const [unassigned, setUnassigned] = useState<Attendance[]>([]);
  const onDaySearch = useCallback((v: string) => setDayQ(v), []);
  const teachers = useTeachers();
  const { toast } = useFeedback();
  const unassignedCount = useUnassignedCount();

  const reload = useCallback(async () => {
    const cf: Record<string, string> = courseF ? { course_id: courseF } : {};
    const [m, d, f, b, u] = await Promise.all([
      api<MonthSummary>(`/api/dashboard/month?${new URLSearchParams({ year: String(ym.y), month: String(ym.m), ...cf })}`),
      api<DayDetail>(`/api/dashboard/day?${new URLSearchParams({ day: selectedDay, ...(dayQ ? { q: dayQ } : {}), ...cf })}`),
      api<Attendance[]>("/api/attendance/forgotten-checkouts"),
      api<CourseBoardRow[]>(`/api/dashboard/courses?day=${today}`),
      api<Attendance[]>("/api/attendance/unassigned"),
    ]);
    setBoard(b);
    setUnassigned(u);
    setMonth(m);
    setDay(d);
    setForgotten(f);
    setMissingFees(await api<MissingFee[]>("/api/attendance/missing-fees"));
    setOwing(await api<Outstanding[]>("/api/payments/outstanding"));
    setStudentMonth(studentId ? await api<StudentMonth>(`/api/dashboard/student/${studentId}?year=${ym.y}&month=${ym.m}`) : null);
  }, [ym, selectedDay, studentId, dayQ, courseF, today]);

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

  const byDate = useMemo(() => new Map(month?.days.map((d) => [d.date, d]) ?? []), [month]);
  const studentDays = useMemo(() => new Map(studentMonth?.records.map((r) => [r.attend_date, r]) ?? []), [studentMonth]);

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
          {board.filter((c) => c.course_id).map((c) => <option key={c.course_id} value={c.course_id!}>{c.course_name}</option>)}
        </Select>
        <Select className="w-64" value={studentId ?? ""} onChange={(e) => setStudentId(e.target.value ? Number(e.target.value) : null)} aria-label="Filter by student">
          <option value="">All students</option>
          {students.map((s) => <option key={s.id} value={s.id}>{s.nickname} · {s.first_name} ({s.student_code})</option>)}
        </Select>
        <Button onClick={() => setManual(true)}><ClipboardEdit className="h-4 w-4" />Manual check-in</Button>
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

      {board.length > 0 && <CourseBoard rows={board} selected={courseF} onPick={(id) => setCourseF(id === courseF ? "" : id)} />}

      {missingFees.length > 0 && <MissingFeesCard items={missingFees} onSaved={() => void reload()} />}
      {owing.length > 0 && <OutstandingCard items={owing} />}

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

      <div className="grid gap-4 xl:grid-cols-[1.1fr_1fr]">
        <Card>
          <CardHeader className="flex-row items-center justify-between">
            <Button variant="ghost" size="icon" onClick={() => shift(-1)} aria-label="Previous month"><ChevronLeft className="h-5 w-5" /></Button>
            <CardTitle>{THAI_MONTHS[ym.m - 1]} {ym.y + 543}</CardTitle>
            <Button variant="ghost" size="icon" onClick={() => shift(1)} aria-label="Next month"><ChevronRight className="h-5 w-5" /></Button>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-7 gap-1 text-center text-xs text-muted-foreground">
              {THAI_WEEKDAYS.map((w) => <div key={w} className="py-1">{w}</div>)}
            </div>
            <div className="grid grid-cols-7 gap-1">
              {monthGrid(ym.y, ym.m).map((d, i) => {
                if (!d) return <div key={`e${i}`} />;
                const s = byDate.get(d);
                const sr = studentDays.get(d);
                const highlighted = studentId ? sr?.status === "present" : false;
                return (
                  <button key={d} onClick={() => setSelectedDay(d)}
                    className={cn(
                      "flex min-h-16 flex-col items-start rounded-lg border p-1.5 text-left transition hover:border-primary",
                      d === selectedDay ? "border-primary ring-2 ring-primary/30" : "border-border",
                      d === today && "bg-blue-50",
                      highlighted && "bg-emerald-100",
                      studentId && sr && sr.status !== "present" && "bg-amber-50",
                    )}>
                    <span className="text-xs font-medium">{Number(d.slice(8))}</span>
                    {studentId ? (
                      sr && <span className="mt-auto text-xs">{sr.status === "present" ? hoursLabel(sr.billable_hours) : STATUS_LABEL[sr.status]}</span>
                    ) : (
                      s && s.present > 0 && <span className="mt-auto text-lg font-bold leading-none text-primary">{s.present}<span className="ml-0.5 text-[10px] font-normal text-muted-foreground">คน</span></span>
                    )}
                    {!studentId && s && s.forgot_checkout > 0 && <span className="text-[10px] text-amber-600">⚠ {s.forgot_checkout}</span>}
                  </button>
                );
              })}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>{fmtThaiDate(selectedDay)}</CardTitle>
            {day && (
              <div className="flex gap-2 text-sm">
                <Badge variant="success">Present {day.present}</Badge>
                <Badge variant="warning">Leave {day.leave}</Badge>
                <Badge variant="danger">Absent {day.absent}</Badge>
                {day.forgot_checkout > 0 && <Badge variant="warning">No check-out {day.forgot_checkout}</Badge>}
              </div>
            )}
            <SearchBox onSearch={onDaySearch} placeholder="Search student, course…" className="max-w-none pt-2" />
          </CardHeader>
          <CardContent className="p-0">
            <RecordsTable records={(day?.records ?? []).filter((r) => !studentId || r.student_id === studentId)} teachers={teachers}
              onEdit={setEditing} onDelete={(r) => void remove(r)} onChanged={() => void reload()} />
          </CardContent>
        </Card>
      </div>

      {forgotten.length > 0 && (
        <Card className="border-amber-300">
          <CardHeader><CardTitle className="text-amber-700">⚠ Forgot to check out</CardTitle></CardHeader>
          <CardContent className="p-0"><RecordsTable records={forgotten} teachers={teachers} onEdit={setEditing} onDelete={(r) => void remove(r)} onChanged={() => void reload()} showDate /></CardContent>
        </Card>
      )}

      <Card className="border-amber-300">
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <CardTitle className="text-amber-700">Courses running low / used up / expired{alerts && ` (${alerts.length})`}</CardTitle>
            <Button size="sm" variant="outline" disabled={alertsBusy} onClick={() => void checkAlerts()}>
              {alerts ? "Refresh" : "Check"}
            </Button>
          </div>
          {!alerts && <div className="text-sm text-muted-foreground">กด Check เมื่ออยากดูว่าคอร์สของใครใกล้หมด หมดแล้ว หรือหมดอายุ</div>}
          {alerts && !alerts.length && <div className="text-sm text-muted-foreground">ไม่มีคอร์สที่ใกล้หมด 🎉</div>}
        </CardHeader>
        {alerts && alerts.length > 0 && (
          <CardContent className="p-0">
            <Table>
              <THead><tr><Th>Student</Th><Th>Course</Th><Th>Status</Th></tr></THead>
              <TBody>
                {alerts.map((p) => (
                  <tr key={p.id}>
                    <Td><Link className="font-semibold text-primary hover:underline" to={`/students/${p.student_id}`}>{p.student_nickname}</Link> <span className="text-xs text-muted-foreground">{p.student_code}</span></Td>
                    <Td>{p.course_name}</Td>
                    <Td className="whitespace-nowrap">
                      <StatusDot tone={p.status === "low" ? "warning" : "danger"} showLabel
                        label={`เหลือ ${fmtQuota(p.remaining, p.quota_unit)} · ${p.status === "low" ? "ใกล้หมด" : p.status === "expired" ? "หมดอายุ" : "หมดแล้ว"}`} />
                    </Td>
                  </tr>
                ))}
              </TBody>
            </Table>
          </CardContent>
        )}
      </Card>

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
function CourseBoard({ rows, selected, onPick }: { rows: CourseBoardRow[]; selected: string; onPick: (id: string) => void }) {
  return (
    <Card>
      <CardHeader><CardTitle>Courses</CardTitle></CardHeader>
      <CardContent className="p-0">
        <Table>
          <THead>
            <tr><Th>Course</Th><Th className="text-right">Active students</Th><Th className="text-right">Today</Th>
              <Th className="text-right">This month</Th><Th className="text-right">Hours (month)</Th><Th>Needs attention</Th></tr>
          </THead>
          <TBody>
            {rows.map((c) => {
              const id = String(c.course_id ?? 0);
              return (
                <tr key={id} onClick={() => onPick(id)} className={cn("cursor-pointer hover:bg-muted", selected === id && "bg-primary/10")}>
                  <Td className="font-semibold">{c.course_name}</Td>
                  <Td className="text-right">{c.course_id ? c.active_students : "-"}</Td>
                  <Td className="text-right font-bold">{c.checkins_today}</Td>
                  <Td className="text-right">{c.checkins_month}</Td>
                  <Td className="text-right">{c.hours_month ? c.hours_month.toFixed(1) : "-"}</Td>
                  <Td className="space-x-1">
                    {c.low > 0 && <Badge variant="warning">ใกล้หมด {c.low}</Badge>}
                    {c.used_up_or_expired > 0 && <Badge variant="muted">หมด/หมดอายุ {c.used_up_or_expired}</Badge>}
                    {c.unpaid > 0 && <Badge variant="danger">ค้างจ่าย {c.unpaid}</Badge>}
                  </Td>
                </tr>
              );
            })}
          </TBody>
        </Table>
      </CardContent>
    </Card>
  );
}

function RecordsTable({ records, teachers, onEdit, onDelete, onChanged, showDate }: {
  records: Attendance[]; teachers: Teacher[]; onEdit: (r: Attendance) => void; onDelete: (r: Attendance) => void;
  onChanged: () => void; showDate?: boolean;
}) {
  return (
    <Table>
      <THead>
        <tr>
          {showDate && <Th>Date</Th>}
          <Th>Student</Th><Th>Status</Th><Th>In</Th><Th>Out</Th><Th>Hours</Th><Th>Course / teacher</Th><Th></Th>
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
            <Td className="whitespace-nowrap text-right">
              <Button size="sm" variant="ghost" onClick={() => onEdit(r)}><Pencil className="h-4 w-4" />Edit</Button>
              <Button size="sm" variant="ghost" className="text-destructive" onClick={() => onDelete(r)} aria-label="Delete"><Trash2 className="h-4 w-4" /></Button>
            </Td>
          </tr>
        ))}
        {!records.length && <tr><Td colSpan={showDate ? 8 : 7} className="py-8 text-center text-muted-foreground">No records</Td></tr>}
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
