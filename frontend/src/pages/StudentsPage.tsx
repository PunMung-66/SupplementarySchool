import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { IdCard, Pencil, Plus, Printer, Search } from "lucide-react";
import { api, baht, type Outstanding, type Student } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Table, TBody, THead, Td, Th } from "@/components/ui/table";
import { StudentAvatar } from "@/components/StudentAvatar";
import { StudentCardView } from "@/components/StudentCardView";

export default function StudentsPage() {
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("active");
  const [students, setStudents] = useState<Student[]>([]);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [editing, setEditing] = useState<Student | "new" | null>(null);
  const [cardFor, setCardFor] = useState<Student | null>(null);
  const [owing, setOwing] = useState<Map<number, Outstanding>>(new Map());
  useEffect(() => {
    api<Outstanding[]>("/api/payments/outstanding").then((xs) => setOwing(new Map(xs.map((x) => [x.student_id, x])))).catch(() => {});
  }, []);
  const navigate = useNavigate();

  const load = useCallback(async () => {
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (status) params.set("status", status);
    setStudents(await api<Student[]>(`/api/students?${params}`));
  }, [q, status]);

  useEffect(() => {
    const t = window.setTimeout(() => void load(), 250);
    return () => window.clearTimeout(t);
  }, [load]);

  function toggle(id: number) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id); else next.add(id);
      return next;
    });
  }

  const allSelected = students.length > 0 && students.every((s) => selected.has(s.id));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="mr-auto text-2xl font-bold">Students</h1>
        <div className="relative">
          <Search className="absolute left-2 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input className="w-64 pl-8" placeholder="Search name / nickname / ID" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search" />
        </div>
        <Select className="w-36" value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status">
          <option value="active">Active</option>
          <option value="inactive">Inactive</option>
          <option value="">All</option>
        </Select>
        <Button variant="outline" disabled={!selected.size} onClick={() => navigate(`/cards/print?ids=${[...selected].join(",")}`)}>
          <Printer className="h-4 w-4" />Print cards ({selected.size})
        </Button>
        <Button onClick={() => setEditing("new")}><Plus className="h-4 w-4" />Add student</Button>
      </div>

      <Card>
        <CardContent className="p-0">
          <Table>
            <THead>
              <tr>
                <Th className="w-8">
                  <input type="checkbox" aria-label="Select all" checked={allSelected}
                    onChange={() => setSelected(allSelected ? new Set() : new Set(students.map((s) => s.id)))} />
                </Th>
                <Th>ID</Th><Th></Th><Th>Nickname</Th><Th>Name</Th><Th>Grade / School</Th><Th>Parent</Th><Th>Payment</Th><Th>Card</Th><Th></Th>
              </tr>
            </THead>
            <TBody>
              {students.map((s) => (
                <tr key={s.id} className="hover:bg-muted/40">
                  <Td><input type="checkbox" aria-label={`เลือก ${s.nickname}`} checked={selected.has(s.id)} onChange={() => toggle(s.id)} /></Td>
                  <Td className="font-mono text-xs">{s.student_code}</Td>
                  <Td><StudentAvatar url={s.photo_url} className="h-10 w-8" /></Td>
                  <Td className="font-semibold"><Link to={`/students/${s.id}`} className="text-primary hover:underline">{s.nickname}</Link></Td>
                  <Td>{s.first_name} {s.last_name}{s.status === "inactive" && <Badge variant="muted" className="ml-2">Inactive</Badge>}</Td>
                  <Td className="text-muted-foreground">{[s.grade, s.school].filter(Boolean).join(" · ") || "-"}</Td>
                  <Td className="text-muted-foreground">{[s.parent_name, s.parent_phone].filter(Boolean).join(" · ") || "-"}</Td>
                  <Td><PayBadge o={owing.get(s.id)} /></Td>
                  <Td>{s.active_card ? <Badge variant="success">มีบัตร</Badge> : <Badge variant="warning">ยังไม่มี</Badge>}</Td>
                  <Td className="whitespace-nowrap text-right">
                    <Button size="sm" variant="ghost" onClick={() => setCardFor(s)}><IdCard className="h-4 w-4" />Card</Button>
                    <Button size="sm" variant="ghost" onClick={() => setEditing(s)}><Pencil className="h-4 w-4" />Edit</Button>
                  </Td>
                </tr>
              ))}
              {!students.length && <tr><Td colSpan={10} className="py-10 text-center text-muted-foreground">ไม่พบนักเรียน</Td></tr>}
            </TBody>
          </Table>
        </CardContent>
      </Card>

      {editing && (
        <StudentFormDialog
          student={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={() => { setEditing(null); void load(); }}
        />
      )}
      {cardFor && <CardDialog student={cardFor} onClose={() => setCardFor(null)} onChanged={(s) => { setCardFor(s); void load(); }} />}
    </div>
  );
}

const EMPTY = { nickname: "", first_name: "", last_name: "", grade: "", school: "", parent_name: "", parent_phone: "", status: "active", note: "" };

