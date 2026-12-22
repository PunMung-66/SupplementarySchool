import * as React from "react";
import { CalendarDays } from "lucide-react";
import { cn } from "@/lib/utils";
import { fmtThaiDate, parseThaiDate } from "@/lib/time";

export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(({ className, ...props }, ref) => (
  <input
    ref={ref}
    className={cn("flex h-9 w-full rounded-md border border-border bg-card px-3 py-1 text-sm shadow-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-50 aria-[invalid=true]:border-red-500", className)}
    {...props}
  />
));
Input.displayName = "Input";

export const Textarea = React.forwardRef<HTMLTextAreaElement, React.TextareaHTMLAttributes<HTMLTextAreaElement>>(({ className, ...props }, ref) => (
  <textarea
    ref={ref}
    className={cn("flex min-h-16 w-full rounded-md border border-border bg-card px-3 py-2 text-sm shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40", className)}
    {...props}
  />
));
Textarea.displayName = "Textarea";

export const Select = React.forwardRef<HTMLSelectElement, React.SelectHTMLAttributes<HTMLSelectElement>>(({ className, ...props }, ref) => (
  <select ref={ref} className={cn("h-9 w-full rounded-md border border-border bg-card px-2 text-sm shadow-sm disabled:opacity-50 aria-[invalid=true]:border-red-500", className)} {...props} />
));
Select.displayName = "Select";

export function Label({ className, ...props }: React.LabelHTMLAttributes<HTMLLabelElement>) {
  return <label className={cn("text-sm font-medium text-foreground/80", className)} {...props} />;
}

/** A form field. `required` shows a red * after the label; `error` shows a red message under the input. */
export function Field({ label, children, className, required, error, hint }: {
  label: React.ReactNode; children: React.ReactNode; className?: string; required?: boolean; error?: string | null; hint?: string;
}) {
  return (
    <div className={cn("space-y-1", className)}>
      <Label>{label}{required && <span className="ml-0.5 font-bold text-red-600" aria-hidden>*</span>}</Label>
      {children}
      {error ? <div className="text-xs font-medium text-red-600" role="alert">{error}</div>
        : hint ? <div className="text-xs text-muted-foreground">{hint}</div> : null}
    </div>
  );
}

/** Note shown at the top of forms that have required fields. */
export function RequiredNote() {
  return <div className="text-xs text-muted-foreground"><span className="font-bold text-red-600">*</span> = ต้องกรอก</div>;
}

/** Returns an error map for empty required values: { key: "กรุณากรอก…" }. Empty map = OK. */
export function checkRequired(values: Record<string, unknown>, labels: Record<string, string>): Record<string, string> {
  const errs: Record<string, string> = {};
  for (const [k, label] of Object.entries(labels)) {
    const v = values[k];
    if (v === undefined || v === null || (typeof v === "string" && v.trim() === "")) errs[k] = `กรุณากรอก${label}`;
  }
  return errs;
}

/** Date input that shows and accepts DD/MM/YYYY with the Buddhist year (21/12/2569); value is ISO "YYYY-MM-DD" or "".
 *  The calendar button opens the browser's date picker. */
export function DateInput({ value, onChange, className, required, invalid, placeholder = "วว/ดด/ปปปป", disabled, id }: {
  value: string; onChange: (iso: string) => void; className?: string; required?: boolean; invalid?: boolean;
  placeholder?: string; disabled?: boolean; id?: string;
}) {
  const [text, setText] = React.useState(value ? fmtThaiDate(value) : "");
  const [bad, setBad] = React.useState(false);
  const picker = React.useRef<HTMLInputElement>(null);
  React.useEffect(() => { setText(value ? fmtThaiDate(value) : ""); setBad(false); }, [value]);
  function commit(t: string) {
    if (!t.trim()) { setBad(false); if (value) onChange(""); return; }
    const iso = parseThaiDate(t);
    if (!iso) { setBad(true); return; }
    setBad(false);
    setText(fmtThaiDate(iso));
    if (iso !== value) onChange(iso);
  }
  return (
    <div className={cn("relative", className)}>
      <Input id={id} value={text} placeholder={placeholder} inputMode="numeric" disabled={disabled} required={required}
        aria-invalid={bad || invalid || undefined} title={bad ? "รูปแบบวันที่ไม่ถูกต้อง (วว/ดด/ปปปป)" : undefined}
        onChange={(e) => setText(e.target.value)} onBlur={(e) => commit(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Enter") commit((e.target as HTMLInputElement).value); }}
        className="pr-9" />
      <button type="button" disabled={disabled} aria-label="Pick a date" tabIndex={-1}
        className="absolute inset-y-0 right-0 flex w-9 items-center justify-center text-muted-foreground hover:text-foreground"
        onClick={() => { const p = picker.current; if (p) { try { p.showPicker(); } catch { p.click(); } } }}>
        <CalendarDays className="h-4 w-4" />
      </button>
      <input ref={picker} type="date" tabIndex={-1} aria-hidden value={value} className="pointer-events-none absolute bottom-0 right-0 h-0 w-0 opacity-0"
        onChange={(e) => onChange(e.target.value)} />
    </div>
  );
}
