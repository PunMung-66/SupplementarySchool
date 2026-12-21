import { createContext, useCallback, useContext, useRef, useState, type ReactNode } from "react";
import { CheckCircle2, AlertTriangle, Info } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { cn } from "@/lib/utils";
import { api } from "@/lib/api";

type ToastKind = "success" | "error" | "info";
interface ToastItem { id: number; text: string; kind: ToastKind }
interface ConfirmOpts { title: string; body?: ReactNode; confirm?: string; danger?: boolean }

const Ctx = createContext<{ toast: (text: string, kind?: ToastKind) => void; confirm: (o: ConfirmOpts) => Promise<boolean> } | null>(null);

/** Toasts (bottom-right) and a confirm dialog that returns a promise. */
export function FeedbackProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const [ask, setAsk] = useState<ConfirmOpts | null>(null);
  const resolver = useRef<(v: boolean) => void>(() => {});
  const seq = useRef(0);
  const toast = useCallback((text: string, kind: ToastKind = "success") => {
    const id = ++seq.current;
    setToasts((t) => [...t, { id, text, kind }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 4500);
  }, []);
  const confirm = useCallback((o: ConfirmOpts) => new Promise<boolean>((res) => { resolver.current = res; setAsk(o); }), []);
  const close = (v: boolean) => { resolver.current(v); setAsk(null); };
  return (
    <Ctx.Provider value={{ toast, confirm }}>
      {children}
      <Dialog open={!!ask} onOpenChange={(o) => !o && close(false)}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>{ask?.title}</DialogTitle>
            {ask?.body && <DialogDescription asChild><div>{ask.body}</div></DialogDescription>}
          </DialogHeader>
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => close(false)}>Cancel</Button>
            <Button variant={ask?.danger === false ? "default" : "destructive"} onClick={() => close(true)} autoFocus>{ask?.confirm ?? "Delete"}</Button>
          </div>
        </DialogContent>
      </Dialog>
      <div className="no-print pointer-events-none fixed bottom-4 right-4 z-[60] flex max-w-sm flex-col gap-2">
        {toasts.map((t) => {
          const Icon = t.kind === "success" ? CheckCircle2 : t.kind === "error" ? AlertTriangle : Info;
          return (
            <div key={t.id} role="status" className={cn("pointer-events-auto flex items-start gap-2 rounded-lg border px-3 py-2 text-sm shadow-lg",
              t.kind === "success" && "border-green-300 bg-green-50 text-green-900",
              t.kind === "error" && "border-red-300 bg-red-50 text-red-900",
              t.kind === "info" && "border-border bg-card")}>
              <Icon className="mt-0.5 h-4 w-4 shrink-0" />{t.text}
            </div>
          );
        })}
      </div>
    </Ctx.Provider>
  );
}

export function useFeedback() {
  const c = useContext(Ctx);
  if (!c) throw new Error("useFeedback outside FeedbackProvider");
  return c;
}

/** Delete button flow for teachers / courses / rooms / classes / student courses:
 *  confirm → DELETE → toast "ลบแล้ว" or "ซ่อนแล้ว (มีประวัติ)". Resolves true when something changed. */
export function useRemove() {
  const { confirm, toast } = useFeedback();
  return useCallback(async (path: string, what: string, name: string): Promise<boolean> => {
    const ok = await confirm({
      title: `Delete ${what}?`,
      body: <>ลบ <b>{name}</b> ?<br />ถ้ามีประวัติการใช้งาน (เช็คชื่อ การจ่ายเงิน รายงาน) ระบบจะ <b>ซ่อน</b> ไว้แทนการลบ — ประวัติและรายงานยังแสดงชื่อเดิม</>,
    });
    if (!ok) return false;
    try {
      const r = await api<{ deleted: boolean; archived: boolean; message: string }>(path, { method: "DELETE" });
      toast(r.message, r.archived ? "info" : "success");
      return true;
    } catch (e) {
      toast((e as Error).message, "error");
      return false;
    }
  }, [confirm, toast]);
}
