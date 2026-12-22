import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useFormDraft } from "@/lib/draft";
import { DraftNote } from "@/components/DraftNote";
import { Link } from "react-router-dom";
import { ChevronDown, ChevronRight, Plus } from "lucide-react";
import {
  api, baht, PAY_METHOD, PAY_STATUS, type Coverage, type Enrollment, type PayMethod, type Payment, type PaymentBoardRow,
  type PayStatus, type VisitCharge, type VisitPayments,
} from "@/lib/api";
import { fmtDateOf, fmtThaiDate, todayBkk } from "@/lib/time";
import { useFeedback } from "@/components/feedback";
import { SearchBox } from "@/components/SearchBox";
import { PaymentActions } from "@/components/PaymentActions";
import { StatusDot } from "@/components/StatusDot";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { DateInput, Field, Input, RequiredNote, Select } from "@/components/ui/input";
import { Table, TBody, THead, Td, Th } from "@/components/ui/table";
import { cn } from "@/lib/utils";

const DOT = { paid: "success", partial: "warning", unpaid: "danger" } as const;

/** Who still owes: per student, each course (installments) and each per-visit charge, what was paid and when,
 *  what is left; add a payment right here. */
export default function PaymentsPage() {
  const [rows, setRows] = useState<PaymentBoardRow[]>([]);
  const [q, setQ] = useState("");
  const [all, setAll] = useState(false);
  const [open, setOpen] = useState<number | null>(null);
  const onSearch = useCallback((v: string) => setQ(v), []);
  const load = useCallback(async () => {
    const p = new URLSearchParams();
    if (q) p.set("q", q);
    if (all) p.set("all", "true");
    setRows(await api<PaymentBoardRow[]>(`/api/payments/students?${p}`));
  }, [q, all]);
  useEffect(() => { void load(); }, [load]);
  const owe = rows.reduce((s, r) => s + r.outstanding, 0);
  const showUncovered = rows.some((r) => r.uncovered_value > 0);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="mr-auto text-2xl font-bold">Payments</h1>
        <SearchBox onSearch={onSearch} placeholder="Search student, course…" />
        <Select className="w-44" value={all ? "all" : "owing"} onChange={(e) => setAll(e.target.value === "all")} aria-label="Show">
          <option value="owing">Outstanding only</option>
          <option value="all">All students with courses</option>
        </Select>
      </div>
      <p className="text-sm text-muted-foreground">
        <StatusDot tone="success" label="จ่ายครบ" showLabel /> <StatusDot tone="warning" label="จ่ายบางส่วน" showLabel className="ml-2" /> <StatusDot tone="danger" label="ยังไม่จ่าย" showLabel className="ml-2" /> ·
        ค้างรวม <b className="text-foreground">{baht(owe)} ฿</b> (ค่าคอร์ส + ค่าเรียนรายครั้ง) · กดลูกศรเพื่อดูรายละเอียดและบันทึกการจ่าย · กดชื่อเพื่อไปหน้านักเรียน
      </p>
      <Card>
        <CardContent className="p-0">
          <Table>
            <THead>
              <tr><Th className="w-6"></Th><Th>Student</Th><Th>Courses</Th><Th className="text-right">Paid / Price</Th>
                <Th className="text-right">Outstanding</Th><Th>Last paid</Th>
                <Th className="w-10 text-center" title="เขียว = จ่ายครบ · เหลือง = จ่ายบางส่วน · แดง = ยังไม่จ่าย">Status</Th></tr>
            </THead>
            <TBody>
              {rows.map((r) => (
                <StudentRows key={r.student_id} r={r} open={open === r.student_id} showUncovered={showUncovered}
                  onToggle={() => setOpen(open === r.student_id ? null : r.student_id)} onChanged={() => void load()} />
              ))}
              {!rows.length && <tr><Td colSpan={7} className="py-10 text-center text-muted-foreground">{all ? "ไม่มีข้อมูล" : "ไม่มีใครค้างจ่าย 🎉"}</Td></tr>}
            </TBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}

/** "วิทย์ ม.2 ×2" instead of repeating a renewed course; per-visit charges counted. */
function courseNames(r: PaymentBoardRow) {
  const n = new Map<string, number>();
  for (const p of r.packages) n.set(p.course_name ?? "-", (n.get(p.course_name ?? "-") ?? 0) + 1);
  const parts = [...n].map(([k, c]) => (c > 1 ? `${k} ×${c}` : k));
  if (r.visits.length) parts.push(`รายครั้ง ×${r.visits.length}`);
  return parts.join(", ");
}

