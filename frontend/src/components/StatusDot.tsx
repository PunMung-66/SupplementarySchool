import { cn } from "@/lib/utils";

const TONE = {
  success: "bg-emerald-500", warning: "bg-amber-400", danger: "bg-red-500", muted: "bg-slate-400", info: "bg-blue-500",
} as const;
export type DotTone = keyof typeof TONE;

/** A small coloured dot with the meaning as tooltip (and optional visible label). Saves room in dense tables. */
export function StatusDot({ tone, label, showLabel, className }: { tone: DotTone; label: string; showLabel?: boolean; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-1.5 whitespace-nowrap", className)} title={label}>
      <span className={cn("inline-block h-2.5 w-2.5 shrink-0 rounded-full", TONE[tone])} aria-hidden />
      {showLabel ? <span className="text-xs">{label}</span> : <span className="sr-only">{label}</span>}
    </span>
  );
}
