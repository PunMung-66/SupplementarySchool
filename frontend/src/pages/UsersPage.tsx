import { useCallback, useEffect, useState, type FormEvent } from "react";
import { KeyRound, Pencil, Plus } from "lucide-react";
import { api, ROLE_LABEL, type Role, type Teacher, type User } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Field, Input, Select } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Table, TBody, THead, Td, Th } from "@/components/ui/table";

/** Admin only: staff / teacher accounts. */
export default function UsersPage() {
  const { user: me } = useAuth();
  const [users, setUsers] = useState<User[]>([]);
  const [teachers, setTeachers] = useState<Teacher[]>([]);
  const [editing, setEditing] = useState<User | "new" | null>(null);
  const [resetting, setResetting] = useState<User | null>(null);
  const load = useCallback(async () => {
    const [u, t] = await Promise.all([api<User[]>("/api/users"), api<Teacher[]>("/api/teachers")]);
    setUsers(u);
    setTeachers(t);
  }, []);
  useEffect(() => { void load(); }, [load]);
  const done = () => { setEditing(null); setResetting(null); void load(); };
  const teacherName = (id: number | null) => teachers.find((t) => t.id === id)?.name;

  return (
    <div className="space-y-4">
      <div className="flex items-center">
        <h1 className="mr-auto text-2xl font-bold">บัญชีผู้ใช้</h1>
        <Button onClick={() => setEditing("new")}><Plus className="h-4 w-4" />เพิ่มบัญชี</Button>
      </div>
      <Card>
        <CardContent className="p-0">
          <Table>
            <THead><tr><Th>ชื่อผู้ใช้</Th><Th>ชื่อที่แสดง</Th><Th>สิทธิ์</Th><Th>ผูกกับครู</Th><Th>สถานะ</Th><Th></Th></tr></THead>
            <TBody>
              {users.map((u) => (
                <tr key={u.id} className={u.is_active ? "" : "opacity-60"}>
                  <Td className="font-mono">{u.username}{u.id === me?.id && <Badge className="ml-2">คุณ</Badge>}</Td>
                  <Td>{u.display_name}</Td>
                  <Td>{ROLE_LABEL[u.role]}</Td>
                  <Td>{u.role === "teacher" ? teacherName(u.teacher_id) ?? <span className="text-destructive">ยังไม่ผูก</span> : "-"}</Td>
                  <Td>{u.is_active ? <Badge variant="success">ใช้งาน</Badge> : <Badge variant="muted">ปิดใช้งาน</Badge>}</Td>
                  <Td className="whitespace-nowrap text-right">
                    <Button size="sm" variant="ghost" onClick={() => setResetting(u)}><KeyRound className="h-4 w-4" />ตั้งรหัสใหม่</Button>
                    <Button size="sm" variant="ghost" onClick={() => setEditing(u)}><Pencil className="h-4 w-4" />แก้ไข</Button>
                  </Td>
                </tr>
              ))}
            </TBody>
          </Table>
        </CardContent>
      </Card>
      <div className="text-sm text-muted-foreground">
        <p><b>เจ้าของ / ผู้ดูแล</b>: ทุกอย่าง รวมถึงรายงานรายได้ ค่าสอน และบัญชีผู้ใช้</p>
        <p><b>เจ้าหน้าที่</b>: เช็คชื่อ นักเรียน คอร์ส ตารางเรียน (ไม่เห็นรายงานเงิน)</p>
        <p><b>ครู</b>: ดูตารางสอนของตัวเองอย่างเดียว</p>
      </div>
      {editing && <UserDialog user={editing === "new" ? null : editing} teachers={teachers} onClose={() => setEditing(null)} onSaved={done} />}
      {resetting && <ResetDialog user={resetting} onClose={() => setResetting(null)} onSaved={done} />}
    </div>
  );
}

function UserDialog({ user, teachers, onClose, onSaved }: { user: User | null; teachers: Teacher[]; onClose: () => void; onSaved: () => void }) {
  const [f, setF] = useState({
    username: user?.username ?? "", display_name: user?.display_name ?? "", password: "",
    role: (user?.role ?? "staff") as Role, teacher_id: String(user?.teacher_id ?? ""), is_active: user?.is_active ?? true,
  });
  const [error, setError] = useState("");
  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    const teacher_id = f.role === "teacher" && f.teacher_id ? Number(f.teacher_id) : null;
    try {
      if (user) {
        await api(`/api/users/${user.id}`, { method: "PATCH", json: { display_name: f.display_name, role: f.role, teacher_id, is_active: f.is_active } });
      } else {
        await api("/api/users", { method: "POST", json: { username: f.username, display_name: f.display_name, password: f.password, role: f.role, teacher_id } });
      }
      onSaved();
    } catch (err) {
      setError((err as Error).message);
    }
  }
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader><DialogTitle>{user ? `แก้ไขบัญชี ${user.username}` : "เพิ่มบัญชี"}</DialogTitle></DialogHeader>
        <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2">
          <Field label="ชื่อผู้ใช้ (ใช้ล็อกอิน)"><Input required disabled={!!user} value={f.username} onChange={(e) => setF({ ...f, username: e.target.value })} /></Field>
          <Field label="ชื่อที่แสดง"><Input required value={f.display_name} onChange={(e) => setF({ ...f, display_name: e.target.value })} /></Field>
          {!user && <Field label="รหัสผ่าน (อย่างน้อย 6 ตัว)"><Input required type="password" minLength={6} value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} autoComplete="new-password" /></Field>}
          <Field label="สิทธิ์">
            <Select value={f.role} onChange={(e) => setF({ ...f, role: e.target.value as Role })}>
              {(Object.keys(ROLE_LABEL) as Role[]).map((r) => <option key={r} value={r}>{ROLE_LABEL[r]}</option>)}
            </Select>
          </Field>
          {f.role === "teacher" && (
            <Field label="ผูกกับครู *">
              <Select required value={f.teacher_id} onChange={(e) => setF({ ...f, teacher_id: e.target.value })}>
                <option value="">- เลือกครู -</option>
                {teachers.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
              </Select>
            </Field>
          )}
          {user && (
            <label className="flex items-center gap-2 text-sm sm:col-span-2">
              <input type="checkbox" checked={f.is_active} onChange={(e) => setF({ ...f, is_active: e.target.checked })} />เปิดใช้งาน
            </label>
          )}
          {error && <p className="text-sm text-destructive sm:col-span-2">{error}</p>}
          <div className="flex justify-end gap-2 sm:col-span-2">
            <Button type="button" variant="outline" onClick={onClose}>ยกเลิก</Button>
            <Button type="submit">บันทึก</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function ResetDialog({ user, onClose, onSaved }: { user: User; onClose: () => void; onSaved: () => void }) {
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    try {
      await api(`/api/users/${user.id}`, { method: "PATCH", json: { password } });
      onSaved();
    } catch (err) {
      setError((err as Error).message);
    }
  }
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>ตั้งรหัสผ่านใหม่ · {user.username}</DialogTitle>
          <DialogDescription>แจ้งรหัสใหม่ให้เจ้าของบัญชีโดยตรง</DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="space-y-3">
          <Field label="รหัสผ่านใหม่ (อย่างน้อย 6 ตัว)"><Input required type="password" minLength={6} value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" /></Field>
          {error && <p className="text-sm text-destructive">{error}</p>}
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={onClose}>ยกเลิก</Button>
            <Button type="submit">บันทึก</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
