import { useCallback, useEffect, useMemo, useState } from "react";
import { ChevronDown, ChevronRight, FileSpreadsheet, RefreshCw, Trash2 } from "lucide-react";
import {
  api, baht, purgeConfirmText, type CleanupCourse, type CleanupState, type CoursePurge, type PurgeResult,
} from "@/lib/api";
import { fmtDateTime, fmtThaiDate } from "@/lib/time";
import { useFeedback } from "@/components/feedback";
import { TypeToConfirmDialog } from "@/components/TypeToConfirm";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Table, TBody, THead, Td, Th } from "@/components/ui/table";
import { cn } from "@/lib/utils";

const STATE: Record<CleanupState, { label: string; variant: "success" | "warning" | "danger" | "muted" }> = {
  done: { label: "จบ · จ่ายครบ", variant: "success" },
  studying: { label: "ยังเรียนอยู่", variant: "warning" },
  owing: { label: "ค้างจ่าย", variant: "danger" },
  open: { label: "ยังไม่สแกนออก", variant: "warning" },
};

type Tab = "ready" | "blocked" | "history";

/** Admin only: delete finished, fully paid courses for real (after a backup and an Excel copy). */
export default function CleanupPage() {
  const { toast } = useFeedback();
  const [courses, setCourses] = useState<CleanupCourse[]>([]);
  const [history, setHistory] = useState<CoursePurge[]>([]);
  const [tab, setTab] = useState<Tab>("ready");
  const [picked, setPicked] = useState<Set<number>>(new Set());
  const [open, setOpen] = useState<Set<number>>(new Set());
  const [asking, setAsking] = useState(false);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [c, h] = await Promise.all([api<CleanupCourse[]>("/api/cleanup/courses"), api<CoursePurge[]>("/api/cleanup/history")]);
      setCourses(c);
      setHistory(h);
      setPicked((p) => new Set([...p].filter((id) => c.some((x) => x.course_id === id && x.purgeable))));
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => { void load(); }, [load]);

  const ready = courses.filter((c) => c.purgeable);
  const blocked = courses.filter((c) => !c.purgeable);
  const shown = tab === "ready" ? ready : blocked;
  const chosen = useMemo(() => courses.filter((c) => picked.has(c.course_id)), [courses, picked]);
  const sum = (k: "students" | "enrollments" | "checkins" | "payments" | "cash" | "classes") =>
    chosen.reduce((s, c) => s + c[k], 0);
  const ids = chosen.map((c) => c.course_id).join(",");

  const toggle = (set: Set<number>, id: number) => { const n = new Set(set); if (n.has(id)) n.delete(id); else n.add(id); return n; };
  const allPicked = ready.length > 0 && ready.every((c) => picked.has(c.course_id));

  async function purge() {
    const r = await api<PurgeResult>("/api/cleanup/purge", {
      method: "POST", json: { course_ids: chosen.map((c) => c.course_id), confirm: purgeConfirmText(chosen.map((c) => c.name)) },
    });
    setAsking(false);
    setPicked(new Set());
    toast(r.message);
    await load();
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="mr-auto text-2xl font-bold">Clean up</h1>
        <Button variant="outline" onClick={() => void load()} disabled={loading}><RefreshCw className={cn("h-4 w-4", loading && "animate-spin")} />Refresh</Button>
      </div>

      <Card>
        <CardContent className="space-y-1 p-4 text-sm text-muted-foreground">
          <p>ลบคอร์สที่<b className="text-foreground">นักเรียนทุกคนเรียนจบและจ่ายครบแล้ว</b>ออกจากระบบจริง พร้อมเช็คชื่อ การจ่ายเงิน การคืนเงิน และคาบในตารางเรียนของคอร์สนั้น · ตัวนักเรียนไม่ถูกลบ</p>
          <p>ก่อนลบ ระบบจะสำรองฐานข้อมูลและบันทึกไฟล์ Excel ของข้อมูลที่ลบไว้ในโฟลเดอร์ backups ทุกครั้ง · รายงานเงินและค่าสอนของเดือนเก่ายังรวมยอดเดิม แต่จะไม่เห็นรายการทีละครั้งของคอร์สนั้นแล้ว</p>
          <p>“จบ” = End course แล้ว, เรียนครบแล้ว หรือหมดอายุแล้ว · ถ้ายังมีคนเรียนอยู่หรือยังค้างจ่าย คอร์สนั้นยังลบไม่ได้</p>
        </CardContent>
      </Card>

      <div className="flex flex-wrap gap-2">
        {([["ready", `Ready to delete (${ready.length})`], ["blocked", `Not yet (${blocked.length})`], ["history", `History (${history.length})`]] as const).map(([k, label]) => (
          <Button key={k} size="sm" variant={tab === k ? "default" : "outline"} onClick={() => setTab(k)}>{label}</Button>
        ))}
      </div>

      {tab === "history" ? (
        <Card>
          <CardContent className="p-0">
            <Table>
              <THead><tr><Th>Deleted</Th><Th>Course</Th><Th className="text-right">Students</Th><Th className="text-right">Check-ins</Th><Th className="text-right">Cash (฿)</Th><Th className="text-right">Earned (฿)</Th><Th>Dates</Th><Th>By</Th><Th>Backup</Th></tr></THead>
              <TBody>
                {history.length === 0 && <tr><Td colSpan={9} className="py-8 text-center text-muted-foreground">ยังไม่เคยลบคอร์ส</Td></tr>}
                {history.map((h) => (
                  <tr key={h.id}>
                    <Td className="whitespace-nowrap">{fmtDateTime(h.purged_at)}</Td>
                    <Td className="font-medium">{h.course_name}</Td>
                    <Td className="text-right">{h.students}</Td>
                    <Td className="text-right">{h.checkins}</Td>
                    <Td className="text-right">{baht(h.cash)}</Td>
                    <Td className="text-right">{baht(h.earned)}</Td>
                    <Td className="whitespace-nowrap">{h.first_date ? `${fmtThaiDate(h.first_date)} – ${fmtThaiDate(h.last_date)}` : "-"}</Td>
                    <Td>{h.purged_by_name ?? "-"}</Td>
                    <Td className="font-mono text-xs">{h.backup_file ?? "-"}<br />{h.excel_file ?? ""}</Td>
                  </tr>
                ))}
              </TBody>
            </Table>
          </CardContent>
        </Card>
      ) : (
        <Card>
          <CardContent className="p-0">
            <Table>
              <THead>
                <tr>
                  {tab === "ready" && (
                    <Th className="w-8">
                      <input type="checkbox" aria-label="Select all" checked={allPicked}
                        onChange={() => setPicked(allPicked ? new Set() : new Set(ready.map((c) => c.course_id)))} />
                    </Th>
                  )}
                  <Th>Course</Th><Th className="text-right">Finished / students</Th><Th className="text-right">Check-ins</Th>
                  <Th className="text-right">Payments</Th><Th className="text-right">Cash (฿)</Th><Th>Dates</Th><Th>Status</Th>
                </tr>
              </THead>
              <TBody>
                {shown.length === 0 && (
                  <tr><Td colSpan={8} className="py-8 text-center text-muted-foreground">
                    {loading ? "Loading…" : tab === "ready" ? "ยังไม่มีคอร์สที่ลบได้" : "ไม่มีคอร์สที่ยังติดอยู่"}
                  </Td></tr>
                )}
                {shown.map((c) => {
                  const expanded = open.has(c.course_id);
                  return [
                    <tr key={c.course_id} className={cn(picked.has(c.course_id) && "bg-primary/5")}>
                      {tab === "ready" && (
                        <Td><input type="checkbox" aria-label={`Select ${c.name}`} checked={picked.has(c.course_id)}
                          onChange={() => setPicked((p) => toggle(p, c.course_id))} /></Td>
                      )}
                      <Td className="min-w-56">
                        <button type="button" className="flex items-center gap-1 text-left font-medium hover:underline"
                          onClick={() => setOpen((o) => toggle(o, c.course_id))}>
                          {expanded ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}{c.name}
                        </button>
                        {c.is_archived && <Badge variant="muted" className="ml-5">ซ่อนอยู่</Badge>}
                      </Td>
                      <Td className="text-right">{c.done_students} / {c.students}</Td>
                      <Td className="text-right">{c.checkins}</Td>
                      <Td className="text-right">{c.payments}</Td>
                      <Td className="text-right">{baht(c.cash)}</Td>
                      <Td className="whitespace-nowrap">{c.first_date ? `${fmtThaiDate(c.first_date)} – ${fmtThaiDate(c.last_date)}` : "-"}</Td>
                      <Td>
                        {c.purgeable
                          ? <Badge variant="success">ลบได้</Badge>
                          : <Badge variant="warning">{c.blocking_students > 0 ? `ยังติด ${c.blocking_students} คน` : "ยังลบไม่ได้"}</Badge>}
                      </Td>
                    </tr>,
                    expanded && (
                      <tr key={`${c.course_id}-d`} className="bg-muted/30">
                        <Td colSpan={8} className="space-y-1 py-2 pl-10">
                          {c.blockers.map((b) => <p key={b} className="text-sm text-destructive">{b}</p>)}
                          {c.rows.length === 0 && <p className="text-sm text-muted-foreground">ไม่มีนักเรียนในคอร์สนี้</p>}
                          {c.rows.map((r) => (
                            <div key={r.enrollment_id} className="flex flex-wrap items-center gap-2 text-sm">
                              <Badge variant={STATE[r.state].variant}>{STATE[r.state].label}</Badge>
                              <span className="font-medium">{r.nickname}</span>
                              <span className="text-muted-foreground">{r.student_code}</span>
                              <span>{r.reason}</span>
                            </div>
                          ))}
                          {c.classes > 0 && <p className="text-xs text-muted-foreground">มีคาบในตารางเรียน {c.classes} คาบ (จะถูกลบไปด้วย)</p>}
                        </Td>
                      </tr>
                    ),
                  ];
                })}
              </TBody>
            </Table>
          </CardContent>
        </Card>
      )}

      {tab === "ready" && chosen.length > 0 && (
        <div className="sticky bottom-3 flex flex-wrap items-center gap-2 rounded-xl border bg-background p-3 shadow-lg">
          <span className="mr-auto text-sm">เลือก <b>{chosen.length}</b> คอร์ส · นักเรียน {sum("students")} คน · เช็คชื่อ {sum("checkins")} ครั้ง</span>
          <Button variant="outline" asChild>
            <a href={`/api/cleanup/export.xlsx?ids=${ids}`}><FileSpreadsheet className="h-4 w-4" />Download Excel</a>
          </Button>
          <Button variant="destructive" onClick={() => setAsking(true)}><Trash2 className="h-4 w-4" />Delete selected</Button>
        </div>
      )}

      {asking && (
        <TypeToConfirmDialog
          title={chosen.length === 1 ? `Delete course "${chosen[0].name}"` : `Delete ${chosen.length} courses`}
          name={purgeConfirmText(chosen.map((c) => c.name))}
          confirmLabel="Delete for good"
          onClose={() => setAsking(false)}
          onConfirm={purge}
          body={<>
            <p>จะลบข้อมูลต่อไปนี้ออกจากระบบ:</p>
            <ul className="list-disc pl-5">
              <li>คอร์ส {chosen.length} คอร์ส{chosen.length > 1 && `: ${chosen.map((c) => c.name).join(", ")}`}</li>
              <li>แพ็กเกจของนักเรียน {sum("enrollments")} รายการ (นักเรียน {sum("students")} คน ตัวนักเรียนไม่ถูกลบ)</li>
              <li>เช็คชื่อ {sum("checkins")} ครั้ง · รายการจ่ายเงิน {sum("payments")} รายการ (สุทธิ {baht(sum("cash"))} บาท)</li>
              {sum("classes") > 0 && <li>คาบในตารางเรียน {sum("classes")} คาบ</li>}
            </ul>
            <p>ระบบจะสำรองฐานข้อมูลและไฟล์ Excel ไว้ในโฟลเดอร์ backups ก่อนลบ · ยอดในรายงานเดือนเก่ายังเท่าเดิม</p>
            <p className="font-medium text-destructive">ลบแล้วกู้คืนจากหน้าเว็บไม่ได้ (ต้องใช้ไฟล์สำรอง)</p>
          </>}
        />
      )}
    </div>
  );
}
