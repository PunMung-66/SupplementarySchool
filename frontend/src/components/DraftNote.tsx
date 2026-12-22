import { RotateCcw } from "lucide-react";
import type { Draft } from "@/lib/draft";
import { fmtDateTime } from "@/lib/time";
import { cn } from "@/lib/utils";

/** "กู้ข้อมูลที่กรอกค้างไว้" bar with a "ล้างฟอร์ม" button, shown when a draft was put back into the form */
export function DraftNote({ draft, className }: { draft: Draft; className?: string }) {
  if (!draft.restored) return null;
  return (
    <div className={cn("flex items-center justify-between gap-2 rounded-md border border-amber-300 bg-amber-50 px-3 py-1.5 text-xs text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-200", className)}>
      <span>กู้ข้อมูลที่กรอกค้างไว้{draft.savedAt ? ` (${fmtDateTime(new Date(draft.savedAt).toISOString())})` : ""}</span>
      <button type="button" onClick={draft.discard} className="inline-flex items-center gap-1 font-semibold underline-offset-2 hover:underline">
        <RotateCcw className="h-3 w-3" />ล้างฟอร์ม
      </button>
    </div>
  );
}