function StudentFormDialog({ student, onClose, onSaved }: { student: Student | null; onClose: () => void; onSaved: () => void }) {
  const [form, setForm] = useState(() =>
    student ? Object.fromEntries(Object.keys(EMPTY).map((k) => [k, (student as unknown as Record<string, string | null>)[k] ?? ""])) as typeof EMPTY : EMPTY,
  );
  const [photo, setPhoto] = useState<File | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof EMPTY) => (e: { target: { value: string } }) => setForm((f) => ({ ...f, [k]: e.target.value }));

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const saved = student
        ? await api<Student>(`/api/students/${student.id}`, { method: "PATCH", json: form })
        : await api<Student>("/api/students", { method: "POST", json: form });
      if (photo) {
        const fd = new FormData();
        fd.append("file", photo);
        await api(`/api/students/${saved.id}/photo`, { method: "POST", body: fd });
      }
      onSaved();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle>{student ? `แก้ไข ${student.student_code}` : "เพิ่มนักเรียน"}</DialogTitle>
          <DialogDescription>รหัสนักเรียนสร้างอัตโนมัติ · ช่องที่มี * ต้องกรอก</DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2">
          <Field label="Nickname *"><Input value={form.nickname} onChange={set("nickname")} required /></Field>
          <Field label="First name *"><Input value={form.first_name} onChange={set("first_name")} required /></Field>
          <Field label="Last name"><Input value={form.last_name} onChange={set("last_name")} /></Field>
          <Field label="Grade"><Input value={form.grade} onChange={set("grade")} placeholder="เช่น ป.5, ม.2" /></Field>
          <Field label="School"><Input value={form.school} onChange={set("school")} /></Field>
          <Field label="Status">
            <Select value={form.status} onChange={set("status")}>
              <option value="active">Active</option>
              <option value="inactive">Inactive</option>
            </Select>
          </Field>
          <Field label="Parent name"><Input value={form.parent_name} onChange={set("parent_name")} /></Field>
          <Field label="Parent phone"><Input value={form.parent_phone} onChange={set("parent_phone")} inputMode="tel" /></Field>
          <Field label="Photo" className="sm:col-span-2">
            <Input type="file" accept="image/*" onChange={(e) => setPhoto(e.target.files?.[0] ?? null)} />
          </Field>
          <Field label="Note" className="sm:col-span-2"><Textarea value={form.note} onChange={set("note")} /></Field>
          {error && <p className="text-sm text-destructive sm:col-span-2">{error}</p>}
          <div className="flex justify-end gap-2 sm:col-span-2">
            <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
            <Button type="submit" disabled={busy}>{busy ? "กำลังบันทึก…" : "บันทึก"}</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function CardDialog({ student, onClose, onChanged }: { student: Student; onClose: () => void; onChanged: (s: Student) => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const navigate = useNavigate();

  async function issue() {
    if (student.active_card && !window.confirm("ออกบัตรใหม่? บัตรเดิมจะใช้สแกนไม่ได้อีก (เช่น กรณีบัตรหาย)")) return;
    setBusy(true);
    setError("");
    try {
      await api(`/api/students/${student.id}/card`, { method: "POST" });
      onChanged(await api<Student>(`/api/students/${student.id}`));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle>บัตรนักเรียน · {student.nickname}</DialogTitle>
          <DialogDescription>
            {student.active_card ? `ออกบัตรเมื่อ ${new Date(student.active_card.issued_at).toLocaleString("th-TH", { timeZone: "Asia/Bangkok" })}` : "ยังไม่ได้ออกบัตร"}
          </DialogDescription>
        </DialogHeader>
        <div className="flex justify-center overflow-x-auto py-2">
          <div style={{ zoom: 1.4 }}><StudentCardView student={student} /></div>
        </div>
        {error && <p className="text-sm text-destructive">{error}</p>}
        <div className="flex flex-wrap justify-end gap-2 pt-2">
          <Button variant="outline" onClick={issue} disabled={busy}>{student.active_card ? "ออกบัตรใหม่ (บัตรหาย)" : "ออกบัตร"}</Button>
          <Button disabled={!student.active_card} onClick={() => navigate(`/cards/print?ids=${student.id}`)}><Printer className="h-4 w-4" />Print</Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function PayBadge({ o }: { o: Outstanding | undefined }) {
  if (!o) return <Badge variant="success">จ่ายครบ</Badge>;
  const partial = o.packages.some((p) => p.pay_status === "partial");
  return (
    <div className="space-y-0.5">
      <Badge variant={partial ? "warning" : "danger"}>{partial ? "ผ่อนอยู่" : "ยังไม่จ่าย"}</Badge>
      <div className="text-xs text-muted-foreground">ค้าง {baht(o.outstanding)} ฿</div>
      {o.uncovered_value > 0 && <div className="text-xs font-semibold text-red-600">เรียนแล้วยังไม่จ่าย {baht(o.uncovered_value)} ฿</div>}
    </div>
  );
}
