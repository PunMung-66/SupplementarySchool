import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Html5Qrcode } from "html5-qrcode";
import { Camera, CameraOff, Keyboard } from "lucide-react";
import { api, type ScanResult } from "@/lib/api";
import { fmtTime, hoursLabel } from "@/lib/time";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { StudentAvatar } from "@/components/StudentAvatar";
import { PackageBadge } from "@/components/PackageBadge";
import { cn } from "@/lib/utils";

type Shown = { ok: true; result: ScanResult } | { ok: false; message: string };

const ACTION_STYLE: Record<ScanResult["action"], { title: string; cls: string }> = {
  check_in: { title: "เข้าเรียน", cls: "bg-emerald-500" },
  check_out: { title: "เลิกเรียน", cls: "bg-blue-600" },
  duplicate: { title: "สแกนซ้ำ", cls: "bg-slate-500" },
  already_checked_out: { title: "สแกนออกแล้ว", cls: "bg-amber-500" },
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
  const [manual, setManual] = useState("");
  const scannerRef = useRef<Html5Qrcode | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const lastRef = useRef<{ token: string; at: number }>({ token: "", at: 0 });
  const busyRef = useRef(false);
  const hideTimer = useRef<number | undefined>(undefined);

  const submit = useCallback(async (token: string) => {
    token = token.trim();
    if (!token || busyRef.current) return;
    const now = Date.now();
    // the camera fires many times per second for the same code: ignore for 4s client-side
    if (lastRef.current.token === token && now - lastRef.current.at < 4000) return;
    lastRef.current = { token, at: now };
    busyRef.current = true;
    try {
      const result = await api<ScanResult>("/api/scan", { method: "POST", json: { qr_token: token } });
      setShown({ ok: true, result });
      beep(result.action === "check_in" || result.action === "check_out");
    } catch (e) {
      setShown({ ok: false, message: (e as Error).message });
      beep(false);
    } finally {
      busyRef.current = false;
      window.clearTimeout(hideTimer.current);
      hideTimer.current = window.setTimeout(() => setShown(null), 8000);
    }
  }, []);

  const startCamera = useCallback(async () => {
    setCameraError("");
    try {
      const scanner = new Html5Qrcode("qr-reader", { verbose: false });
      scannerRef.current = scanner;
      await scanner.start({ facingMode: "user" }, { fps: 10, qrbox: { width: 260, height: 260 } }, (text) => submit(text), () => {});
      setCameraOn(true);
    } catch (e) {
      setCameraError(`เปิดกล้องไม่ได้: ${(e as Error)?.message ?? e} (ต้องเปิดผ่าน https หรือ localhost)`);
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

  // keep focus on the hidden-ish input so a USB scanner (keyboard wedge) always works
  useEffect(() => {
    const t = window.setInterval(() => {
      const active = document.activeElement;
      if (!active || active === document.body) inputRef.current?.focus();
    }, 1000);
    return () => window.clearInterval(t);
  }, []);

  function onManual(e: FormEvent) {
    e.preventDefault();
    lastRef.current = { token: "", at: 0 };
    void submit(manual);
    setManual("");
  }

  return (
    <div className="grid gap-4 lg:grid-cols-[1fr_1.1fr]">
      <div className="space-y-3">
        <div className="relative overflow-hidden rounded-xl border border-border bg-black">
          <div id="qr-reader" className="aspect-[4/3] w-full [&_video]:!h-full [&_video]:!w-full [&_video]:object-cover" />
          {!cameraOn && (
            <div className="absolute inset-0 flex items-center justify-center text-slate-400">
              กล้องปิดอยู่
            </div>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          {cameraOn ? (
            <Button variant="outline" onClick={stopCamera}><CameraOff className="h-4 w-4" />ปิดกล้อง</Button>
          ) : (
            <Button onClick={startCamera}><Camera className="h-4 w-4" />เปิดกล้องสแกน</Button>
          )}
        </div>
        {cameraError && <p className="text-sm text-destructive">{cameraError}</p>}
        <form onSubmit={onManual} className="flex gap-2">
          <div className="relative flex-1">
            <Keyboard className="absolute left-2 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input ref={inputRef} value={manual} onChange={(e) => setManual(e.target.value)} className="pl-8"
              placeholder="เครื่องสแกน USB / พิมพ์รหัสในบัตร แล้วกด Enter" aria-label="รหัสบัตร" />
          </div>
          <Button type="submit" variant="secondary">ส่ง</Button>
        </form>
        <p className="text-xs text-muted-foreground">นักเรียนลืมบัตร? ไปที่หน้า “แดชบอร์ด” แล้วกด “เช็คชื่อแบบแมนนวล”</p>
      </div>

      <ResultPanel shown={shown} />
    </div>
  );
}

function ResultPanel({ shown }: { shown: Shown | null }) {
  if (!shown) {
    return (
      <div className="flex min-h-[420px] items-center justify-center rounded-xl border-2 border-dashed border-border text-2xl text-muted-foreground">
        แสดงบัตรนักเรียนที่กล้อง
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
    <div className="overflow-hidden rounded-xl border border-border bg-white shadow">
      <div className={cn("px-6 py-4 text-center text-3xl font-bold text-white", st.cls)}>{st.title}</div>
      <div className="flex flex-col items-center gap-4 p-6 sm:flex-row sm:items-start">
        <StudentAvatar url={result.student.photo_url} className="h-56 w-44 shrink-0" />
        <div className="space-y-2 text-center sm:text-left">
          <div className="text-5xl font-bold">{result.student.nickname}</div>
          <div className="text-xl">{result.student.first_name} {result.student.last_name}</div>
          <div className="text-primary">{result.student.student_code}</div>
          <div className="pt-2 text-lg">{result.message}</div>
          {result.quota && (
            <div className="flex flex-wrap items-center gap-2 pt-1">
              <span className="text-sm">{result.quota.course_name}</span>
              <PackageBadge status={result.quota.status} remaining={result.quota.remaining} unit={result.quota.quota_unit} />
            </div>
          )}
          {result.warnings.map((w) => (
            <div key={w} className={w.includes("ยังไม่ได้ชำระ")
              ? "rounded-md bg-red-100 px-3 py-1.5 text-sm font-bold text-red-800"
              : "rounded-md bg-amber-100 px-3 py-1.5 text-sm font-medium text-amber-900"}>⚠ {w}</div>
          ))}
          <div className="grid grid-cols-3 gap-3 pt-2 text-center">
            <Stat label="เข้า" value={fmtTime(a.check_in_at)} />
            <Stat label="ออก" value={fmtTime(a.check_out_at)} />
            <Stat label="ชั่วโมง" value={hoursLabel(a.billable_hours)} />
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
