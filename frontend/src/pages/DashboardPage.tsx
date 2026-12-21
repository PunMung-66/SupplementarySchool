import { useCallback, useEffect, useMemo, useState } from "react";
import { ChevronLeft, ChevronRight, ClipboardEdit, Pencil, X } from "lucide-react";
import { Link } from "react-router-dom";
import { api, baht, fmtQuota, STATUS_LABEL, type MissingFee, type MoneySummary, type Outstanding, type Attendance, type DayDetail, type Enrollment, type MonthSummary, type Student, type StudentMonth } from "@/lib/api";
import { PackageBadge } from "@/components/PackageBadge";
import { fmtThaiDate, fmtTime, hoursLabel, monthGrid, THAI_MONTHS, THAI_WEEKDAYS, todayBkk } from "@/lib/time";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Select } from "@/components/ui/input";
import { Table, TBody, THead, Td, Th } from "@/components/ui/table";
import { EditAttendanceDialog, ManualCheckinDialog } from "@/components/AttendanceDialogs";
import { Input } from "@/components/ui/input";
import { useAuth } from "@/lib/auth";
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
  const [alerts, setAlerts] = useState<Enrollment[]>([]);
  const [editing, setEditing] = useState<Attendance | null>(null);
  const [manual, setManual] = useState(false);
  const [missingFees, setMissingFees] = useState<MissingFee[]>([]);
  const [money, setMoney] = useState<MoneySummary | null>(null);
  const [owing, setOwing] = useState<Outstanding[]>([]);
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";

  const reload = useCallback(async () => {
    const [m, d, f, a] = await Promise.all([
      api<MonthSummary>(`/api/dashboard/month?year=${ym.y}&month=${ym.m}`),
      api<DayDetail>(`/api/dashboard/day?day=${selectedDay}`),
      api<Attendance[]>("/api/attendance/forgotten-checkouts"),
      api<Enrollment[]>("/api/enrollments/alerts"),
    ]);
    setAlerts(a);
    setMonth(m);
    setDay(d);
    setForgotten(f);
    setMissingFees(await api<MissingFee[]>("/api/attendance/missing-fees"));
    setOwing(await api<Outstanding[]>("/api/payments/outstanding"));
    if (isAdmin) setMoney(await api<MoneySummary>(`/api/reports/summary?year=${ym.y}&month=${ym.m}`));
    setStudentMonth(studentId ? await api<StudentMonth>(`/api/dashboard/student/${studentId}?year=${ym.y}&month=${ym.m}`) : null);
  }, [ym, selectedDay, studentId, isAdmin]);

  useEffect(() => { void reload(); }, [reload]);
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
        <h1 className="mr-auto text-2xl font-bold">แดชบอร์ด</h1>
        <Select className="w-64" value={studentId ?? ""} onChange={(e) => setStudentId(e.target.value ? Number(e.target.value) : null)} aria-label="กรองตามนักเรียน">
          <option value="">ดูนักเรียนทุกคน</option>
          {students.map((s) => <option key={s.id} value={s.id}>{s.nickname} · {s.first_name} ({s.student_code})</option>)}
        </Select>
        <Button onClick={() => setManual(true)}><ClipboardEdit className="h-4 w-4" />เช็คชื่อแบบแมนนวล</Button>
      </div>

      <div className="grid gap-3 sm:grid-cols-4">
        <StatCard label="วันนี้มาเรียน" value={todaySummary?.present ?? 0} />
        <StatCard label="วันนี้ลา / ขาด" value={`${todaySummary?.leave ?? 0} / ${todaySummary?.absent ?? 0}`} />
        <StatCard label={`รวมเดือน ${THAI_MONTHS[ym.m - 1]} (คน-ครั้ง)`} value={month?.total_present ?? 0} />
        <StatCard label="ลืมสแกนออก (รอแก้ไข)" value={forgotten.length} warn={forgotten.length > 0} />
      </div>

      {isAdmin && money && (
        <Card className="border-emerald-200 bg-emerald-50/50">
          <CardContent className="flex flex-wrap items-center gap-x-8 gap-y-2 p-4 text-sm">
            <div className="font-semibold">เงิน · {THAI_MONTHS[ym.m - 1]}</div>
            <div>เงินรับเข้า <b className="text-lg">{baht(money.net)} ฿</b></div>
            <div>รายได้จากการเรียน <b>{baht(money.earned)}</b></div>
            <div>ค่าสอนครู (ถึงวันนี้) <b>{baht(money.teacher_pay)}</b></div>
            <div>กำไร <b className={cn("text-lg", money.profit < 0 && "text-red-600")}>{baht(money.profit)} ฿</b></div>
            {money.outstanding > 0 && <div>ค้างชำระทั้งหมด <b className="text-red-600">{baht(money.outstanding)} ฿</b></div>}
            <Link to="/reports/revenue" className="ml-auto text-primary hover:underline">ดูรายงาน →</Link>
          </CardContent>
        </Card>
      )}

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
            <Button variant="ghost" size="sm" className="ml-auto" onClick={() => setStudentId(null)}><X className="h-4 w-4" />ล้างตัวกรอง</Button>
          </CardContent>
        </Card>
      )}

      <div className="grid gap-4 xl:grid-cols-[1.1fr_1fr]">
        <Card>
          <CardHeader className="flex-row items-center justify-between">
            <Button variant="ghost" size="icon" onClick={() => shift(-1)} aria-label="เดือนก่อน"><ChevronLeft className="h-5 w-5" /></Button>
            <CardTitle>{THAI_MONTHS[ym.m - 1]} {ym.y + 543}</CardTitle>
            <Button variant="ghost" size="icon" onClick={() => shift(1)} aria-label="เดือนถัดไป"><ChevronRight className="h-5 w-5" /></Button>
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
                <Badge variant="success">มาเรียน {day.present}</Badge>
                <Badge variant="warning">ลา {day.leave}</Badge>
                <Badge variant="danger">ขาด {day.absent}</Badge>
                {day.forgot_checkout > 0 && <Badge variant="warning">ลืมสแกนออก {day.forgot_checkout}</Badge>}
              </div>
            )}
          </CardHeader>
          <CardContent className="p-0">
            <RecordsTable records={(day?.records ?? []).filter((r) => !studentId || r.student_id === studentId)} onEdit={setEditing} />
          </CardContent>
        </Card>
      </div>

      {forgotten.length > 0 && (
        <Card className="border-amber-300">
          <CardHeader><CardTitle className="text-amber-700">⚠ ลืมสแกนออก — กรุณาแก้ไขเวลาออก</CardTitle></CardHeader>
          <CardContent className="p-0"><RecordsTable records={forgotten} onEdit={setEditing} showDate /></CardContent>
        </Card>
      )}

      {alerts.length > 0 && (
        <Card className="border-amber-300">
          <CardHeader><CardTitle className="text-amber-700">แพ็กเกจใกล้หมด / หมดแล้ว / หมดอายุ</CardTitle></CardHeader>
          <CardContent className="p-0">
            <Table>
              <THead><tr><Th>นักเรียน</Th><Th>คอร์ส</Th><Th>สถานะ</Th></tr></THead>
              <TBody>
                {alerts.map((p) => (
                  <tr key={p.id}>
                    <Td><Link className="font-semibold text-primary hover:underline" to={`/students/${p.student_id}`}>{p.student_nickname}</Link> <span className="text-xs text-muted-foreground">{p.student_code}</span></Td>
                    <Td>{p.course_name}</Td>
                    <Td><PackageBadge status={p.status} remaining={p.remaining} unit={p.quota_unit} /></Td>
                  </tr>
                ))}
              </TBody>
            </Table>
          </CardContent>
        </Card>
      )}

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

