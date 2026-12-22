import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useFormDraft } from "@/lib/draft";
import { DraftNote } from "@/components/DraftNote";
import { CourseTypeConfirmDialog, CourseTypeHistory } from "@/components/CourseTypeChange";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { api, UNIT_LABEL, type Course } from "@/lib/api";
import { SearchBox } from "@/components/SearchBox";
import { useFeedback } from "@/components/feedback";
import { TypeToConfirmDialog } from "@/components/TypeToConfirm";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { checkRequired, Field, Input, RequiredNote, Select } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Table, TBody, THead, Td, Th } from "@/components/ui/table";

export default function CoursesPage() {
  const [courses, setCourses] = useState<Course[]>([]);
  const [editing, setEditing] = useState<Course | "new" | null>(null);
  const [q, setQ] = useState("");
  const [deleting, setDeleting] = useState<Course | null>(null);
  const { toast } = useFeedback();
  const onSearch = useCallback((v: string) => setQ(v), []);
  const load = useCallback(async () => setCourses(await api<Course[]>(`/api/courses${q ? `?q=${encodeURIComponent(q)}` : ""}`)), [q]);
  useEffect(() => { void load(); }, [load]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="mr-auto text-2xl font-bold">Courses</h1>
        <SearchBox onSearch={onSearch} placeholder="Search course…" />
        <Button onClick={() => setEditing("new")}><Plus className="h-4 w-4" />Add course</Button>
      </div>
      <Card>
        <CardContent className="p-0">
          <Table>
            <THead>
              <tr><Th>Course</Th><Th>Subject</Th><Th>Level</Th><Th>Quota</Th><Th>Price</Th><Th>Valid for</Th><Th>Status</Th><Th></Th></tr>
            </THead>
            <TBody>
              {courses.map((c) => (
                <tr key={c.id} className={c.is_active ? "" : "opacity-60"}>
                  <Td className="font-semibold">{c.name}{c.no_makeup && <Badge variant="warning" className="ml-1">ไม่ชดเชย</Badge>}</Td>
                  <Td>{c.subject ?? <span className="text-muted-foreground">ทุกวิชา</span>}</Td>
                  <Td>{c.level ?? "-"}</Td>
                  <Td>{c.quota_amount} {UNIT_LABEL[c.quota_unit]}</Td>
                  <Td>{c.price.toLocaleString("th-TH")} ฿</Td>
                  <Td>{c.valid_days ? `${c.valid_days} วัน` : "ไม่หมดอายุ"}</Td>
                  <Td>{c.is_active ? <Badge variant="success">Open</Badge> : <Badge variant="muted">Closed</Badge>}</Td>
                  <Td className="whitespace-nowrap text-right">
                    <Button size="sm" variant="ghost" onClick={() => setEditing(c)}><Pencil className="h-4 w-4" />Edit</Button>
                    <Button size="sm" variant="ghost" className="text-destructive" aria-label={`Delete ${c.name}`}
                      onClick={() => setDeleting(c)}>
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </Td>
                </tr>
              ))}
              {!courses.length && <tr><Td colSpan={9} className="py-10 text-center text-muted-foreground">ยังไม่มีคอร์ส</Td></tr>}
            </TBody>
          </Table>
        </CardContent>
      </Card>
      {editing && <CourseDialog course={editing === "new" ? null : editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); void load(); }} />}
      {deleting && (
        <TypeToConfirmDialog title={`Delete ${deleting.name}?`} name={deleting.name}
          body={<>
            <p>คอร์สนี้จะไม่มีให้เลือกอีก แต่ประวัติเช็คชื่อ การจ่ายเงิน และรายงานยังเก็บไว้</p>
            <p>ถ้ายังมีนักเรียนเรียนคอร์สนี้อยู่จะลบไม่ได้ ต้องกด End course ที่หน้านักเรียนให้ครบก่อน</p>
          </>}
          onClose={() => setDeleting(null)}
          onConfirm={async () => {
            const r = await api<{ message: string }>(`/api/courses/${deleting.id}`, { method: "DELETE" });
            toast(r.message);
            setDeleting(null);
            await load();
          }} />
      )}
    </div>
  );
}

