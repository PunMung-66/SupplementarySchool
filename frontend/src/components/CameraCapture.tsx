import { useCallback, useEffect, useRef, useState } from "react";
import { Camera, Check, RefreshCw, RotateCcw } from "lucide-react";
import { captureFrame, cameraName, isBackCamera, listCameras, streamCameraId, type CameraInfo } from "@/lib/camera";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/input";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { cn } from "@/lib/utils";

const SAVED = "km:photo-camera";

/** Take a student's photo with a camera of this device (cropped to the card's photo shape). */
export function CameraCaptureDialog({ onClose, onCapture }: { onClose: () => void; onCapture: (file: File) => void | Promise<void> }) {
  const video = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const [cameras, setCameras] = useState<CameraInfo[]>([]);
  const [camId, setCamId] = useState<string>(() => localStorage.getItem(SAVED) ?? "");
  const [shot, setShot] = useState<{ file: File; url: string } | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [mirrorSet, setMirrorSet] = useState<boolean | null>(null);  // null = by camera (front mirrored, back not)

  const stop = useCallback(() => {
    stream.current?.getTracks().forEach((t) => t.stop());
    stream.current = null;
  }, []);

  const start = useCallback(async (id: string) => {
    stop();
    setError("");
    try {
      const video_: MediaTrackConstraints = { width: { ideal: 1280 }, height: { ideal: 960 } };
      let s: MediaStream;
      try {
        s = await navigator.mediaDevices.getUserMedia({ video: id ? { ...video_, deviceId: { exact: id } } : { ...video_, facingMode: "user" } });
      } catch (e) {
        if (!id) throw e;
        s = await navigator.mediaDevices.getUserMedia({ video: { ...video_, facingMode: "user" } });  // the saved camera is gone
      }
      stream.current = s;
      if (video.current) { video.current.srcObject = s; await video.current.play().catch(() => {}); }
      const now = streamCameraId(s) ?? id;
      setCamId(now);
      setCameras(await listCameras());
    } catch (e) {
      setError(`เปิดกล้องไม่ได้: ${(e as Error)?.message ?? e} (ต้องอนุญาตให้ใช้กล้อง และเปิดผ่าน https หรือ localhost)`);
    }
  }, [stop]);

  useEffect(() => {
    void start(localStorage.getItem(SAVED) ?? "");
    return stop;
  }, [start, stop]);
  useEffect(() => () => { if (shot) URL.revokeObjectURL(shot.url); }, [shot]);

  function pick(id: string) {
    localStorage.setItem(SAVED, id);
    setMirrorSet(null);
    void start(id);
  }
  const current = cameras.find((c) => c.id === camId);
  const mirror = mirrorSet ?? (!current || !isBackCamera(current.label));

  async function take() {
    if (!video.current) return;
    try {
      const file = await captureFrame(video.current, mirror);  // the photo is what the preview showed
      setShot({ file, url: URL.createObjectURL(file) });
    } catch (e) { setError((e as Error).message); }
  }
  async function use() {
    if (!shot) return;
    setBusy(true);
    try { await onCapture(shot.file); stop(); onClose(); }
    catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }

  return (
    <Dialog open onOpenChange={(o) => { if (!o) { stop(); onClose(); } }}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle>Take photo</DialogTitle>
          <DialogDescription>จัดหน้าให้อยู่ในกรอบ แล้วกด Take photo · ได้รูปตามที่เห็นในจอ (กล้องหน้าเป็นแบบกระจก) ตัดเป็นขนาดเดียวกับช่องรูปบนบัตร</DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          {cameras.length > 1 && (
            <div className="flex items-center gap-2">
              <Select aria-label="Camera" value={camId} onChange={(e) => pick(e.target.value)} disabled={!!shot}>
                {cameras.map((c) => <option key={c.id} value={c.id}>{cameraName(c)}</option>)}
              </Select>
              <Button type="button" variant="outline" size="icon" aria-label="Switch camera" title="สลับกล้อง" disabled={!!shot}
                onClick={() => pick(cameras[(cameras.findIndex((c) => c.id === camId) + 1) % cameras.length].id)}>
                <RefreshCw className="h-4 w-4" />
              </Button>
            </div>
          )}
          <div className="relative mx-auto aspect-[4/5] w-64 overflow-hidden rounded-lg bg-black">
            <video ref={video} playsInline muted className={cn("h-full w-full object-cover", mirror && "-scale-x-100", shot && "invisible")} />
            {shot && <img src={shot.url} alt="Captured photo" className="absolute inset-0 h-full w-full object-cover" />}
          </div>
          <label className="flex items-center justify-center gap-1.5 text-sm text-muted-foreground" title="รูปที่ได้จะกลับซ้ายขวาตามที่เห็นในจอ">
            <input type="checkbox" checked={mirror} disabled={!!shot} onChange={(e) => setMirrorSet(e.target.checked)} />Mirror
          </label>
          {error && <p className="text-sm text-destructive">{error}</p>}
          <div className="flex justify-end gap-2">
            {shot ? (
              <>
                <Button type="button" variant="outline" onClick={() => setShot(null)}><RotateCcw className="h-4 w-4" />Retake</Button>
                <Button type="button" onClick={() => void use()} disabled={busy}><Check className="h-4 w-4" />{busy ? "Saving…" : "Use photo"}</Button>
              </>
            ) : (
              <>
                <Button type="button" variant="outline" onClick={() => { stop(); onClose(); }}>Cancel</Button>
                <Button type="button" onClick={() => void take()} disabled={!!error && !stream.current}><Camera className="h-4 w-4" />Take photo</Button>
              </>
            )}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
