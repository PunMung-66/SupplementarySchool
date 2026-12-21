import { useCallback, useEffect, useState, type FormEvent } from "react";
import { ChevronLeft, ChevronRight, FileSpreadsheet, Plus, Printer, Undo2 } from "lucide-react";
import { api, baht, type PayAdjustment, type PayReport, type TeacherPay } from "@/lib/api";
import { fmtThaiDate, THAI_MONTHS, todayBkk } from "@/lib/time";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Field, Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Table, TBody, THead, Td, Th } from "@/components/ui/table";
import { cn } from "@/lib/utils";

/** Monthly teacher pay (admin only), laid out like the paper notebook: one block per teacher with its total. */
export default function TeacherPayPage() {
  const today = todayBkk();
  const [ym, setYm] = useState({ y: Number(today.slice(0, 4)), m: Number(today.slice(5, 7)) });
  const [report, setReport] = useState<PayReport | null>(null);
  const [adding, setAdding] = useState<TeacherPay | null>(null);
  const [voiding, setVoiding] = useState<PayAdjustment | null>(null);
  const load = useCallback(async () => setReport(await api<PayReport>(`/api/reports/teacher-pay?year=${ym.y}&month=${ym.m}`)), [ym]);
  useEffect(() => { void load(); }, [load]);
  const shift = (d: number) => setYm(({ y, m }) => { const i = y * 12 + (m - 1) + d; return { y: Math.floor(i / 12), m: (i % 12) + 1 }; });
  const period = `${THAI_MONTHS[ym.m - 1]} ${ym.y + 543}`;
  const done = () => { setAdding(null); setVoiding(null); void load(); };

  return (
    <div className="space-y-4">
      <div className="no-print flex flex-wrap items-center gap-2">
        <h1 className="mr-auto text-2xl font-bold">Teacher pay</h1>
        <Button size="icon" variant="outline" onClick={() => shift(-1)} title="Previous month"><ChevronLeft className="h-4 w-4" /></Button>
        <div className="min-w-36 text-center font-semibold">{period}</div>
        <Button size="icon" variant="outline" onClick={() => shift(1)} title="Next month"><ChevronRight className="h-4 w-4" /></Button>
        <Button variant="outline" asChild>
          <a href={`/api/reports/teacher-pay.xlsx?year=${ym.y}&month=${ym.m}`}><FileSpreadsheet className="h-4 w-4" />Excel</a>
        </Button>
        <Button variant="outline" onClick={() => window.print()}><Printer className="h-4 w-4" />Print / PDF</Button>
      </div>

      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-xl font-bold">ค่าสอนครู {period}</h2>
        {report && <div className="text-sm text-muted-foreground">นับถึง {fmtThaiDate(report.until)} · รวมทุกคน <b className="text-foreground">{baht(report.total)} ฿</b></div>}
      </div>

      {report && (
        <Card>
          <CardContent className="p-0">
            <Table>
              <THead><tr><Th>Teacher</Th><Th>Pay type</Th><Th className="text-right">Check-ins</Th><Th className="text-right">Hours</Th><Th className="text-right">Pay</Th><Th className="text-right">Adjust</Th><Th className="text-right">Total pay</Th></tr></THead>
              <TBody>
                {report.teachers.map((t) => (
                  <tr key={t.teacher_id}>
                    <Td className="font-semibold"><a href={`#t${t.teacher_id}`} className="hover:underline">{t.name}</a></Td>
                    <Td>{baht(t.pay_rate)} ฿/{t.pay_type === "hour" ? "ชม." : "ครั้ง"}</Td>
                    <Td className="text-right">{t.checkins}</Td>
                    <Td className="text-right">{baht(t.hours)}</Td>
                    <Td className="text-right font-mono">{baht(t.base)}</Td>
                    <Td className={cn("text-right font-mono", t.adjustments_total < 0 && "text-red-600")}>{t.adjustments_total ? baht(t.adjustments_total) : "-"}</Td>
                    <Td className="text-right font-mono text-base font-bold">{baht(t.total)}</Td>
                  </tr>
                ))}
              </TBody>
            </Table>
          </CardContent>
        </Card>
      )}

      {report?.teachers.map((t) => (
        <Card key={t.teacher_id} id={`t${t.teacher_id}`} className="print-break">
          <CardContent className="space-y-3 p-4">
            <div className="flex flex-wrap items-baseline gap-2">
              <h3 className="mr-auto text-lg font-bold">{t.name} <span className="text-base font-normal">{baht(t.total)} ฿</span></h3>
              <Button size="sm" variant="outline" className="no-print" onClick={() => setAdding(t)}><Plus className="h-4 w-4" />Bonus / deduction</Button>
            </div>
            <Table>
              <THead><tr><Th>Date</Th><Th>Student</Th><Th>Course</Th><Th>Time</Th><Th className="text-right">Hours</Th><Th className="text-right">Baht</Th></tr></THead>
              <TBody>
                {t.lines.map((ln) => (
                  <tr key={ln.attendance_id} className={cn(!ln.paid && "text-muted-foreground opacity-60")}>
                    <Td className="whitespace-nowrap">{fmtThaiDate(ln.date)}</Td>
                    <Td>{ln.nickname} <span className="text-xs text-muted-foreground">{ln.student_code}</span></Td>
                    <Td>{ln.course_name ?? "รายครั้ง"}{ln.note && <span className="ml-1 text-xs text-muted-foreground">({ln.note})</span>}</Td>
                    <Td className="whitespace-nowrap">{ln.check_in ?? "-"}–{ln.check_out ?? ""}</Td>
                    <Td className="text-right">{ln.hours != null ? baht(ln.hours) : "-"}</Td>
                    <Td className="text-right font-mono">{ln.paid ? baht(ln.amount) : "ยังไม่คิด"}</Td>
                  </tr>
                ))}
                {!t.lines.length && <tr><Td colSpan={6} className="text-center text-muted-foreground">ไม่มีการสอนในเดือนนี้</Td></tr>}
                <tr className="bg-muted/50 font-semibold"><Td colSpan={4}>ค่าสอน {t.checkins} เช็คชื่อ</Td><Td className="text-right">{baht(t.hours)}</Td><Td className="text-right font-mono">{baht(t.base)}</Td></tr>
                {t.adjustments.map((a) => (
                  <tr key={`adj-${a.id}`} className={cn(a.voided_at && "text-muted-foreground line-through print-hide")}>
                    <Td>Adjust</Td>
                    <Td colSpan={3}>{a.reason} <span className="text-xs text-muted-foreground">· {a.created_by_name}{a.voided_at && ` · ยกเลิกโดย ${a.voided_by_name}: ${a.void_reason}`}</span></Td>
                    <Td>{!a.voided_at && <Button size="sm" variant="ghost" className="no-print" onClick={() => setVoiding(a)} title="Void"><Undo2 className="h-4 w-4" /></Button>}</Td>
                    <Td className={cn("text-right font-mono", a.amount < 0 && "text-red-600")}>{baht(a.amount)}</Td>
                  </tr>
                ))}
                <tr className="font-bold"><Td colSpan={5}>Total pay</Td><Td className="text-right font-mono">{baht(t.total)}</Td></tr>
              </TBody>
            </Table>
          </CardContent>
        </Card>
      ))}
      <p className="no-print text-xs text-muted-foreground">
        คิดจากการเช็คชื่อที่มีครูผู้สอน (ครูสอนแทน = เลือกครูคนนั้นตอนเช็คชื่อ) · รายชั่วโมง = ชั่วโมงเรียนของนักเรียนแต่ละคน × อัตรา (สอน 5 คน 2 ชม. = 10 ชม.) · รายครั้ง = จำนวนเช็คชื่อ × อัตรา
      </p>
      {adding && <AdjustDialog teacher={adding} year={ym.y} month={ym.m} onClose={() => setAdding(null)} onSaved={done} />}
      {voiding && <VoidDialog adj={voiding} onClose={() => setVoiding(null)} onSaved={done} />}
    </div>
  );
}