function CourseDialog({ course, onClose, onSaved }: { course: Course | null; onClose: () => void; onSaved: () => void }) {
  const { toast } = useFeedback();
  const [f, setF] = useState({
    name: course?.name ?? "", subject: course?.subject ?? "", level: course?.level ?? "",
    price: course ? String(course.price) : "", quota_unit: course?.quota_unit ?? "hour",
    quota_amount: course ? String(course.quota_amount) : "", valid_days: course?.valid_days ? String(course.valid_days) : "",
    absent_deducts: course?.absent_deducts ?? false, no_makeup: course?.no_makeup ?? false, is_active: course?.is_active ?? true,
  });
  const draft = useFormDraft(course ? `course:edit:${course.id}` : "course:new", f, setF);
  const [errs, setErrs] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [askType, setAskType] = useState<Record<string, unknown> | null>(null);  // body waiting for the type-change confirmation
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => { setF({ ...f, [k]: e.target.value }); setErrs({ ...errs, [k]: "" }); };

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    const missing = checkRequired(f, { name: "ชื่อคอร์ส", quota_amount: "จำนวนชั่วโมง/ครั้ง", price: "ราคา" });
    setErrs(missing);
    if (Object.keys(missing).length) return;
    const body = {
      ...f, subject: f.subject || null, level: f.level || null, price: Number(f.price), quota_amount: Number(f.quota_amount),
      valid_days: f.valid_days ? Number(f.valid_days) : null, absent_deducts: f.quota_unit === "session" && !f.no_makeup && f.absent_deducts,
    };
    if (course && f.no_makeup !== course.no_makeup) { setAskType(body); return; }  // show what it changes first
    try { await save(body); } catch (err) { setError((err as Error).message); }
  }

  async function save(body: Record<string, unknown>) {
    if (course) await api(`/api/courses/${course.id}`, { method: "PATCH", json: body });
    else await api("/api/courses", { method: "POST", json: body });
    draft.clear();
    toast(course ? "Saved" : "เพิ่มคอร์สแล้ว");
    onSaved();
  }

  const unitWord = f.quota_unit === "session" ? "ครั้ง" : "ชั่วโมง";
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle>{course ? "Edit course" : "Add course"}</DialogTitle>
          <DialogDescription>เว้นวิชาว่าง = ใช้ได้ทุกวิชา · การแก้ราคา/จำนวน ไม่กระทบคอร์สที่นักเรียนซื้อไปแล้ว · ไม่ต้องใส่เวลาเรียน (ดูได้ที่ Schedule) · คอร์สไม่ผูกกับครู เลือกครูตอนเช็คชื่อ</DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} noValidate className="grid gap-3 sm:grid-cols-2">
          <DraftNote draft={draft} className="sm:col-span-2" />
          <RequiredNote />
          <Field label="Course name" required error={errs.name} className="sm:col-span-2">
            <Input value={f.name} onChange={set("name")} aria-invalid={!!errs.name} placeholder="เช่น คณิต ม.1 20 ชั่วโมง" />
          </Field>
          <Field label="Subject"><Input value={f.subject} onChange={set("subject")} placeholder="ว่าง = ทุกวิชา" /></Field>
          <Field label="Level"><Input value={f.level} onChange={set("level")} placeholder="เช่น ม.1" /></Field>
          <Field label="Quota unit" required>
            <Select value={f.quota_unit} onChange={set("quota_unit")}>
              <option value="hour">Hours</option>
              <option value="session">Sessions</option>
            </Select>
          </Field>
          <Field label={`Amount (${unitWord})`} required error={errs.quota_amount}>
            <Input type="number" min="0.5" step="0.5" value={f.quota_amount} onChange={set("quota_amount")} aria-invalid={!!errs.quota_amount} />
          </Field>
          <Field label="Price (฿)" required error={errs.price}>
            <Input type="number" min="0" value={f.price} onChange={set("price")} aria-invalid={!!errs.price} />
          </Field>
          <Field label="Valid for (days)"><Input type="number" min="1" value={f.valid_days} onChange={set("valid_days")} placeholder="ว่าง = ไม่หมดอายุ" /></Field>
          <div className="sm:col-span-2 rounded-md border border-border p-2">
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={f.no_makeup} onChange={(e) => setF({ ...f, no_makeup: e.target.checked })} />
              <span className="font-semibold">No make-up (ไม่ชดเชย)</span>
            </label>
            <p className="mt-1 text-xs text-muted-foreground">
              ติ๊ก = นักเรียนลาหรือแจ้งยกเลิก (หรือขาด) ก็หักโควตาตามช่วงเวลาที่ลาเหมือนมาเรียน และเรียนชดเชยไม่ได้ · ไม่ติ๊ก = ชดเชยได้ ลาไม่หักโควตา
              {course && f.no_makeup !== course.no_makeup && (
                <span className="mt-1 block font-semibold text-amber-700">เปลี่ยนแล้วนักเรียนที่ยังเรียนคอร์สนี้ทุกคนเปลี่ยนตามทันที วันลาเก่าจะคิดใหม่ — กด Save เพื่อดูว่ารายได้เปลี่ยนอะไรบ้างก่อนยืนยัน</span>
              )}
            </p>
            {course && <CourseTypeHistory courseId={course.id} />}
          </div>
          {f.quota_unit === "session" && !f.no_makeup && (
            <label className="flex items-center gap-2 text-sm sm:col-span-2">
              <input type="checkbox" checked={f.absent_deducts} onChange={(e) => setF({ ...f, absent_deducts: e.target.checked })} />
              ขาดเรียน (ไม่แจ้งลา) หักโควตา 1 ครั้ง
            </label>
          )}
          <label className="flex items-center gap-2 text-sm sm:col-span-2">
            <input type="checkbox" checked={f.is_active} onChange={(e) => setF({ ...f, is_active: e.target.checked })} />
            Open for sale (เปิดขาย)
          </label>
          {error && <p className="text-sm text-destructive sm:col-span-2">{error}</p>}
          <div className="flex justify-end gap-2 sm:col-span-2">
            <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
            <Button type="submit">Save</Button>
          </div>
        </form>
        {askType && course && (
          <CourseTypeConfirmDialog course={course} noMakeup={f.no_makeup} onCancel={() => setAskType(null)}
            onConfirm={async () => { await save(askType); setAskType(null); }} />
        )}
      </DialogContent>
    </Dialog>
  );
}
