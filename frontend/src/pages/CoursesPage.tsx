import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Pencil, Plus } from "lucide-react";
import { api, UNIT_LABEL, type Course } from "@/lib/api";
import { SearchBox } from "@/components/SearchBox";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Field, Input, Select } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Table, TBody, THead, Td, Th } from "@/components/ui/table";

export default function CoursesPage() {
  const [courses, setCourses] = useState<Course[]>([]);
  const [editing, setEditing] = useState<Course | "new" | null>(null);
  const [q, setQ] = useState("");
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
              <tr><Th>Course</Th><Th>Subject</Th><Th>Level</Th><Th>Quota</Th><Th>Price</Th><Th>Valid for</Th><Th>Absent counts</Th><Th>Status</Th><Th></Th></tr>
            </THead>
            <TBody>
              {courses.map((c) => (
                <tr key={c.id} className={c.is_active ? "" : "opacity-60"}>
                  <Td className="font-semibold">{c.name}</Td>
                  <Td>{c.subject ?? <span className="text-muted-foreground">ทุกวิชา</span>}</Td>
                  <Td>{c.level ?? "-"}</Td>
                  <Td>{c.quota_amount} {UNIT_LABEL[c.quota_unit]}</Td>
                  <Td>{c.price.toLocaleString("th-TH")} ฿</Td>
                  <Td>{c.valid_days ? `${c.valid_days} วัน` : "ไม่หมดอายุ"}</Td>
                  <Td>{c.absent_deducts ? <Badge variant="warning">หักโควตา</Badge> : <span className="text-muted-foreground">ไม่หัก</span>}</Td>
                  <Td>{c.is_active ? <Badge variant="success">เปิดขาย</Badge> : <Badge variant="muted">Close</Badge>}</Td>
                  <Td><Button size="sm" variant="ghost" onClick={() => setEditing(c)}><Pencil className="h-4 w-4" />Edit</Button></Td>
                </tr>
              ))}
              {!courses.length && <tr><Td colSpan={9} className="py-10 text-center text-muted-foreground">ยังไม่มีคอร์ส</Td></tr>}
            </TBody>
          </Table>
        </CardContent>
      </Card>
      {editing && <CourseDialog course={editing === "new" ? null : editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); void load(); }} />}
    </div>
  );
}

function CourseDialog({ course, onClose, onSaved }: { course: Course | null; onClose: () => void; onSaved: () => void }) {
  const [f, setF] = useState({
    name: course?.name ?? "", subject: course?.subject ?? "", level: course?.level ?? "",
    price: String(course?.price ?? ""), quota_unit: course?.quota_unit ?? "session",
    quota_amount: String(course?.quota_amount ?? ""), valid_days: course?.valid_days ? String(course.valid_days) : "",
    absent_deducts: course?.absent_deducts ?? false, is_active: course?.is_active ?? true,
  });
  const [error, setError] = useState("");
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    const body = {
      ...f, subject: f.subject || null, level: f.level || null, price: Number(f.price), quota_amount: Number(f.quota_amount),
      valid_days: f.valid_days ? Number(f.valid_days) : null, absent_deducts: f.quota_unit === "session" && f.absent_deducts,
    };
    try {
      if (course) await api(`/api/courses/${course.id}`, { method: "PATCH", json: body });
      else await api("/api/courses", { method: "POST", json: body });
      onSaved();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle>{course ? "แก้ไขคอร์ส" : "เพิ่มคอร์ส"}</DialogTitle>
          <DialogDescription>เว้นวิชาว่าง = แพ็กเกจรวมใช้ได้ทุกวิชา · การแก้ราคา/โควตา ไม่กระทบแพ็กเกจที่ขายไปแล้ว</DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2">
          <Field label="Course name *" className="sm:col-span-2"><Input value={f.name} onChange={set("name")} required placeholder="เช่น คณิต ม.1 10 ครั้ง" /></Field>
          <Field label="Subject"><Input value={f.subject} onChange={set("subject")} placeholder="ว่าง = ทุกวิชา" /></Field>
          <Field label="Level"><Input value={f.level} onChange={set("level")} placeholder="เช่น ม.1" /></Field>
          <Field label="Quota unit *">
            <Select value={f.quota_unit} onChange={set("quota_unit")}>
              <option value="session">Sessions</option>
              <option value="hour">Hours</option>
            </Select>
          </Field>
          <Field label={`จำนวน (${f.quota_unit === "session" ? "ครั้ง" : "ชั่วโมง"}) *`}><Input type="number" min="0.5" step="0.5" value={f.quota_amount} onChange={set("quota_amount")} required /></Field>
          <Field label="Price (฿) *"><Input type="number" min="0" value={f.price} onChange={set("price")} required /></Field>
          <Field label="Valid for (days)"><Input type="number" min="1" value={f.valid_days} onChange={set("valid_days")} placeholder="ว่าง = ไม่หมดอายุ" /></Field>
          {f.quota_unit === "session" && (
            <label className="flex items-center gap-2 text-sm sm:col-span-2">
              <input type="checkbox" checked={f.absent_deducts} onChange={(e) => setF({ ...f, absent_deducts: e.target.checked })} />
              ขาดเรียน (ไม่แจ้งลา) หักโควตา 1 ครั้ง
            </label>
          )}
          <label className="flex items-center gap-2 text-sm sm:col-span-2">
            <input type="checkbox" checked={f.is_active} onChange={(e) => setF({ ...f, is_active: e.target.checked })} />
            เปิดขาย
          </label>
          {error && <p className="text-sm text-destructive sm:col-span-2">{error}</p>}
          <div className="flex justify-end gap-2 sm:col-span-2">
            <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
            <Button type="submit">Save</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
