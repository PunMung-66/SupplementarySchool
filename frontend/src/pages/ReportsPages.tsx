import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, baht, PAY_STATUS, UNIT_LABEL, type CheckinReport, type CourseRevenue } from "@/lib/api";
import { fmtThaiDate } from "@/lib/time";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { Table, TBody, THead, Td, Th } from "@/components/ui/table";
import { ReportToolbar, useReportRange } from "@/components/ReportToolbar";
import { SearchBox } from "@/components/SearchBox";
import { cn } from "@/lib/utils";

function useReport<T>(path: string, start: string, end: string, q: string, student = "") {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    const params = new URLSearchParams({ start, end, ...(q ? { q } : {}), ...(student ? { student } : {}) });
    api<T>(`${path}?${params}`).then((d) => { setData(d); setError(""); }).catch((e: Error) => setError(e.message));
  }, [path, start, end, q, student]);
  return { data, error };
}

const rangeText = (s: string, e: string) => (s === e ? fmtThaiDate(s) : `${fmtThaiDate(s)} – ${fmtThaiDate(e)}`);

/** Table 1: each course, value of the classes taken, minus teacher pay. */
export function CourseRevenuePage() {
  const range = useReportRange();
  const [q, setQ] = useState("");
  const onSearch = useCallback((v: string) => setQ(v), []);
  const { data, error } = useReport<CourseRevenue>("/api/reports/by-course", range.start, range.end, q);
  const xlsx = `/api/reports/by-course.xlsx?${new URLSearchParams({ start: range.start, end: range.end, ...(q ? { q } : {}) })}`;
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold">Revenue by course</h1>
        <p className="text-sm text-muted-foreground">{rangeText(range.start, range.end)} · รายได้ = ครั้ง/ชั่วโมงที่นักเรียนมาเรียนจริง × ราคาต่อหน่วย, หักค่าสอนครูของคาบเหล่านั้น</p>
      </div>
      <ReportToolbar range={range} onSearch={onSearch} excelUrl={xlsx} searchPlaceholder="Search course…" />
      {error && <p className="text-sm text-destructive">{error}</p>}
      {data && (
        <Card>
          <CardContent className="p-0">
            <Table>
              <THead>
                <tr>
                  <Th>Course</Th><Th className="text-right">Students</Th><Th className="text-right">Check-ins</Th>
                  <Th className="text-right">Hours</Th><Th className="text-right">Revenue</Th>
                  <Th className="text-right">Teacher pay</Th><Th className="text-right">Net</Th>
                </tr>
              </THead>
              <TBody>
                {data.rows.map((r) => (
                  <tr key={r.course}>
                    <Td className="font-medium">{r.course}</Td>
                    <Td className="text-right">{r.students || "-"}</Td>
                    <Td className="text-right">{r.checkins || "-"}</Td>
                    <Td className="text-right">{r.hours || "-"}</Td>
                    <Td className="text-right font-mono">{baht(r.earned)}</Td>
                    <Td className="text-right font-mono">{baht(r.teacher_pay)}</Td>
                    <Td className={cn("text-right font-mono font-semibold", r.net < 0 && "text-red-600")}>{baht(r.net)}</Td>
                  </tr>
                ))}
                {!data.rows.length && <tr><Td colSpan={7} className="py-8 text-center text-muted-foreground">No data</Td></tr>}
                {data.rows.length > 0 && (
                  <tr className="border-t-2 border-border bg-muted font-semibold">
                    <Td>Total</Td>
                    <Td className="text-right">{data.total.students}</Td>
                    <Td className="text-right">{data.total.checkins}</Td>
                    <Td className="text-right">{data.total.hours}</Td>
                    <Td className="text-right font-mono">{baht(data.total.earned)}</Td>
                    <Td className="text-right font-mono">{baht(data.total.teacher_pay)}</Td>
                    <Td className={cn("text-right font-mono", data.total.net < 0 && "text-red-600")}>{baht(data.total.net)}</Td>
                  </tr>
                )}
              </TBody>
            </Table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}

/** Table 2: every check-in that earned money — who, which course, how much, paid or not. */
export function CheckinRevenuePage() {
  const range = useReportRange();
  const [q, setQ] = useState("");
  const onSearch = useCallback((v: string) => setQ(v), []);
  const [student, setStudent] = useState("");
  const onStudent = useCallback((v: string) => setStudent(v), []);
  const { data, error } = useReport<CheckinReport>("/api/reports/checkins", range.start, range.end, q, student);
  const xlsx = `/api/reports/checkins.xlsx?${new URLSearchParams({ start: range.start, end: range.end, ...(q ? { q } : {}), ...(student ? { student } : {}) })}`;
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold">Check-in revenue</h1>
        <p className="text-sm text-muted-foreground">{rangeText(range.start, range.end)} · เฉพาะนักเรียนที่มาเช็คอิน</p>
      </div>
      <ReportToolbar range={range} onSearch={onSearch} excelUrl={xlsx} searchPlaceholder="Search course, teacher…"
        before={<SearchBox onSearch={onStudent} placeholder="Student: name / nickname / ID" />} />
      {error && <p className="text-sm text-destructive">{error}</p>}
      {data && (
        <Card>
          <CardContent className="p-0">
            <Table>
              <THead>
                <tr>
                  <Th>Date</Th><Th>Student</Th><Th>Course</Th><Th>Teacher</Th><Th className="text-right">Hours</Th>
                  <Th className="text-right">Used</Th><Th className="text-right">Amount</Th><Th>Payment</Th>
                </tr>
              </THead>
              <TBody>
                {data.rows.map((r) => (
                  <tr key={`${r.attendance_id}-${r.kind}`}>
                    <Td className="whitespace-nowrap">{fmtThaiDate(r.date)}</Td>
                    <Td className="whitespace-nowrap"><Link to={`/students/${r.student_id}`} className="font-medium text-primary hover:underline">{r.nickname}</Link> <span className="text-xs text-muted-foreground">{r.student_code}</span></Td>
                    <Td>{r.course_name}{r.kind === "visit" && <Badge variant="muted" className="ml-1">Pay per visit</Badge>}</Td>
                    <Td>{r.teacher_name ?? "-"}</Td>
                    <Td className="text-right">{r.hours ?? "-"}</Td>
                    <Td className="text-right">{r.kind === "package" && r.unit ? `${r.units} ${UNIT_LABEL[r.unit]}` : "-"}</Td>
                    <Td className="text-right font-mono">{baht(r.amount)}</Td>
                    <Td className="whitespace-nowrap"><Badge variant={PAY_STATUS[r.pay_state].variant}>{r.pay_state === "paid" ? "Paid" : r.pay_state === "partial" ? "Partly paid" : "Unpaid"}</Badge></Td>
                  </tr>
                ))}
                {!data.rows.length && <tr><Td colSpan={8} className="py-8 text-center text-muted-foreground">No check-ins</Td></tr>}
                {data.rows.length > 0 && (
                  <tr className="border-t-2 border-border bg-muted font-semibold">
                    <Td colSpan={6}>Total · {data.rows.length} check-ins{data.unpaid_total > 0 && <span className="ml-2 text-red-600">(not paid yet {baht(data.unpaid_total)} ฿)</span>}</Td>
                    <Td className="text-right font-mono">{baht(data.total)}</Td>
                    <Td />
                  </tr>
                )}
              </TBody>
            </Table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
