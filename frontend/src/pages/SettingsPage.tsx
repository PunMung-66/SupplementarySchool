import { useState } from "react";
import { Check, Moon, Sun } from "lucide-react";
import { THEME_PRESETS, useTheme, type Theme } from "@/lib/theme";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";

/** Owner only: one theme (primary colour + light/dark) for every user. */
export default function SettingsPage() {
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
    <div className="max-w-2xl space-y-4">
      <h1 className="text-2xl font-bold">Settings</h1>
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
    </div>
  );
}
