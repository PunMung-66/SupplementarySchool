import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Html5Qrcode } from "html5-qrcode";
import { Camera, CameraOff, LogIn, RefreshCw, Search } from "lucide-react";
import { cameraName, isBackCamera, listCameras, streamCameraId, type CameraInfo } from "@/lib/camera";
import { Select } from "@/components/ui/input";
import { api, type Attendance, type ScanResult, type Student } from "@/lib/api";
import { useTeachers } from "@/lib/useTeachers";
import { notifyAttendanceChanged } from "@/lib/unassigned";
import { CourseAssign } from "@/components/CourseAssign";
import { fmtTime, hoursLabel } from "@/lib/time";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { StudentAvatar } from "@/components/StudentAvatar";
import { PackageBadge } from "@/components/PackageBadge";
import { cn } from "@/lib/utils";

type Shown = { ok: true; result: ScanResult } | { ok: false; message: string };

const ACTION_STYLE: Record<ScanResult["action"], { title: string; cls: string }> = {
  check_in: { title: "Checked in · เข้าเรียน", cls: "bg-emerald-500" },
  check_out: { title: "Checked out · เลิกเรียน", cls: "bg-blue-600" },
  duplicate: { title: "Already scanned · สแกนซ้ำ", cls: "bg-slate-500" },
  already_checked_out: { title: "Already checked out", cls: "bg-amber-500" },
};

function beep(ok: boolean) {
  try {
    const ctx = new AudioContext();
    const osc = ctx.createOscillator();
    osc.frequency.value = ok ? 880 : 220;
    osc.connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + (ok ? 0.12 : 0.35));
  } catch { /* ignore */ }
}

