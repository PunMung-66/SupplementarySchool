import { useState, type FormEvent } from "react";
import { useFormDraft } from "@/lib/draft";
import { DraftNote } from "@/components/DraftNote";
import { Pencil, Trash2 } from "lucide-react";
import { api, baht, PAY_METHOD, type Payment, type PayMethod } from "@/lib/api";
import { fmtDateOf, toLocalInput } from "@/lib/time";
import { useFeedback } from "@/components/feedback";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { DateInput, Field, Input, RequiredNote, Select } from "@/components/ui/input";

/** Edit / Delete of one payment. Only the saved values are kept (no edit history). Staff and admin. */
export function PaymentActions({ p, onChanged }: { p: Payment; onChanged: () => void | Promise<void> }) {
  const { confirm, toast } = useFeedback();
  const [editing, setEditing] = useState(false);
  if (p.voided_at) return null;  // cancelled under the old rule: shown struck through, nothing to do
  async function remove() {
    const ok = await confirm({
      title: `Delete payment ${baht(p.amount)} ฿?`,
      body: `วันที่ ${fmtDateOf(p.paid_at)} · ลบแล้วรายการนี้จะหายไปเลย (ไม่เก็บประวัติ) ยอดค้างจะคำนวณใหม่`,
    });
    if (!ok) return;
    try {
      await api(`/api/payments/${p.id}`, { method: "DELETE" });
      toast("ลบรายการจ่ายแล้ว");
      await onChanged();
    } catch (e) {
      toast((e as Error).message, "error");
    }
  }
  return (
    <span className="inline-flex whitespace-nowrap">
      <Button size="sm" variant="ghost" onClick={() => setEditing(true)} aria-label="Edit payment"><Pencil className="h-4 w-4" /></Button>
      <Button size="sm" variant="ghost" className="text-destructive" onClick={() => void remove()} aria-label="Delete payment"><Trash2 className="h-4 w-4" /></Button>
      {editing && <EditPaymentDialog p={p} onClose={() => setEditing(false)} onSaved={async () => { setEditing(false); await onChanged(); }} />}
    </span>
  );
}

function EditPaymentDialog({ p, onClose, onSaved }: { p: Payment; onClose: () => void; onSaved: () => Promise<void> }) {
  const { toast } = useFeedback();
  const local = toLocalInput(p.paid_at);  // YYYY-MM-DDTHH:mm, Bangkok
  const [f, setF] = useState({ date: local.slice(0, 10), amount: String(p.amount), method: (p.method ?? "") as PayMethod | "", note: p.note ?? "" });
  const [err, setErr] = useState("");
  const draft = useFormDraft(`pay:edit:${p.id}`, f, setF);
  async function save(ev: FormEvent) {
    ev.preventDefault();
    setErr("");
    const amount = Number(f.amount || 0);
    if (!(amount > 0)) { setErr("กรุณากรอกจำนวนเงิน (มากกว่า 0)"); return; }
    if (!f.date) { setErr("กรุณากรอกวันที่"); return; }
    try {
      await api(`/api/payments/${p.id}`, { method: "PUT", json: {
        amount, method: f.method || null, note: f.note || null, paid_at: `${f.date}T${local.slice(11, 16) || "12:00"}`,
      } });
      draft.clear();
      toast("แก้รายการจ่ายแล้ว");
      await onSaved();
    } catch (x) {
      setErr((x as Error).message);
    }
  }
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle>Edit payment</DialogTitle>
          <DialogDescription>แก้แล้วจะเก็บเฉพาะค่าที่บันทึกล่าสุด</DialogDescription>
        </DialogHeader>
        <form onSubmit={save} noValidate className="space-y-3">
          <DraftNote draft={draft} />
          <RequiredNote />
          <Field label="Date" required><DateInput value={f.date} onChange={(v) => setF({ ...f, date: v })} /></Field>
          <Field label="Amount (฿)" required>
            <Input type="number" min="0" step="0.01" value={f.amount} onChange={(x) => setF({ ...f, amount: x.target.value })} autoFocus />
          </Field>
          <Field label="Method">
            <Select value={f.method} onChange={(x) => setF({ ...f, method: x.target.value as PayMethod | "" })}>
              {Object.entries(PAY_METHOD).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              <option value="">Not set</option>
            </Select>
          </Field>
          <Field label="Note"><Input value={f.note} onChange={(x) => setF({ ...f, note: x.target.value })} /></Field>
          {err && <p className="text-sm text-destructive">{err}</p>}
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
            <Button type="submit" disabled={!(Number(f.amount || 0) > 0)}>Save</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
