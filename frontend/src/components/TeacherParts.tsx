import { Plus, X } from "lucide-react";
import type { Attendance, Teacher } from "@/lib/api";
import { toLocalInput } from "@/lib/time";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/input";

/** One teacher's part of a check-in, as typed: teacher id and "HH:MM" times ("" = not filled in). */
export interface PartRow { teacher: string; from: string; to: string }

/** The rows of a saved check-in's teacher parts (Bangkok times). */
export function partRowsOf(rec: Pick<Attendance, "teachers">): PartRow[] {
  return (rec.teachers ?? []).map((t) => ({ teacher: String(t.teacher_id), from: toLocalInput(t.start_at).slice(11, 16), to: toLocalInput(t.end_at).slice(11, 16) }));
}

/** API body for the parts on `day` (YYYY-MM-DD); null + message when a row is incomplete. Exported for tests. */
export function partsBody(day: string, rows: PartRow[]): { parts: { teacher_id: number; start_at: string; end_at: string }[] } | { error: string } {
  if (!rows.length) return { error: "เพิ่มครูอย่างน้อย 1 คน หรือเอาติ๊ก Multiple teachers ออก" };
  for (const r of rows) {
    if (!r.teacher || !r.from || !r.to) return { error: "ครูแต่ละคนต้องเลือกชื่อ และใส่เวลาเริ่ม–จบ" };
    if (r.to <= r.from) return { error: "ช่วงเวลาของครู: เวลาจบต้องหลังเวลาเริ่ม" };
  }
  return { parts: rows.map((r) => ({ teacher_id: Number(r.teacher), start_at: `${day}T${r.from}:00`, end_at: `${day}T${r.to}:00` })) };
}

/** "Multiple teachers" tick: off = one teacher picker (default ไม่ระบุ), on = a row per teacher with the time they taught. */
export function TeacherPicker({ teachers, multi, onMulti, teacher, onTeacher, rows, onRows, from, to }: {
  teachers: Teacher[]; multi: boolean; onMulti: (v: boolean) => void; teacher: string; onTeacher: (v: string) => void;
  rows: PartRow[]; onRows: (r: PartRow[]) => void; from: string; to: string;
}) {
  function toggle(on: boolean) {
    onMulti(on);
    if (on && !rows.length) onRows([{ teacher, from, to: "" }, { teacher: "", from: "", to }]);
  }
  const set = (i: number, patch: Partial<PartRow>) => onRows(rows.map((r, j) => (j === i ? { ...r, ...patch } : r)));
  return (
    <div className="space-y-1.5">
      <label className="flex items-center gap-1.5 text-sm font-medium">
        <input type="checkbox" checked={multi} onChange={(e) => toggle(e.target.checked)} />Multiple teachers (หลายครู)
      </label>
      {!multi ? (
        <Select value={teacher} onChange={(e) => onTeacher(e.target.value)} aria-label="Teacher">
          <option value="">— ไม่ระบุ (School · ไม่มีค่าสอน) —</option>
          {teachers.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
        </Select>
      ) : (
        <div className="space-y-1.5 rounded-md border border-border p-2">
          {rows.map((r, i) => (
            <div key={i} className="flex flex-wrap items-center gap-1.5">
              <Select className="min-w-32 flex-1" value={r.teacher} onChange={(e) => set(i, { teacher: e.target.value })} aria-label={`Teacher ${i + 1}`}>
                <option value="">— เลือกครู —</option>
                {teachers.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
              </Select>
              <Input type="time" className="w-28" value={r.from} onChange={(e) => set(i, { from: e.target.value })} aria-label={`Teacher ${i + 1} from`} />
              <span>–</span>
              <Input type="time" className="w-28" value={r.to} onChange={(e) => set(i, { to: e.target.value })} aria-label={`Teacher ${i + 1} to`} />
              <Button type="button" size="icon" variant="ghost" onClick={() => onRows(rows.filter((_, j) => j !== i))} aria-label="Remove teacher"><X className="h-4 w-4" /></Button>
            </div>
          ))}
          <Button type="button" size="sm" variant="outline" onClick={() => onRows([...rows, { teacher: "", from: rows.at(-1)?.to ?? "", to: "" }])}>
            <Plus className="h-4 w-4" />Add teacher
          </Button>
          <p className="text-xs text-muted-foreground">
            เวลาของครูแต่ละคนต้องอยู่ในเวลาเข้า–ออก และห้ามซ้อนกัน (เว้นช่วงพักได้) · ค่าสอน: ครูรายชั่วโมงได้ตามเวลาของตัวเอง ครูรายครั้งได้เต็ม 1 ครั้ง ·
            ช่วงที่ไม่มีครู ไม่มีค่าสอน · โควตาคอร์สยังตัดตามเวลาเข้า–ออกทั้งหมด
          </p>
        </div>
      )}
    </div>
  );
}