export default function ScanPage() {
  const [shown, setShown] = useState<Shown | null>(null);
  const [cameraOn, setCameraOn] = useState(false);
  const [cameraError, setCameraError] = useState("");
  // mirror the preview like a mirror (move left -> moves left on screen); only the picture is flipped, QR decoding uses the real frame
  const [mirror, setMirror] = useState(() => localStorage.getItem("km:scan-mirror") !== "0");
  useEffect(() => { localStorage.setItem("km:scan-mirror", mirror ? "1" : "0"); }, [mirror]);
  // which camera scans (front / back on a tablet, or another webcam): remembered on this device
  const [cameras, setCameras] = useState<CameraInfo[]>([]);
  const [camId, setCamId] = useState(() => localStorage.getItem("km:scan-camera") ?? "");
  const scannerRef = useRef<Html5Qrcode | null>(null);
  const lastRef = useRef<{ token: string; at: number }>({ token: "", at: 0 });
  const busyRef = useRef(false);
  const hideTimer = useRef<number | undefined>(undefined);

  const send = useCallback(async (body: { qr_token: string } | { student_id: number }) => {
    if (busyRef.current) return;
    busyRef.current = true;
    try {
      const result = await api<ScanResult>("/api/scan", { method: "POST", json: body });
      setShown({ ok: true, result });
      beep(result.action === "check_in" || result.action === "check_out");
      notifyAttendanceChanged();
    } catch (e) {
      setShown({ ok: false, message: (e as Error).message });
      beep(false);
    } finally {
      busyRef.current = false;
      window.clearTimeout(hideTimer.current);
      hideTimer.current = window.setTimeout(() => setShown((cur) => (cur?.ok && cur.result.attendance.unassigned ? cur : null)), 12000);
    }
  }, []);
  // the course / pay-per-visit / teacher was changed on the result card: show it and keep the card a little longer
  const updated = useCallback((rec: Attendance) => {
    setShown((cur) => (cur?.ok ? { ok: true, result: { ...cur.result, attendance: rec } } : cur));
    window.clearTimeout(hideTimer.current);
    hideTimer.current = window.setTimeout(() => setShown((cur) => (cur?.ok && cur.result.attendance.unassigned ? cur : null)), 12000);
  }, []);

  const submit = useCallback((token: string) => {
    token = token.trim();
    const now = Date.now();
    // the camera fires many times per second for the same code: ignore for 4s client-side
    if (!token || (lastRef.current.token === token && now - lastRef.current.at < 4000)) return;
    lastRef.current = { token, at: now };
    void send({ qr_token: token });
  }, [send]);

  const startCamera = useCallback(async (id?: string) => {
    setCameraError("");
    const want = id ?? localStorage.getItem("km:scan-camera") ?? "";
    try {
      const old = scannerRef.current;
      if (old?.isScanning) await old.stop().catch(() => {});
      const scanner = new Html5Qrcode("qr-reader", { verbose: false });
      scannerRef.current = scanner;
      const config = { fps: 10, qrbox: { width: 260, height: 260 } };
      try {
        await scanner.start(want || { facingMode: "user" }, config, (text) => submit(text), () => {});
      } catch (e) {
        if (!want) throw e;
        await scanner.start({ facingMode: "user" }, config, (text) => submit(text), () => {});  // the saved camera is gone
      }
      setCameraOn(true);
      const video = document.querySelector<HTMLVideoElement>("#qr-reader video");
      const now = streamCameraId(video?.srcObject as MediaStream | null) ?? want;
      const list = await listCameras().catch(() => []);
      setCameras(list);
      setCamId(now);
      if (id !== undefined) {
        // switched camera: front camera mirrored, back camera not (the Mirror box can still change it)
        const cam = list.find((c) => c.id === now);
        if (cam) setMirror(!isBackCamera(cam.label));
        localStorage.setItem("km:scan-camera", now);
      }
    } catch (e) {
      setCameraError(`Camera error: ${(e as Error)?.message ?? e} (ต้องเปิดผ่าน https หรือ localhost)`);
      setCameraOn(false);
    }
  }, [submit]);

  const stopCamera = useCallback(async () => {
    const s = scannerRef.current;
    scannerRef.current = null;
    if (s?.isScanning) await s.stop().catch(() => {});
    setCameraOn(false);
  }, []);

  useEffect(() => () => { void stopCamera(); }, [stopCamera]);
  // cameras already allowed on this device: offer the picker before the camera is started
  useEffect(() => { listCameras().then((l) => { if (l.length > 1) setCameras(l); }).catch(() => {}); }, []);


  return (
    <div className="grid gap-4 xl:grid-cols-[1fr_1.1fr]">
      <div className="space-y-3">
        <div className="relative overflow-hidden rounded-xl border border-border bg-black">
          <div id="qr-reader" className={cn("aspect-[4/3] w-full [&_video]:!h-full [&_video]:!w-full [&_video]:object-cover", mirror && "[&_video]:-scale-x-100")} />
          {!cameraOn && (
            <div className="absolute inset-0 flex items-center justify-center text-slate-400">
              Camera off
            </div>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          {cameraOn ? (
            <Button variant="outline" onClick={stopCamera}><CameraOff className="h-4 w-4" />Stop camera</Button>
          ) : (
            <Button onClick={() => void startCamera()}><Camera className="h-4 w-4" />Start camera</Button>
          )}
          {cameras.length > 1 && (
            <>
              <Select aria-label="Camera" className="w-auto max-w-56" value={camId} onChange={(e) => void startCamera(e.target.value)}>
                {cameras.map((c) => <option key={c.id} value={c.id}>{cameraName(c)}</option>)}
              </Select>
              <Button variant="outline" title="สลับกล้อง (หน้า ↔ หลัง)"
                onClick={() => void startCamera(cameras[(cameras.findIndex((c) => c.id === camId) + 1) % cameras.length].id)}>
                <RefreshCw className="h-4 w-4" />Switch camera
              </Button>
            </>
          )}
          <label className="flex items-center gap-1.5 text-sm text-muted-foreground" title="กลับซ้ายขวาเหมือนส่องกระจก (สแกน QR ได้เหมือนเดิม)">
            <input type="checkbox" checked={mirror} onChange={(e) => setMirror(e.target.checked)} />Mirror
          </label>
        </div>
        {cameraError && <p className="text-sm text-destructive">{cameraError}</p>}
        <StudentCheckin onPick={(id) => void send({ student_id: id })} />
      </div>

      <ResultPanel shown={shown} onUpdated={updated} onClose={() => setShown(null)} />
    </div>
  );
}

function ResultPanel({ shown, onUpdated, onClose }: { shown: Shown | null; onUpdated: (rec: Attendance) => void; onClose: () => void }) {
  const teachers = useTeachers();
  if (!shown) {
    return (
      <div className="flex min-h-[420px] items-center justify-center rounded-xl border-2 border-dashed border-border p-6 text-center text-2xl text-muted-foreground">
        แสดงบัตรนักเรียนที่กล้อง หรือค้นหาด้วยรหัสนักเรียน
      </div>
    );
  }
  if (!shown.ok) {
    return (
      <div className="flex min-h-[420px] flex-col items-center justify-center gap-3 rounded-xl bg-red-600 p-6 text-center text-white">
        <div className="text-5xl">✕</div>
        <div className="text-3xl font-bold">{shown.message}</div>
      </div>
    );
  }
  const { result } = shown;
  const st = ACTION_STYLE[result.action];
  const a = result.attendance;
  return (
    <div className="overflow-hidden rounded-xl border border-border bg-card shadow">
      <div className={cn("px-6 py-4 text-center text-3xl font-bold text-white", st.cls)}>{st.title}</div>
      <div className="flex flex-col items-center gap-4 p-6 sm:flex-row sm:items-start">
        <StudentAvatar url={result.student.photo_url} className="h-56 w-44 shrink-0" />
        <div className="space-y-2 text-center sm:text-left">
          <div className="text-5xl font-bold">{result.student.nickname}</div>
          <div className="text-xl">{result.student.first_name} {result.student.last_name}</div>
          <div className="text-primary">{result.student.student_code}</div>
          <div className="pt-2 text-lg">{result.message}</div>
          {result.quota && a.enrollment_id === result.quota.id && (
            <div className="flex flex-wrap items-center gap-2 pt-1">
              <span className="text-sm">{result.quota.course_name}</span>
              <PackageBadge status={result.quota.status} remaining={result.quota.remaining} unit={result.quota.quota_unit} />
            </div>
          )}
          {a.status === "present" && (
            <div className={cn("space-y-1 rounded-lg border p-2", a.unassigned ? "border-amber-400 bg-amber-50 dark:bg-amber-950/30" : "border-border")}>
              <div className="text-xs font-medium text-muted-foreground">
                {a.unassigned ? "⚠ ยังไม่ระบุคอร์ส — เลือกตอนนี้ หรือไปเลือกทีหลังที่ Dashboard ก็ได้" : "Course / teacher (แก้ได้)"}
              </div>
              <CourseAssign rec={a} options={result.options} teachers={teachers} onSaved={onUpdated} />
              {a.unassigned && <button type="button" className="text-xs text-muted-foreground underline" onClick={onClose}>เลือกทีหลัง</button>}
            </div>
          )}
          {result.warnings.filter((w) => !(w.startsWith("ยังไม่ระบุคอร์ส") && !a.unassigned)).map((w) => (
            <div key={w} className={w.includes("ยังไม่ได้ชำระ")
              ? "rounded-md bg-red-100 px-3 py-1.5 text-sm font-bold text-red-800"
              : "rounded-md bg-amber-100 px-3 py-1.5 text-sm font-medium text-amber-900"}>⚠ {w}</div>
          ))}
          <div className="grid grid-cols-3 gap-3 pt-2 text-center">
            <Stat label="In" value={fmtTime(a.check_in_at)} />
            <Stat label="Out" value={fmtTime(a.check_out_at)} />
            <Stat label="Hours" value={hoursLabel(a.billable_hours)} />
          </div>
        </div>
      </div>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg bg-muted px-3 py-2">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="text-xl font-semibold">{value}</div>
    </div>
  );
}

/** Check in / out without a card: type the student code (e.g. KM-0001) or a name, pick, press the button. */
function StudentCheckin({ onPick }: { onPick: (studentId: number) => void }) {
  const [q, setQ] = useState("");
  const [list, setList] = useState<Student[]>([]);
  const [picked, setPicked] = useState<Student | null>(null);
  const [active, setActive] = useState(0);
  useEffect(() => {
    if (!q.trim() || picked) { setList([]); return; }
    const t = window.setTimeout(() => {
      api<Student[]>(`/api/students?${new URLSearchParams({ q: q.trim(), status: "active" })}`)
        .then((xs) => { setList(xs.slice(0, 8)); setActive(0); }).catch(() => setList([]));
    }, 200);
    return () => window.clearTimeout(t);
  }, [q, picked]);

  function choose(s: Student) {
    setPicked(s);
    setQ(`${s.student_code} · ${s.nickname}`);
    setList([]);
  }
  function go(e: FormEvent) {
    e.preventDefault();
    const s = picked ?? (list.length ? list[active] : null);
    if (!s) return;
    onPick(s.id);
    setPicked(null);
    setQ("");
  }
  return (
    <form onSubmit={go} className="space-y-1.5 rounded-xl border border-border bg-card p-3">
      <div className="text-sm font-medium">Check in by student ID / name</div>
      <div className="relative flex gap-2">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input value={q} onChange={(e) => { setQ(e.target.value); setPicked(null); }} className="pl-8"
            placeholder="KM-0001 หรือชื่อเล่น" aria-label="Student ID or name" autoComplete="off"
            onKeyDown={(e) => {
              if (e.key === "ArrowDown") { e.preventDefault(); setActive((a) => Math.min(a + 1, list.length - 1)); }
              if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)); }
            }} />
          {list.length > 0 && (
            <ul className="absolute left-0 top-10 z-20 min-w-80 overflow-hidden whitespace-nowrap rounded-md border border-border bg-card shadow-lg" role="listbox">
              {list.map((s, i) => (
                <li key={s.id} role="option" aria-selected={i === active}>
                  <button type="button" onMouseDown={(e) => { e.preventDefault(); choose(s); }}
                    className={cn("flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-muted", i === active && "bg-muted")}>
                    <span className="font-mono text-xs text-muted-foreground">{s.student_code}</span>
                    <span className="font-semibold">{s.nickname}</span>
                    <span className="text-muted-foreground">{s.first_name} {s.last_name}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
        <Button type="submit" disabled={!picked && !list.length}><LogIn className="h-4 w-4" />Check in / out</Button>
      </div>
      <p className="text-xs text-muted-foreground">กดครั้งแรก = เข้าเรียน, กดอีกครั้งตอนเลิก = เลิกเรียน (เหมือนสแกนบัตร)</p>
    </form>
  );
}
