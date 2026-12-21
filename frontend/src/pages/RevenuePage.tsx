import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronLeft, ChevronRight, FileSpreadsheet, Printer } from "lucide-react";
import { api, baht, REVENUE_KIND, type Revenue, type RevenueGroup } from "@/lib/api";
import { addDays, fmtThaiDate, THAI_MONTHS, todayBkk } from "@/lib/time";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { Table, TBody, THead, Td, Th } from "@/components/ui/table";
import { cn } from "@/lib/utils";

function monthRange(ym: string): [string, string] {
  const [y, m] = ym.split("-").map(Number);
  const next = m === 12 ? `${y + 1}-01-01` : `${y}-${String(m + 1).padStart(2, "0")}-01`;
  return [`${ym}-01`, addDays(next, -1)];
}

/** Money (admin only): cash received vs revenue earned from classes taken, teacher pay and profit. */
export default function RevenuePage() {
  const [mode, setMode] = useState<"month" | "day">("month");
  const [ym, setYm] = useState(todayBkk().slice(0, 7));
  const [day, setDay] = useState(todayBkk());
  const [data, setData] = useState<Revenue | null>(null);
  const [error, setError] = useState("");
  const [start, end] = useMemo(() => (mode === "month" ? monthRange(ym) : [day, day]), [mode, ym, day]);

  useEffect(() => {
    api<Revenue>(`/api/reports/revenue?start=${start}&end=${end}`)
      .then((r) => { setData(r); setError(""); })
      .catch((e: Error) => setError(e.message));
  }, [start, end]);

  const shiftMonth = (d: number) => {
    const [y, m] = ym.split("-").map(Number);
    const idx = y * 12 + (m - 1) + d;
    setYm(`${Math.floor(idx / 12)}-${String((idx % 12) + 1).padStart(2, "0")}`);
  };
  const title = mode === "month"
    ? `${THAI_MONTHS[Number(ym.slice(5, 7)) - 1]} ${Number(ym.slice(0, 4)) + 543}`
    : fmtThaiDate(day);

  return (
    <div className="space-y-4">
      <div className="no-print flex flex-wrap items-center gap-2">
        <h1 className="mr-auto text-2xl font-bold">รายงานรายได้</h1>
        <Select value={mode} onChange={(e) => setMode(e.target.value as "month" | "day")} className="w-32">
          <option value="month">รายเดือน</option>
          <option value="day">รายวัน</option>
        </Select>
        {mode === "month" ? (
          <>
            <Button size="icon" variant="outline" onClick={() => shiftMonth(-1)} title="เดือนก่อน"><ChevronLeft className="h-4 w-4" /></Button>
            <Input type="month" value={ym} onChange={(e) => e.target.value && setYm(e.target.value)} className="w-44" />
            <Button size="icon" variant="outline" onClick={() => shiftMonth(1)} title="เดือนถัดไป"><ChevronRight className="h-4 w-4" /></Button>
          </>
        ) : (
          <Input type="date" value={day} onChange={(e) => e.target.value && setDay(e.target.value)} className="w-44" />
        )}
        <Button variant="outline" asChild>
          <a href={`/api/reports/revenue.xlsx?start=${start}&end=${end}`}><FileSpreadsheet className="h-4 w-4" />Excel</a>
        </Button>
        <Button variant="outline" onClick={() => window.print()}><Printer className="h-4 w-4" />พิมพ์ / PDF</Button>
      </div>
      {error && <p className="text-sm text-destructive">{error}</p>}

      <h2 className="text-xl font-bold">รายได้ {title}</h2>
      {data && (
        <>
          <div className="text-sm font-semibold text-muted-foreground">เงินรับเข้า (ตามวันที่รับเงิน)</div>
          <div className="grid gap-3 sm:grid-cols-4">
            <Stat label="รับชำระค่าคอร์ส (รวมงวดผ่อน)" value={data.payments} />
            <Stat label="ค่าเรียนรายครั้ง" value={data.fees} />
            <Stat label="คืนเงิน" value={data.refunds} negative />
            <Stat label="เงินรับสุทธิ" value={data.net} strong />
          </div>
          <div className="text-sm font-semibold text-muted-foreground">กำไร (ตามวันที่เรียนจริง: ชั่วโมง/ครั้งที่ใช้ × ราคาต่อหน่วย)</div>
          <div className="grid gap-3 sm:grid-cols-4">
            <Stat label="รายได้จากการเรียน" value={data.earned} />
            <Stat label={`ค่าสอนครู (${data.hours} ชม.)`} value={data.teacher_pay ? -data.teacher_pay : 0} negative />
            <Stat label="กำไร" value={data.profit} negative strong />
            <Stat label="กำไรต่อชั่วโมงสอน" value={data.profit_per_hour ?? 0} negative />
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <ProfitTable title="กำไรแยกตามคอร์ส" label="คอร์ส" groups={data.by_course} />
            <ProfitTable title="กำไรแยกตามครู" label="ครู" groups={data.by_teacher} />
            <GroupTable title="เงินรับแยกตามคอร์ส" label="คอร์ส" groups={data.by_course.filter((g) => g.count > 0)} />
            <GroupTable title="เงินรับแยกตามครู (ครูประจำคลาสของแพ็กเกจ / ครูที่สอนรายครั้ง)" label="ครู" groups={data.by_teacher.filter((g) => g.count > 0)} />
          </div>
          {mode === "month" && (
            <GroupTable title="เงินรับรายวัน" label="วันที่" groups={data.by_day.filter((g) => g.count > 0)}
              fmtKey={(k) => fmtThaiDate(k)} empty="ไม่มีรายการในเดือนนี้" />
          )}
          {data.debtors.length > 0 && (
            <Card>
              <CardHeader><CardTitle className="text-base">ค้างชำระ (ณ ตอนนี้) · รวม {baht(data.outstanding)} ฿</CardTitle></CardHeader>
              <CardContent className="p-0">
                <Table>
                  <THead><tr><Th>นักเรียน</Th><Th className="text-right">ค้างชำระ</Th><Th className="text-right">เรียนแล้วยังไม่จ่าย</Th></tr></THead>
                  <TBody>
                    {data.debtors.map((d) => (
                      <tr key={d.student_id}>
                        <Td><Link to={`/students/${d.student_id}`} className="text-primary hover:underline">{d.nickname}</Link> <span className="text-xs text-muted-foreground">{d.student_code}</span></Td>
                        <Td className="text-right font-mono">{baht(d.outstanding)}</Td>
                        <Td className={cn("text-right font-mono", d.uncovered_value > 0 && "text-red-600")}>{baht(d.uncovered_value)}</Td>
                      </tr>
                    ))}
                  </TBody>
                </Table>
              </CardContent>
            </Card>
          )}
          <Card className="print-break">
            <CardHeader><CardTitle>รายการทั้งหมด ({data.lines.length})</CardTitle></CardHeader>
            <CardContent className="p-0">
              <Table>
                <THead><tr><Th>วันที่</Th><Th>ประเภท</Th><Th>นักเรียน</Th><Th>คอร์ส</Th><Th>ครู</Th><Th className="text-right">จำนวนเงิน</Th><Th>หมายเหตุ</Th></tr></THead>
                <TBody>
                  {data.lines.map((ln) => (
                    <tr key={`${ln.kind}-${ln.ref_id}`}>
                      <Td className="whitespace-nowrap">{fmtThaiDate(ln.date)}</Td>
                      <Td>{REVENUE_KIND[ln.kind]}</Td>
                      <Td>{ln.nickname} <span className="text-xs text-muted-foreground">{ln.student_code}</span></Td>
                      <Td>{ln.course_name ?? "-"}</Td>
                      <Td>{ln.teacher_name ?? "-"}</Td>
                      <Td className={cn("text-right font-mono", ln.amount < 0 && "text-red-600")}>{baht(ln.amount)}</Td>
                      <Td className="text-xs">{ln.note}</Td>
                    </tr>
                  ))}
                  {!data.lines.length && <tr><Td colSpan={7} className="py-6 text-center text-muted-foreground">ไม่มีรายการ</Td></tr>}
                </TBody>
              </Table>
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}

function Stat({ label, value, negative, strong }: { label: string; value: number; negative?: boolean; strong?: boolean }) {
  return (
    <Card className={cn(strong && "border-primary bg-primary/5")}>
      <CardContent className="p-4">
        <div className="text-xs text-muted-foreground">{label}</div>
        <div className={cn("text-2xl font-bold", negative && value < 0 && "text-red-600")}>{baht(value)} ฿</div>
      </CardContent>
    </Card>
  );
}

function GroupTable({ title, label, groups, fmtKey, empty }: {
  title: string; label: string; groups: RevenueGroup[]; fmtKey?: (k: string) => string; empty?: string;
}) {
  return (
    <Card>
      <CardHeader><CardTitle className="text-base">{title}</CardTitle></CardHeader>
      <CardContent className="p-0">
        <Table>
          <THead><tr><Th>{label}</Th><Th className="text-right">รับชำระ</Th><Th className="text-right">รายครั้ง</Th><Th className="text-right">คืนเงิน</Th><Th className="text-right">สุทธิ</Th></tr></THead>
          <TBody>
            {groups.map((g) => (
              <tr key={g.key}>
                <Td>{fmtKey ? fmtKey(g.key) : g.key}</Td>
                <Td className="text-right font-mono">{baht(g.payments)}</Td>
                <Td className="text-right font-mono">{baht(g.fees)}</Td>
                <Td className="text-right font-mono text-red-600">{g.refunds ? baht(g.refunds) : "0"}</Td>
                <Td className="text-right font-mono font-semibold">{baht(g.net)}</Td>
              </tr>
            ))}
            {!groups.length && <tr><Td colSpan={5} className="py-4 text-center text-muted-foreground">{empty ?? "ไม่มีรายการ"}</Td></tr>}
          </TBody>
        </Table>
      </CardContent>
    </Card>
  );
}

function ProfitTable({ title, label, groups }: { title: string; label: string; groups: RevenueGroup[] }) {
  const rows = groups.filter((g) => g.earned || g.teacher_pay);
  return (
    <Card>
      <CardHeader><CardTitle className="text-base">{title}</CardTitle></CardHeader>
      <CardContent className="p-0">
        <Table>
          <THead><tr><Th>{label}</Th><Th className="text-right">รายได้เรียน</Th><Th className="text-right">ค่าสอน</Th><Th className="text-right">ชม.</Th><Th className="text-right">กำไร</Th><Th className="text-right">ต่อ ชม.</Th></tr></THead>
          <TBody>
            {rows.map((g) => (
              <tr key={g.key}>
                <Td>{g.key}</Td>
                <Td className="text-right font-mono">{baht(g.earned)}</Td>
                <Td className="text-right font-mono">{baht(g.teacher_pay)}</Td>
                <Td className="text-right font-mono">{g.hours || "-"}</Td>
                <Td className={cn("text-right font-mono font-semibold", g.profit < 0 && "text-red-600")}>{baht(g.profit)}</Td>
                <Td className={cn("text-right font-mono", (g.profit_per_hour ?? 0) < 0 && "text-red-600")}>{g.profit_per_hour != null ? baht(g.profit_per_hour) : "-"}</Td>
              </tr>
            ))}
            {!rows.length && <tr><Td colSpan={6} className="py-4 text-center text-muted-foreground">ไม่มีการเรียนในช่วงนี้</Td></tr>}
          </TBody>
        </Table>
      </CardContent>
    </Card>
  );
}