function StudentRows({ r, open, showUncovered, onToggle, onChanged }: {
  r: PaymentBoardRow; open: boolean; showUncovered: boolean; onToggle: () => void; onChanged: () => void;
}) {
  return (
    <>
      <tr className={cn("hover:bg-muted/50", open && "bg-muted/40")}>
        <Td className="cursor-pointer" onClick={onToggle}>
          <button type="button" aria-label={open ? "Hide details" : "Show details"}>{open ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}</button>
        </Td>
        <Td className="whitespace-nowrap">
          <Link to={`/students/${r.student_id}`} className="font-semibold text-primary hover:underline">{r.nickname}</Link>
          {" "}<span className="font-mono text-[11px] text-muted-foreground">{r.student_code}</span>
          <div className="max-w-44 truncate text-xs text-muted-foreground" title={r.full_name}>{r.full_name}</div>
          {r.studied_today_unpaid && <Badge variant="danger" className="mt-0.5">เรียนวันนี้ ยังไม่จ่าย</Badge>}
        </Td>
        <Td className="max-w-48 cursor-pointer truncate text-xs" title={courseNames(r)} onClick={onToggle}>{courseNames(r)}</Td>
        <Td className="whitespace-nowrap text-right font-mono text-xs">{baht(r.paid)} <span className="text-muted-foreground">/ {baht(r.price)}</span></Td>
        <Td className="text-right">
          <div className={cn("font-mono font-semibold", r.outstanding > 0 && "text-red-600")}>{baht(r.outstanding)}</div>
          {showUncovered && r.uncovered_value > 0 && r.state !== "paid" && (
            <div className="whitespace-nowrap text-[11px] text-red-600" title="ค่าชั่วโมง/ครั้งที่เรียนไปแล้วแต่ยังไม่ได้จ่าย">เรียนไปแล้ว {baht(r.uncovered_value)}</div>
          )}
        </Td>
        <Td className="whitespace-nowrap text-xs">{fmtDateOf(r.last_paid_at)}</Td>
        <Td className="text-center"><StatusDot tone={DOT[r.state]} label={PAY_STATUS[r.state].label} /></Td>
      </tr>
      {open && (
        <tr>
          <Td colSpan={7} className="bg-muted/20 p-3">
            <div className="space-y-3">
              {r.packages.map((p) => <PackagePanel key={p.id} pkg={p} onChanged={onChanged} />)}
              {r.visits.map((v) => <VisitPanel key={v.attendance_id} charge={v} onChanged={onChanged} />)}
              <Link to={`/students/${r.student_id}`} className="text-sm text-primary hover:underline">Open student page →</Link>
            </div>
          </Td>
        </tr>
      )}
    </>
  );
}

function PackagePanel({ pkg, onChanged }: { pkg: Enrollment; onChanged: () => void }) {
  const [cov, setCov] = useState<Coverage | null>(null);
  const load = useCallback(async () => setCov(await api<Coverage>(`/api/enrollments/${pkg.id}/coverage`)), [pkg.id]);
  useEffect(() => { void load(); }, [load]);
  const e = cov?.enrollment ?? pkg;
  return (
    <ChargeCard
      title={<>{pkg.course_name}{pkg.is_archived && <Badge variant="muted" className="ml-1">removed</Badge>}</>}
      state={e.pay_status} price={e.price} paid={e.paid_total} outstanding={e.outstanding}
      extra={e.uncovered_value > 0 && e.pay_status !== "paid" ? <div className="text-sm font-semibold text-red-600">เรียนเกินยอดที่จ่าย {baht(e.uncovered_value)} ฿</div> : null}
      payments={cov?.payments ?? null} postUrl={`/api/enrollments/${pkg.id}/payments`}
      empty={`ยังไม่มีการจ่าย · ซื้อเมื่อ ${fmtThaiDate(todayBkk(new Date(pkg.purchased_at)))}`}
      onSaved={async () => { await load(); onChanged(); }}
    />
  );
}

function VisitPanel({ charge, onChanged }: { charge: VisitCharge; onChanged: () => void }) {
  const [d, setD] = useState<VisitPayments | null>(null);
  const load = useCallback(async () => setD(await api<VisitPayments>(`/api/attendance/${charge.attendance_id}/payments`)), [charge.attendance_id]);
  useEffect(() => { void load(); }, [load]);
  const c = d?.charge ?? charge;
  const what = c.course_name ? `เกินคอร์ส ${c.course_name} ${c.overflow_hours ?? ""} ชม.` : `${c.hours ?? "-"} ชม.`;
  return (
    <ChargeCard
      title={<>รายครั้ง {fmtThaiDate(c.date)} <span className="text-xs font-normal text-muted-foreground">({what})</span></>}
      state={c.state} price={c.fee} paid={c.paid} outstanding={c.outstanding} extra={null}
      payments={d?.payments ?? null} postUrl={`/api/attendance/${charge.attendance_id}/payments`} empty="ยังไม่มีการจ่าย"
      onSaved={async () => { await load(); onChanged(); }}
    />
  );
}

