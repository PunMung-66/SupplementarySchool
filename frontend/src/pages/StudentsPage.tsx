import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { useFormDraft } from "@/lib/draft";
import { DraftNote } from "@/components/DraftNote";
import { CameraCaptureDialog } from "@/components/CameraCapture";
import { Link, useNavigate } from "react-router-dom";
import { Camera, IdCard, Pencil, Plus, Printer, Search, Upload, X } from "lucide-react";
import { api, baht, UNIT_LABEL, type Course, type Outstanding, type Student } from "@/lib/api";
import { useFeedback } from "@/components/feedback";
import { StatusDot } from "@/components/StatusDot";
import { fmtDateTime } from "@/lib/time";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { checkRequired, Field, Input, RequiredNote, Select, Textarea } from "@/components/ui/input";
import { cn } from "@/lib/utils";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Table, TBody, THead, Td, Th } from "@/components/ui/table";
import { StudentAvatar } from "@/components/StudentAvatar";
import { StudentCardView } from "@/components/StudentCardView";

const PAGE_SIZE = 20;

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

  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  useEffect(() => setPage(1), [q, status]);
  const load = useCallback(async () => {
    const params = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) });
    if (q) params.set("q", q);
    if (status) params.set("status", status);
    const r = await api<{ items: Student[]; total: number }>(`/api/students/page?${params}`);
    setStudents(r.items);
    setTotal(r.total);
  }, [q, status, page]);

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
                <Th>ID</Th><Th></Th><Th>Nickname</Th><Th>Name</Th><Th>Status</Th><Th className="whitespace-nowrap">Grade / School</Th><Th>Parent</Th><Th>Payment</Th><Th>Card</Th><Th></Th>
              </tr>
            </THead>
            <TBody>
              {students.map((s) => (
                <tr key={s.id} className="hover:bg-muted/40">
                  <Td><input type="checkbox" aria-label={`เลือก ${s.nickname}`} checked={selected.has(s.id)} onChange={() => toggle(s.id)} /></Td>
                  <Td className="whitespace-nowrap font-mono text-xs">{s.student_code}</Td>
                  <Td><StudentAvatar url={s.photo_url} round className="h-9 w-9" /></Td>
                  <Td className="font-semibold"><Link to={`/students/${s.id}`} className="text-primary hover:underline">{s.nickname}</Link></Td>
                  <Td className="max-w-40 truncate" title={`${s.first_name} ${s.last_name ?? ""}`}>{s.first_name} {s.last_name}</Td>
                  <Td><StatusDot tone={s.status === "active" ? "success" : "muted"} label={s.status === "active" ? "Active" : "Inactive"} showLabel /></Td>
                  <Td className="max-w-32 truncate text-xs text-muted-foreground" title={[s.grade, s.school].filter(Boolean).join(" · ")}>{[s.grade, s.school].filter(Boolean).join(" · ") || "-"}</Td>
                  <Td className="max-w-36 truncate text-xs text-muted-foreground" title={[s.parent_name, s.parent_phone].filter(Boolean).join(" · ")}>{[s.parent_name, s.parent_phone].filter(Boolean).join(" · ") || "-"}</Td>
                  <Td><PayBadge o={owing.get(s.id)} /></Td>
                  <Td>{s.active_card ? <StatusDot tone="success" label="มีบัตร" showLabel /> : <StatusDot tone="warning" label="ยังไม่มี" showLabel />}</Td>
                  <Td className="whitespace-nowrap text-right">
                    <Button size="sm" variant="ghost" onClick={() => setCardFor(s)}><IdCard className="h-4 w-4" />Card</Button>
                    <Button size="sm" variant="ghost" asChild><Link to={`/students/${s.id}`}><Pencil className="h-4 w-4" />Edit</Link></Button>
                  </Td>
                </tr>
              ))}
              {!students.length && <tr><Td colSpan={11} className="py-10 text-center text-muted-foreground">ไม่พบนักเรียน</Td></tr>}
            </TBody>
          </Table>
          <Pager page={page} total={total} size={PAGE_SIZE} onPage={setPage} />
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

type PickedCourse = { course_id: string; price: string; paid_now: string };

