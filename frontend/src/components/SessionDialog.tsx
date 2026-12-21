import { useEffect, useState, type FormEvent } from "react";
import { api, ROSTER_LABEL, type ClassSession, type Room, type SessionRoster, type Teacher } from "@/lib/api";
import { fmtThaiDate, fmtTime } from "@/lib/time";
import { Button } from "@/components/ui/button";
import { Field, Input, Select } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";

/** Edit one session (change teacher / room / time, cancel) and see its roster. */
export function SessionDialog({ session, teachers, rooms, onClose, onSaved }: {
  session: ClassSession; teachers: Teacher[]; rooms: Room[]; onClose: () => void; onSaved: () => void;
}) {
  const [f, setF] = useState({
    teacher_id: String(session.teacher_id), room_id: String(session.room_id ?? ""), session_date: session.session_date,
    start_time: session.start_time, end_time: session.end_time, note: session.note ?? "",
  });
  const [roster, setRoster] = useState<SessionRoster | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { api<SessionRoster>(`/api/schedule/sessions/${session.id}/roster`).then(setRoster).catch(() => {}); }, [session.id]);

  async function save(extra: Record<string, unknown> = {}) {
    setError("");
    try {
      await api(`/api/schedule/sessions/${session.id}`, {
        method: "PATCH",
        json: { ...f, teacher_id: Number(f.teacher_id), room_id: f.room_id ? Number(f.room_id) : null, note: f.note || null, ...extra },
      });
      onSaved();
    } catch (e) {
      setError((e as Error).message);
    }
  }
  const submit = (e: FormEvent) => { e.preventDefault(); void save(); };
  const cancelled = session.status === "cancelled";

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle>{session.label} {cancelled && <Badge variant="danger">ยกเลิกแล้ว</Badge>}</DialogTitle>
          <DialogDescription>{fmtThaiDate(session.session_date)} · {session.start_time}–{session.end_time} · การแก้ไขมีผลกับคาบนี้คาบเดียว</DialogDescription>
        </DialogHeader>
        {session.conflicts.map((c) => <div key={c} className="mb-2 rounded bg-red-50 px-3 py-1.5 text-sm text-red-700">⚠ {c}</div>)}
        <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2">
          <Field label="ครูผู้สอน">
            <Select value={f.teacher_id} onChange={(e) => setF({ ...f, teacher_id: e.target.value })}>
              {teachers.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
            </Select>
          </Field>
          <Field label="Room">
            <Select value={f.room_id} onChange={(e) => setF({ ...f, room_id: e.target.value })}>
              <option value="">-</option>
              {rooms.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
            </Select>
          </Field>
          <Field label="Date"><Input type="date" value={f.session_date} onChange={(e) => setF({ ...f, session_date: e.target.value })} /></Field>
          <div className="grid grid-cols-2 gap-2">
            <Field label="Start"><Input type="time" value={f.start_time} onChange={(e) => setF({ ...f, start_time: e.target.value })} /></Field>
            <Field label="End"><Input type="time" value={f.end_time} onChange={(e) => setF({ ...f, end_time: e.target.value })} /></Field>
          </div>
          <Field label="Note" className="sm:col-span-2"><Input value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} placeholder="เช่น ครูหมวยลา โอมสอนแทน" /></Field>
          {error && <p className="text-sm text-destructive sm:col-span-2">{error}</p>}
          <div className="flex flex-wrap justify-between gap-2 sm:col-span-2">
            {cancelled ? (
              <Button type="button" variant="outline" onClick={() => save({ status: "normal" })}>Restore this session</Button>
            ) : (
              <Button type="button" variant="destructive" onClick={() => window.confirm("ยกเลิกคาบนี้?") && save({ status: "cancelled" })}>Cancel this session</Button>
            )}
            <div className="flex gap-2">
              <Button type="button" variant="outline" onClick={onClose}>Close</Button>
              <Button type="submit">Save</Button>
            </div>
          </div>
        </form>
        {roster && (
          <div className="mt-5 border-t border-border pt-3">
            <div className="mb-2 text-sm font-semibold">
              นักเรียน · ควรมา {roster.expected_count} · มาแล้ว {roster.present_count}{roster.missing_count > 0 && ` · ไม่มา ${roster.missing_count}`}
            </div>
            <RosterList roster={roster} onChanged={() => void api<SessionRoster>(`/api/schedule/sessions/${session.id}/roster`).then(setRoster)} />
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}

/** Students of one session. With onChanged, staff can mark who did not come as absent / on leave
 *  (a session where nobody was present is not paid to the teacher). */
export function RosterList({ roster, onChanged }: { roster: SessionRoster; onChanged?: () => void }) {
  const [busy, setBusy] = useState<number | null>(null);
  async function mark(studentId: number, status: "absent" | "leave") {
    setBusy(studentId);
    try {
      await api(`/api/schedule/sessions/${roster.session.id}/mark`, { method: "POST", json: { student_id: studentId, status } });
      onChanged?.();
    } catch (err) {
      window.alert((err as Error).message);
    } finally {
      setBusy(null);
    }
  }
  const canMark = onChanged && roster.session.status !== "cancelled";
  if (!roster.students.length) return <p className="text-sm text-muted-foreground">ยังไม่มีนักเรียนในคลาสนี้ (กำหนดคลาสให้แพ็กเกจที่หน้านักเรียน)</p>;
  return (
    <ul className="grid gap-1.5 sm:grid-cols-2">
      {roster.students.map((s) => {
        const st = ROSTER_LABEL[s.status];
        return (
          <li key={s.student_id} className={`flex items-center justify-between rounded-md px-3 py-1.5 text-sm ${s.status === "missing" ? "bg-red-50" : "bg-muted"}`}>
            <span><span className="font-semibold">{s.nickname}</span> <span className="text-xs text-muted-foreground">{s.student_code}</span>{!s.expected && <Badge variant="muted" className="ml-1">นอกคลาส</Badge>}</span>
            <span className="flex items-center gap-2 text-xs">
              {s.check_in_at && <span>{fmtTime(s.check_in_at)}{s.check_out_at && `–${fmtTime(s.check_out_at)}`}</span>}
              <Badge variant={st.variant}>{st.label}</Badge>
              {canMark && (s.status === "not_yet" || s.status === "missing") && (
                <span className="print-hide flex gap-1">
                  <Button size="sm" variant="outline" className="h-6 px-2 text-xs" disabled={busy === s.student_id} onClick={() => void mark(s.student_id, "absent")}>Absent</Button>
                  <Button size="sm" variant="outline" className="h-6 px-2 text-xs" disabled={busy === s.student_id} onClick={() => void mark(s.student_id, "leave")}>Leave</Button>
                </span>
              )}
            </span>
          </li>
        );
      })}
    </ul>
  );
}