/** One thing to pay for (a course or a per-visit charge): totals, payment history and "Add payment". */
function ChargeCard({ title, state, price, paid, outstanding, extra, payments, postUrl, empty, onSaved }: {
  title: React.ReactNode; state: PayStatus; price: number; paid: number; outstanding: number; extra: React.ReactNode;
  payments: Payment[] | null; postUrl: string; empty: string; onSaved: () => Promise<void>;
}) {
  const { toast } = useFeedback();
  const [adding, setAdding] = useState(false);
  const blank = () => ({ date: todayBkk(), amount: "", method: "cash" as PayMethod | "", note: "" });
  const [f, setF] = useState(blank);
  const [err, setErr] = useState("");
  const draft = useFormDraft(`pay:${postUrl}`, f, (d) => { setF(d); setAdding(true); });

  async function save(ev: FormEvent) {
    ev.preventDefault();
    setErr("");
    const amount = Number(f.amount || 0);
    if (!(amount > 0)) { setErr("กรุณากรอกจำนวนเงิน (มากกว่า 0)"); return; }
    if (amount > outstanding) { setErr(`ยอดเกินที่ค้าง (ค้าง ${baht(outstanding)} ฿)`); return; }
    if (!f.date) { setErr("กรุณากรอกวันที่"); return; }
    try {
      const now = new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Bangkok", hour: "2-digit", minute: "2-digit", hour12: false }).format(new Date());
      await api(postUrl, { method: "POST", json: {
        amount, method: f.method || null, note: f.note || null,
        paid_at: f.date === todayBkk() ? null : `${f.date}T${now}`,
      } });
      toast(`บันทึกการจ่าย ${baht(amount)} ฿ แล้ว`);
      draft.clear();
      setAdding(false);
      setF(blank());
      await onSaved();
    } catch (x) {
      setErr((x as Error).message);
    }
  }

  return (
    <div className="rounded-lg border border-border bg-card p-3">
      <div className="flex flex-wrap items-center gap-x-6 gap-y-1">
        <div className="font-semibold">{title}</div>
        <StatusDot tone={DOT[state]} label={PAY_STATUS[state].label} showLabel />
        <div className="text-sm">ราคา <b>{baht(price)}</b> · จ่ายแล้ว <b>{baht(paid)}</b> · ค้าง <b className={outstanding > 0 ? "text-red-600" : ""}>{baht(outstanding)} ฿</b></div>
        {extra}
        {outstanding > 0 && !adding && (
          <Button size="sm" className="ml-auto" onClick={() => setAdding(true)}><Plus className="h-4 w-4" />Add payment</Button>
        )}
      </div>
      {adding && (
        <form onSubmit={save} noValidate className="mt-3 grid items-end gap-2 rounded-md border border-dashed border-border p-2 sm:grid-cols-[9rem_8rem_8rem_1fr_auto]">
          <DraftNote draft={draft} className="sm:col-span-5" />
          <div className="sm:col-span-5"><RequiredNote /></div>
          <Field label="Date" required><DateInput value={f.date} onChange={(v) => setF({ ...f, date: v })} /></Field>
          <Field label="Amount (฿)" required hint={`ค้าง ${baht(outstanding)}`}>
            <Input type="number" min="0" step="0.01" max={outstanding} value={f.amount} placeholder="0" autoFocus
              onChange={(x) => setF({ ...f, amount: x.target.value })} />
          </Field>
          <Field label="Method">
            <Select value={f.method} onChange={(x) => setF({ ...f, method: x.target.value as PayMethod | "" })}>
              {Object.entries(PAY_METHOD).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              <option value="">Not set</option>
            </Select>
          </Field>
          <Field label="Note"><Input value={f.note} onChange={(x) => setF({ ...f, note: x.target.value })} placeholder="เช่น งวดที่ 2" /></Field>
          <div className="flex gap-1">
            <Button type="button" variant="outline" onClick={() => { setAdding(false); setErr(""); }}>Cancel</Button>
            <Button type="submit" disabled={!(Number(f.amount || 0) > 0)}>Save</Button>
          </div>
          {err && <p className="text-sm text-destructive sm:col-span-5">{err}</p>}
        </form>
      )}
      {payments && payments.length > 0 && (
        <table className="mt-2 w-full text-sm">
          <thead><tr className="text-left text-xs text-muted-foreground"><th className="py-1 font-medium">Paid on</th><th className="font-medium">Amount</th><th className="font-medium">Method</th><th className="font-medium">Note</th><th className="font-medium">Received by</th><th></th></tr></thead>
          <tbody>
            {payments.map((p) => (
              <tr key={p.id} className={cn("border-t border-border", p.voided_at && "text-muted-foreground line-through")}>
                <td className="py-1">{fmtDateOf(p.paid_at)}</td>
                <td className="font-mono">{baht(p.amount)}</td>
                <td>{p.method ? PAY_METHOD[p.method] : "-"}</td>
                <td className="text-xs">{p.note}</td>
                <td className="text-xs">{p.received_by_name}</td>
                <td className="text-right"><PaymentActions p={p} onChanged={onSaved} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {payments && !payments.length && <p className="mt-2 text-sm text-muted-foreground">{empty}</p>}
    </div>
  );
}