function RecordsTable({ records, onEdit, showDate }: { records: Attendance[]; onEdit: (r: Attendance) => void; showDate?: boolean }) {
  return (
    <Table>
      <THead>
        <tr>
          {showDate && <Th>วันที่</Th>}
          <Th>นักเรียน</Th><Th>สถานะ</Th><Th>เข้า</Th><Th>ออก</Th><Th>ชม.</Th><Th>แพ็กเกจ</Th><Th>วิธี</Th><Th></Th>
        </tr>
      </THead>
      <TBody>
        {records.map((r) => (
          <tr key={r.id} className={cn(r.forgot_checkout && "bg-amber-50")}>
            {showDate && <Td>{fmtThaiDate(r.attend_date)}</Td>}
            <Td>
              <div className="font-semibold">{r.student_nickname}</div>
              <div className="text-xs text-muted-foreground">{r.student_code}</div>
            </Td>
            <Td>
              <Badge variant={r.status === "present" ? "success" : r.status === "leave" ? "warning" : "danger"}>{STATUS_LABEL[r.status]}</Badge>
              {r.forgot_checkout && <Badge variant="warning" className="ml-1">ลืมสแกนออก</Badge>}
              {r.edited && <Badge variant="muted" className="ml-1">แก้ไขแล้ว</Badge>}
              {r.makeup_for_id && <Badge className="ml-1">ชดเชย</Badge>}
            </Td>
            <Td>{fmtTime(r.check_in_at)}</Td>
            <Td>{fmtTime(r.check_out_at)}</Td>
            <Td>{r.billable_hours ?? "-"}</Td>
            <Td className="text-xs">
              {r.course_name ? (
                <>
                  <div>{r.course_name}</div>
                  <div className={r.quota_status === "active" ? "text-muted-foreground" : "font-medium text-amber-700"}>เหลือ {fmtQuota(r.quota_remaining, r.quota_unit)}</div>
                </>
              ) : (
                <span className="text-muted-foreground">รายครั้ง{r.fee != null ? ` ${r.fee}฿` : ""}</span>
              )}
            </Td>
            <Td className="text-xs">{r.method === "qr" ? "QR" : "แมนนวล"}</Td>
            <Td><Button size="sm" variant="ghost" onClick={() => onEdit(r)}><Pencil className="h-4 w-4" />แก้ไข</Button></Td>
          </tr>
        ))}
        {!records.length && <tr><Td colSpan={9} className="py-8 text-center text-muted-foreground">ไม่มีรายการ</Td></tr>}
      </TBody>
    </Table>
  );
}

