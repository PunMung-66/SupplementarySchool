import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api } from "./api";

export interface Theme { primary: string; mode: "light" | "dark"; logo_url?: string | null; school_name?: string }
export const DEFAULT_THEME: Theme = { primary: "#4f46e5", mode: "light" };
export const THEME_PRESETS = ["#4f46e5", "#2563eb", "#0d9488", "#16a34a", "#ea580c", "#e11d48", "#db2777", "#7c3aed", "#0f172a"];

/** Readable text colour (white or near-black) on top of a hex colour. Exported for tests. */
export function foregroundFor(hex: string): string {
  const n = parseInt(hex.slice(1), 16);
  const [r, g, b] = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((c) => {
    const v = c / 255;
    return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
  });
  const lum = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  return lum > 0.45 ? "#0f172a" : "#ffffff";
}

export function applyTheme(t: Theme): void {
  const root = document.documentElement;
  root.style.setProperty("--color-primary", t.primary);
  root.style.setProperty("--color-primary-foreground", foregroundFor(t.primary));
  root.classList.toggle("dark", t.mode === "dark");
}

const ThemeContext = createContext<{
  theme: Theme; save: (t: Theme) => Promise<void>; preview: (t: Theme) => void; reload: () => Promise<void>;
} | null>(null);

/** The owner picks one theme in Settings; it is stored on the server and applied for everyone. */
export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<Theme>(() => {
    try { return JSON.parse(localStorage.getItem("km-theme") ?? "") as Theme; } catch { return DEFAULT_THEME; }
  });
  useEffect(() => { applyTheme(theme); }, [theme]);
  const reload = useCallback(async () => {
    try {
      const t = await api<Theme>("/api/settings/theme");
      setTheme(t);
      localStorage.setItem("km-theme", JSON.stringify(t));
    } catch { /* offline: keep the cached theme */ }
  }, []);
  useEffect(() => { void reload(); }, [reload]);
  const save = useCallback(async (t: Theme) => {
    const saved = await api<Theme>("/api/settings/theme", { method: "PUT", json: { primary: t.primary, mode: t.mode } });
    setTheme(saved);
    localStorage.setItem("km-theme", JSON.stringify(saved));
  }, []);
  return <ThemeContext.Provider value={{ theme, save, preview: applyTheme, reload }}>{children}</ThemeContext.Provider>;
}

export function useTheme() {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error("useTheme outside ThemeProvider");
  return ctx;
}