/** Add / edit a student. When adding, courses can be chosen right away (optional) — or later on the student's page. */
export function StudentFormDialog({ student, onClose, onSaved }: { student: Student | null; onClose: () => void; onSaved: (s: Student) => void }) {
  const [form, setForm] = useState(() =>
    student ? Object.fromEntries(Object.keys(EMPTY).map((k) => [k, (student as unknown as Record<string, string | null>)[k] ?? ""])) as typeof EMPTY : EMPTY,
  );
  const [photo, setPhoto] = useState<File | null>(null);
  const [shooting, setShooting] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const [preview, setPreview] = useState<string | null>(null);
  useEffect(() => {
    if (!photo) { setPreview(null); return; }
    const u = URL.createObjectURL(photo);
    setPreview(u);
    return () => URL.revokeObjectURL(u);
  }, [photo]);
  const [error, setError] = useState("");
  const [errs, setErrs] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [courses, setCourses] = useState<Course[]>([]);
  const [picked, setPicked] = useState<PickedCourse[]>([]);
  const { toast } = useFeedback();
  useEffect(() => { if (!student) api<Course[]>("/api/courses?active_only=true").then(setCourses).catch(() => {}); }, [student]);
  const draft = useFormDraft(student ? `student:edit:${student.id}` : "student:new", { form, picked }, (d) => { setForm(d.form); setPicked(d.picked); });
  const set = (k: keyof typeof EMPTY) => (e: { target: { value: string } }) => { setForm((f) => ({ ...f, [k]: e.target.value })); setErrs((x) => ({ ...x, [k]: "" })); };
  const setPick = (i: number, p: Partial<PickedCourse>) => setPicked((xs) => xs.map((x, j) => (j === i ? { ...x, ...p } : x)));

  async function submit(e: FormEvent) {
    e.preventDefault();
    const missing = checkRequired(form, { nickname: "ชื่อเล่น" });
    picked.forEach((p, i) => { if (!p.course_id) missing[`c${i}`] = "กรุณาเลือกคอร์ส หรือกด ✕ เพื่อเอาออก"; });
    setErrs(missing);
    if (Object.keys(missing).length) return;
    setBusy(true);
    setError("");
    try {
      const packages = picked.map((p) => ({
        course_id: Number(p.course_id), price: p.price === "" ? null : Number(p.price), paid_now: p.paid_now === "" ? 0 : Number(p.paid_now),
        payment_method: "cash",
      }));
      const saved = student
        ? await api<Student>(`/api/students/${student.id}`, { method: "PATCH", json: form })
        : await api<Student>("/api/students", { method: "POST", json: { ...form, packages } });
      if (photo) {
        const fd = new FormData();
        fd.append("file", photo);
        await api(`/api/students/${saved.id}/photo`, { method: "POST", body: fd });
      }
      draft.clear();
      toast(student ? "Saved" : `เพิ่ม ${saved.nickname} (${saved.student_code}) แล้ว`);
      onSaved(saved);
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
          <DialogTitle>{student ? `Edit ${student.student_code}` : "Add student"}</DialogTitle>
          <DialogDescription>รหัสนักเรียนสร้างอัตโนมัติ</DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} noValidate className="grid gap-3 sm:grid-cols-2">
          <DraftNote draft={draft} className="sm:col-span-2" />
          <RequiredNote />
          <Field label="Nickname" required error={errs.nickname} className="sm:col-start-1">
            <Input value={form.nickname} onChange={set("nickname")} aria-invalid={!!errs.nickname} />
          </Field>
          <Field label="First name" error={errs.first_name}>
            <Input value={form.first_name} onChange={set("first_name")} aria-invalid={!!errs.first_name} />
          </Field>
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
            <div className="flex items-center gap-3">
              <StudentAvatar url={preview ?? student?.photo_url} className="h-24 w-20 shrink-0" />
              <input ref={fileInput} type="file" accept="image/*" className="hidden" onChange={(e) => { setPhoto(e.target.files?.[0] ?? null); e.target.value = ""; }} />
              <div className="flex flex-wrap gap-2">
                <Button type="button" variant="outline" size="sm" onClick={() => fileInput.current?.click()}><Upload className="h-4 w-4" />Upload</Button>
                <Button type="button" variant="outline" size="sm" onClick={() => setShooting(true)}><Camera className="h-4 w-4" />Camera</Button>
                {photo && <Button type="button" variant="ghost" size="sm" onClick={() => setPhoto(null)} aria-label="Remove chosen photo"><X className="h-4 w-4" /></Button>}
                <span className="w-full text-xs text-muted-foreground">{photo ? `เลือกแล้ว: ${photo.name}` : "เลือกรูปจากไฟล์ หรือถ่ายด้วยกล้อง"}</span>
              </div>
              {shooting && <CameraCaptureDialog onClose={() => setShooting(false)} onCapture={(f) => setPhoto(f)} />}
            </div>
          </Field>
          <Field label="Note" className="sm:col-span-2"><Textarea value={form.note} onChange={set("note")} /></Field>
          {!student && (
            <div className="space-y-2 rounded-lg border border-border p-3 sm:col-span-2">
              <div className="flex items-center justify-between">
                <div>
                  <div className="text-sm font-medium">Courses <span className="font-normal text-muted-foreground">(optional)</span></div>
                  <div className="text-xs text-muted-foreground">เลือกคอร์สที่จะเรียนได้เลย หรือไปเพิ่มทีหลังที่หน้านักเรียนก็ได้ · ไม่มีคอร์ส = จ่ายรายครั้ง</div>
                </div>
                <Button type="button" size="sm" variant="outline" onClick={() => setPicked((xs) => [...xs, { course_id: "", price: "", paid_now: "" }])}>
                  <Plus className="h-4 w-4" />Add course
                </Button>
              </div>
              {picked.map((p, i) => (
                <div key={i} className="grid items-end gap-2 sm:grid-cols-[2fr_1fr_1fr_auto]">
                  <Field label="Course" required error={errs[`c${i}`]}>
                    <Select value={p.course_id} aria-invalid={!!errs[`c${i}`]} onChange={(e) => {
                      const c = courses.find((x) => String(x.id) === e.target.value);
                      setPick(i, { course_id: e.target.value, price: c ? String(c.price) : "", paid_now: c ? String(c.price) : "" });
                      setErrs((x) => ({ ...x, [`c${i}`]: "" }));
                    }}>
                      <option value="">— เลือกคอร์ส —</option>
                      {courses.map((c) => <option key={c.id} value={c.id}>{c.name} · {c.quota_amount} {UNIT_LABEL[c.quota_unit]}</option>)}
                    </Select>
                  </Field>
                  <Field label="Price (฿)"><Input type="number" min={0} value={p.price} onChange={(e) => setPick(i, { price: e.target.value })} /></Field>
                  <Field label="Paid today (฿)"><Input type="number" min={0} value={p.paid_now} onChange={(e) => setPick(i, { paid_now: e.target.value })} /></Field>
                  <Button type="button" variant="ghost" size="icon" aria-label="Remove course" onClick={() => setPicked((xs) => xs.filter((_, j) => j !== i))}><X className="h-4 w-4" /></Button>
                </div>
              ))}
            </div>
          )}
          {error && <p className="text-sm text-destructive sm:col-span-2">{error}</p>}
          <div className="flex justify-end gap-2 sm:col-span-2">
            <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
            <Button type="submit" disabled={busy}>{busy ? "Saving…" : "Save"}</Button>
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
            {student.active_card ? `ออกบัตรเมื่อ ${fmtDateTime(student.active_card.issued_at)}` : "ยังไม่ได้ออกบัตร"}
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
  if (!o) return <StatusDot tone="success" label="จ่ายครบ" showLabel />;
  const partial = o.packages.some((p) => p.pay_status === "partial" || p.paid_total > 0);
  const tip = `ค้าง ${baht(o.outstanding)} ฿` + (o.uncovered_value > 0 ? ` · เรียนแล้วยังไม่จ่าย ${baht(o.uncovered_value)} ฿` : "");
  return (
    <Link to="/payments" className="block whitespace-nowrap hover:underline" title={tip}>
      <StatusDot tone={partial ? "warning" : "danger"} label={partial ? "ผ่อนอยู่" : "ยังไม่จ่าย"} showLabel />
      <div className={cn("pl-4 font-mono text-[11px]", o.uncovered_value > 0 ? "text-red-600" : "text-muted-foreground")}>{baht(o.outstanding || o.uncovered_value)} ฿</div>
    </Link>
  );
}

/** Previous / next and page numbers (with … for long lists). */
export function Pager({ page, total, size, onPage }: { page: number; total: number; size: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / size));
  const nums = [...new Set([1, page - 1, page, page + 1, pages])].filter((n) => n >= 1 && n <= pages).sort((a, b) => a - b);
  const from = total ? (page - 1) * size + 1 : 0;
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border px-3 py-2 text-sm">
      <span className="text-muted-foreground">{from}–{Math.min(page * size, total)} of {total}</span>
      <div className="flex items-center gap-1">
        <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => onPage(page - 1)}>Previous</Button>
        {nums.map((n, i) => (
          <span key={n} className="flex items-center gap-1">
            {i > 0 && n - nums[i - 1] > 1 && <span className="px-1 text-muted-foreground">…</span>}
            <Button size="sm" variant={n === page ? "default" : "ghost"} aria-current={n === page ? "page" : undefined} onClick={() => onPage(n)}>{n}</Button>
          </span>
        ))}
        <Button size="sm" variant="outline" disabled={page >= pages} onClick={() => onPage(page + 1)}>Next</Button>
      </div>
    </div>
  );
}