/** To-do: present without a package and without a fee. Enter the fee right here (audited like any edit). */
function MissingFeesCard({ items, onSaved }: { items: MissingFee[]; onSaved: () => void }) {
  const [fees, setFees] = useState<Record<number, string>>({});
  const [error, setError] = useState("");
  async function save(id: number) {
    setError("");
    try {
      await api(`/api/attendance/${id}`, { method: "PATCH", json: { fee: Number(fees[id]), reason: "กรอกค่าเรียนรายครั้ง" } });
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
          <THead><tr><Th>วันที่</Th><Th>นักเรียน</Th><Th>เวลาเข้า</Th><Th>ชม.</Th><Th>ค่าเรียน (บาท)</Th></tr></THead>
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
                    <Button size="sm" type="submit">บันทึก</Button>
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
        <CardTitle>ค้างชำระค่าคอร์ส ({items.length} คน)</CardTitle>
        <div className="text-sm text-muted-foreground">เรียงจากคนที่เรียนเกินยอดที่จ่ายมากที่สุด</div>
      </CardHeader>
      <CardContent className="p-0">
        <Table>
          <THead><tr><Th>นักเรียน</Th><Th>แพ็กเกจ</Th><Th className="text-right">ค้างชำระ</Th><Th className="text-right">เรียนแล้วยังไม่จ่าย</Th></tr></THead>
          <TBody>
            {items.map((o) => (
              <tr key={o.student_id}>
                <Td><Link to={`/students/${o.student_id}`} className="font-semibold text-primary hover:underline">{o.nickname}</Link> <span className="font-mono text-xs text-muted-foreground">{o.student_code}</span></Td>
                <Td className="text-xs">{o.packages.map((p) => `${p.course_name} (จ่าย ${baht(p.paid_total)}/${baht(p.price)})`).join(", ")}</Td>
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
