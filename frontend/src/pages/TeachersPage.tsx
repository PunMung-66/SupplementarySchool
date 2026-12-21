import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { CalendarRange, Pencil, Plus, Trash2 } from "lucide-react";
import { api, type Room, type Teacher } from "@/lib/api";
import { SearchBox } from "@/components/SearchBox";
import { useRemove } from "@/components/feedback";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { checkRequired, Field, Input, RequiredNote, Select } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Table, TBody, THead, Td, Th } from "@/components/ui/table";

export default function TeachersPage() {
  const [teachers, setTeachers] = useState<Teacher[]>([]);
  const [rooms, setRooms] = useState<Room[]>([]);
  const [editT, setEditT] = useState<Teacher | "new" | null>(null);
  const [editR, setEditR] = useState<Room | "new" | null>(null);
  const [qt, setQt] = useState("");
  const [qr, setQr] = useState("");
  const remove = useRemove();
  const onSearchT = useCallback((v: string) => setQt(v), []);
  const onSearchR = useCallback((v: string) => setQr(v), []);
  const load = useCallback(async () => {
    const qs = (q: string) => (q ? `?q=${encodeURIComponent(q)}` : "");
    const [t, r] = await Promise.all([api<Teacher[]>(`/api/teachers${qs(qt)}`), api<Room[]>(`/api/rooms${qs(qr)}`)]);
    setTeachers(t);
    setRooms(r);
  }, [qt, qr]);
  useEffect(() => { void load(); }, [load]);
  const done = () => { setEditT(null); setEditR(null); void load(); };

  return (
    <div className="grid gap-6 lg:grid-cols-[2fr_1fr]">
      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="mr-auto text-2xl font-bold">Teachers</h1>
          <SearchBox onSearch={onSearchT} placeholder="Search teacher…" className="max-w-56" />
          <Button onClick={() => setEditT("new")}><Plus className="h-4 w-4" />Add teacher</Button>
        </div>
        <Card>
          <CardContent className="p-0">
            <Table>
              <THead><tr><Th>Name</Th><Th>Phone</Th><Th>Pay rate</Th><Th>Status</Th><Th></Th></tr></THead>
              <TBody>
                {teachers.map((t) => (
                  <tr key={t.id} className={t.is_active ? "" : "opacity-60"}>
                    <Td className="font-semibold">{t.name}</Td>
                    <Td>{t.phone ?? "-"}</Td>
                    <Td>{t.pay_rate.toLocaleString("th-TH")} ฿ / {t.pay_type === "hour" ? "ชั่วโมง" : "ครั้ง"}</Td>
                    <Td>{t.is_active ? <Badge variant="success">สอนอยู่</Badge> : <Badge variant="muted">พัก</Badge>}</Td>
                    <Td className="whitespace-nowrap">
                      <Button size="sm" variant="ghost" asChild><Link to={`/timetable/${t.id}`}><CalendarRange className="h-4 w-4" />Timetable</Link></Button>
                      <Button size="sm" variant="ghost" onClick={() => setEditT(t)}><Pencil className="h-4 w-4" />Edit</Button>
                      <Button size="sm" variant="ghost" className="text-destructive" aria-label={`Delete ${t.name}`}
                        onClick={async () => { if (await remove(`/api/teachers/${t.id}`, "teacher", t.name)) void load(); }}>
                        <Trash2 className="h-4 w-4" />
                      </Button>
                    </Td>
                  </tr>
                ))}
                {!teachers.length && <tr><Td colSpan={5} className="text-center text-muted-foreground">ยังไม่มีครู</Td></tr>}
              </TBody>
            </Table>
          </CardContent>
        </Card>
      </div>
      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="mr-auto text-2xl font-bold">Rooms</h2>
          <SearchBox onSearch={onSearchR} placeholder="Search room…" className="max-w-40" />
          <Button variant="outline" onClick={() => setEditR("new")}><Plus className="h-4 w-4" />Add room</Button>
        </div>
        <Card>
          <CardContent className="p-0">
            <Table>
              <THead><tr><Th>Room</Th><Th>Capacity</Th><Th></Th></tr></THead>
              <TBody>
                {rooms.map((r) => (
                  <tr key={r.id}>
                    <Td className="font-semibold">{r.name}</Td>
                    <Td>{r.capacity ?? "-"}</Td>
                    <Td className="whitespace-nowrap text-right">
                      <Button size="sm" variant="ghost" onClick={() => setEditR(r)} title="Edit"><Pencil className="h-4 w-4" /></Button>
                      <Button size="sm" variant="ghost" className="text-destructive" aria-label={`Delete ${r.name}`}
                        onClick={async () => { if (await remove(`/api/rooms/${r.id}`, "room", r.name)) void load(); }}>
                        <Trash2 className="h-4 w-4" />
                      </Button>
                    </Td>
                  </tr>
                ))}
                {!rooms.length && <tr><Td colSpan={3} className="text-center text-muted-foreground">ยังไม่มีห้อง</Td></tr>}
              </TBody>
            </Table>
          </CardContent>
        </Card>
      </div>
      {editT && <TeacherDialog t={editT === "new" ? null : editT} onClose={() => setEditT(null)} onSaved={done} />}
      {editR && <RoomDialog r={editR === "new" ? null : editR} onClose={() => setEditR(null)} onSaved={done} />}
    </div>
  );
}

