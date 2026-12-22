/** Cameras of this device. Labels are only known after the browser was allowed to use a camera. */
export type CameraInfo = { id: string; label: string };

export async function listCameras(): Promise<CameraInfo[]> {
  if (!navigator.mediaDevices?.enumerateDevices) return [];
  const all = await navigator.mediaDevices.enumerateDevices();
  return all
    .filter((d) => d.kind === "videoinput" && d.deviceId)
    .map((d, i) => ({ id: d.deviceId, label: d.label || `Camera ${i + 1}` }));
}

/** a back / rear camera (tablet, phone): its picture is not mirrored */
export function isBackCamera(label: string): boolean {
  return /back|rear|environment|world|หลัง/i.test(label);
}

/** short name for a picker: "Front camera" / "Back camera" when the label says so */
export function cameraName(c: CameraInfo): string {
  if (isBackCamera(c.label)) return `Back camera · ${c.label}`;
  if (/front|user|facetime|หน้า/i.test(c.label)) return `Front camera · ${c.label}`;
  return c.label;
}

/** the deviceId of the camera a running <video> shows */
export function streamCameraId(stream: MediaStream | null | undefined): string | undefined {
  return stream?.getVideoTracks()[0]?.getSettings().deviceId;
}

/**
 * Crop the middle of a video frame to the card photo shape (4:5, like the photo box on the student card)
 * and return it as a JPEG file. `mirror`: flip left-right, so the photo looks like the mirrored preview.
 */
export async function captureFrame(video: HTMLVideoElement, mirror = false, width = 640, height = 800): Promise<File> {
  const vw = video.videoWidth, vh = video.videoHeight;
  if (!vw || !vh) throw new Error("กล้องยังไม่พร้อม ลองใหม่อีกครั้ง");
  const target = width / height;
  let sw = vw, sh = vh;
  if (vw / vh > target) sw = vh * target; else sh = vw / target;
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d")!;
  if (mirror) { ctx.translate(width, 0); ctx.scale(-1, 1); }
  ctx.drawImage(video, (vw - sw) / 2, (vh - sh) / 2, sw, sh, 0, 0, width, height);
  const blob = await new Promise<Blob | null>((ok) => canvas.toBlob(ok, "image/jpeg", 0.9));
  if (!blob) throw new Error("ถ่ายรูปไม่สำเร็จ");
  return new File([blob], `photo-${Date.now()}.jpg`, { type: "image/jpeg" });
}