function AdjustDialog({ teacher, year, month, onClose, onSaved }: { teacher: TeacherPay; year: number; month: number; onClose: () => void; onSaved: () => void }) {
  const [amount, setAmount] = useState("");
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    try {
      await api("/api/reports/teacher-pay/adjustments", { method: "POST", json: { teacher_id: teacher.teacher_id, year, month, amount: Number(amount), reason } });
      onSaved();
    } catch (err) {
      setError((err as Error).message);
    }
  }
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>ปรับค่าสอน · {teacher.name}</DialogTitle>
          <DialogDescription>ค่าบวก = โบนัส / เพิ่ม, ค่าลบ = หัก · บันทึกแล้วลบไม่ได้ (ยกเลิกได้ พร้อมเหตุผล)</DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="space-y-3">
          <Field label="Amount (฿)" required><Input required type="number" step="0.01" value={amount} onChange={(e) => setAmount(e.target.value)} placeholder="เช่น 500 หรือ -200" /></Field>
          <Field label="Reason" required><Input required value={reason} onChange={(e) => setReason(e.target.value)} placeholder="เช่น โบนัสช่วงสอบ" /></Field>
          {error && <p className="text-sm text-destructive">{error}</p>}
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
            <Button type="submit">Save</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function VoidDialog({ adj, onClose, onSaved }: { adj: PayAdjustment; onClose: () => void; onSaved: () => void }) {
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    try {
      await api(`/api/reports/teacher-pay/adjustments/${adj.id}/void`, { method: "POST", json: { reason } });
      onSaved();
    } catch (err) {
      setError((err as Error).message);
    }
  }
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>ยกเลิกรายการปรับ <Badge variant={adj.amount < 0 ? "danger" : "success"}>{baht(adj.amount)} ฿</Badge></DialogTitle>
          <DialogDescription>{adj.reason} · รายการจะยังแสดงไว้ (ขีดฆ่า) เพื่อเป็นประวัติ</DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="space-y-3">
          <Field label="Reason" required><Input required value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
          {error && <p className="text-sm text-destructive">{error}</p>}
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={onClose}>Close</Button>
            <Button type="submit" variant="destructive">Void</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