function TeacherDialog({ t, onClose, onSaved }: { t: Teacher | null; onClose: () => void; onSaved: () => void }) {
  const [f, setF] = useState({
    name: t?.name ?? "", phone: t?.phone ?? "", pay_type: t?.pay_type ?? "hour",
    pay_rate: String(t?.pay_rate ?? 0), is_active: t?.is_active ?? true,
  });
  const [error, setError] = useState("");
  const [errs, setErrs] = useState<Record<string, string>>({});
  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    const missing = checkRequired(f, { name: "ชื่อครู", pay_rate: "อัตราค่าสอน" });
    setErrs(missing);
    if (Object.keys(missing).length) return;
    try {
      await api(t ? `/api/teachers/${t.id}` : "/api/teachers", {
        method: t ? "PATCH" : "POST", json: { ...f, phone: f.phone || null, pay_rate: Number(f.pay_rate) },
      });
      onSaved();
    } catch (err) {
      setError((err as Error).message);
    }
  }
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader><DialogTitle>{t ? "Edit teacher" : "Add teacher"}</DialogTitle></DialogHeader>
        <form onSubmit={submit} noValidate className="grid gap-3 sm:grid-cols-2">
          <RequiredNote />
          <Field label="Name" required error={errs.name} className="sm:col-span-2">
            <Input value={f.name} aria-invalid={!!errs.name} onChange={(e) => { setF({ ...f, name: e.target.value }); setErrs({}); }} />
          </Field>
          <Field label="Phone"><Input value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} /></Field>
          <Field label="Pay type" required hint="ต่อชั่วโมง: ชั่วโมงเรียนของนักเรียนแต่ละคน × อัตรา · ต่อครั้ง: อัตรา × จำนวนเช็คชื่อ">
            <Select value={f.pay_type} onChange={(e) => setF({ ...f, pay_type: e.target.value as "hour" | "session" })}>
              <option value="hour">Per hour</option>
              <option value="session">Per session</option>
            </Select>
          </Field>
          <Field label="Rate (฿)" required error={errs.pay_rate}>
            <Input type="number" min={0} step="0.01" value={f.pay_rate} aria-invalid={!!errs.pay_rate} onChange={(e) => setF({ ...f, pay_rate: e.target.value })} />
          </Field>
          <label className="flex items-center gap-2 text-sm sm:col-span-2">
            <input type="checkbox" checked={f.is_active} onChange={(e) => setF({ ...f, is_active: e.target.checked })} />ยังสอนอยู่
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

function RoomDialog({ r, onClose, onSaved }: { r: Room | null; onClose: () => void; onSaved: () => void }) {
  const [f, setF] = useState({ name: r?.name ?? "", capacity: String(r?.capacity ?? "") });
  const [error, setError] = useState("");
  const [errs, setErrs] = useState<Record<string, string>>({});
  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    const missing = checkRequired(f, { name: "ชื่อห้อง" });
    setErrs(missing);
    if (Object.keys(missing).length) return;
    try {
      await api(r ? `/api/rooms/${r.id}` : "/api/rooms", {
        method: r ? "PATCH" : "POST", json: { name: f.name, capacity: f.capacity ? Number(f.capacity) : null },
      });
      onSaved();
    } catch (err) {
      setError((err as Error).message);
    }
  }
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader><DialogTitle>{r ? "Edit room" : "Add room"}</DialogTitle></DialogHeader>
        <form onSubmit={submit} noValidate className="grid gap-3 sm:grid-cols-2">
          <RequiredNote />
          <Field label="Room name" required error={errs.name} className="sm:col-start-1">
            <Input value={f.name} aria-invalid={!!errs.name} onChange={(e) => { setF({ ...f, name: e.target.value }); setErrs({}); }} />
          </Field>
          <Field label="Capacity"><Input type="number" min={1} value={f.capacity} onChange={(e) => setF({ ...f, capacity: e.target.value })} /></Field>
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
