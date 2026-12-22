import { useEffect, useRef, useState } from "react";
import { Check, ImageUp, Moon, Sun, Trash2 } from "lucide-react";
import { THEME_PRESETS, useTheme, type Theme } from "@/lib/theme";
import { api, type SchoolSettings } from "@/lib/api";
import { useFeedback } from "@/components/feedback";
import { Field, Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";

/** Owner only: the school's logo, the pay-per-visit rate, and one theme for every user. */
export default function SettingsPage() {
  return (
    <div className="max-w-2xl space-y-4">
      <h1 className="text-2xl font-bold">Settings</h1>
      <LogoCard />
      <RateCard />
      <ThemeCard />
    </div>
  );
}

function LogoCard() {
  const { theme, reload } = useTheme();
  const { toast, confirm } = useFeedback();
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  async function upload(file: File) {
    if (file.size > 2 * 1024 * 1024) { toast("ไฟล์ใหญ่เกิน 2 MB", "error"); return; }
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      await api("/api/settings/logo", { method: "PUT", body: fd });
      await reload();
      toast("อัปโหลดโลโก้แล้ว");
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  }
  async function remove() {
    if (!(await confirm({ title: "Delete logo?", body: "ระบบจะแสดงชื่อโรงเรียนแทนโลโก้ ทั้งในเมนู บัตรนักเรียน และหน้าพิมพ์" }))) return;
    try {
      await api("/api/settings/logo", { method: "DELETE" });
      await reload();
      toast("ลบโลโก้แล้ว");
    } catch (e) {
      toast((e as Error).message, "error");
    }
  }
  return (
    <Card>
      <CardHeader><CardTitle>Logo</CardTitle></CardHeader>
      <CardContent className="space-y-3">
        <div className="flex h-28 items-center justify-center rounded-lg border border-dashed border-border bg-muted/40 p-3">
          {theme.logo_url
            ? <img src={theme.logo_url} alt="logo" className="h-24 w-24 rounded-full object-cover" />
            : <span className="text-lg font-bold text-primary">{theme.school_name || "ยังไม่มีโลโก้"}</span>}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <input ref={input} type="file" accept="image/png,image/jpeg,image/svg+xml" className="hidden"
            onChange={(e) => { const f = e.target.files?.[0]; if (f) void upload(f); }} />
          <Button disabled={busy} onClick={() => input.current?.click()}><ImageUp className="h-4 w-4" />{theme.logo_url ? "Replace logo" : "Upload logo"}</Button>
          {theme.logo_url && <Button variant="outline" className="text-destructive" onClick={() => void remove()}><Trash2 className="h-4 w-4" />Delete logo</Button>}
        </div>
        <p className="text-xs text-muted-foreground">
          PNG, JPG หรือ SVG ไม่เกิน 2 MB · แสดงเป็นวงกลม (ใช้รูปสี่เหลี่ยมจัตุรัสจะสวยที่สุด) · ใช้ในเมนู หน้าเข้าสู่ระบบ บัตรนักเรียน และหน้าพิมพ์ · ถ้าไม่มีโลโก้ ระบบจะแสดงชื่อโรงเรียนแทน
          · ไฟล์ SVG จะไม่ถูกใส่ในไฟล์บัตร PNG ที่ดาวน์โหลด (ใช้ PNG/JPG ถ้าต้องการให้มีบนบัตร)
        </p>
      </CardContent>
    </Card>
  );
}

function RateCard() {
  const { toast } = useFeedback();
  const [rate, setRate] = useState("");
  useEffect(() => { api<SchoolSettings>("/api/settings/school").then((s) => setRate(String(s.visit_rate))).catch(() => {}); }, []);
  async function save() {
    if (rate === "") { toast("กรุณากรอกอัตรา", "error"); return; }
    try {
      const s = await api<SchoolSettings>("/api/settings/school", { method: "PUT", json: { visit_rate: Number(rate) } });
      setRate(String(s.visit_rate));
      toast("Saved");
    } catch (e) {
      toast((e as Error).message, "error");
    }
  }
  return (
    <Card>
      <CardHeader><CardTitle>Pay per visit</CardTitle></CardHeader>
      <CardContent className="flex flex-wrap items-end gap-3">
        <Field label="Rate per hour (฿)" required hint="ค่าเรียนรายครั้ง = อัตรานี้ × ชั่วโมงที่เรียน (แก้ได้ทีละครั้ง)">
          <Input type="number" min={0} value={rate} onChange={(e) => setRate(e.target.value)} className="w-40" />
        </Field>
        <Button onClick={() => void save()}>Save</Button>
      </CardContent>
    </Card>
  );
}

function ThemeCard() {
  const { theme, save, preview } = useTheme();
  const [draft, setDraft] = useState<Theme>(theme);
  const [msg, setMsg] = useState("");
  const change = (t: Theme) => { setDraft(t); preview(t); setMsg(""); };

  async function submit() {
    try {
      await save(draft);
      setMsg("Saved — ทุกเครื่องจะใช้ธีมนี้");
    } catch (e) {
      setMsg((e as Error).message);
    }
  }

  return (
      <Card>
        <CardHeader><CardTitle>Theme</CardTitle></CardHeader>
        <CardContent className="space-y-5">
          <div className="space-y-2">
            <div className="text-sm font-medium">Primary colour</div>
            <div className="flex flex-wrap items-center gap-2">
              {THEME_PRESETS.map((c) => (
                <button key={c} type="button" onClick={() => change({ ...draft, primary: c })} title={c} aria-label={`Colour ${c}`}
                  className={cn("flex h-9 w-9 items-center justify-center rounded-full border-2", draft.primary === c ? "border-foreground" : "border-transparent")}
                  style={{ background: c }}>
                  {draft.primary === c && <Check className="h-4 w-4 text-white" />}
                </button>
              ))}
              <label className="ml-2 flex items-center gap-2 text-sm">
                Custom
                <input type="color" value={draft.primary} onChange={(e) => change({ ...draft, primary: e.target.value })}
                  className="h-9 w-12 cursor-pointer rounded border border-border bg-card" />
              </label>
            </div>
          </div>
          <div className="space-y-2">
            <div className="text-sm font-medium">Mode</div>
            <div className="flex gap-2">
              <Button type="button" variant={draft.mode === "light" ? "default" : "outline"} onClick={() => change({ ...draft, mode: "light" })}><Sun className="h-4 w-4" />Light</Button>
              <Button type="button" variant={draft.mode === "dark" ? "default" : "outline"} onClick={() => change({ ...draft, mode: "dark" })}><Moon className="h-4 w-4" />Dark</Button>
            </div>
          </div>
          <div className="flex items-center gap-3 border-t border-border pt-4">
            <Button onClick={() => void submit()}>Save</Button>
            <Button variant="outline" onClick={() => change(theme)}>Reset</Button>
            {msg && <span className="text-sm text-muted-foreground">{msg}</span>}
          </div>
        </CardContent>
      </Card>
  );
}
