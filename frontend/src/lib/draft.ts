import { useCallback, useEffect, useRef, useState } from "react";

/**
 * Drafts of half-filled forms, kept in this browser only (localStorage), never sent to the server.
 * A draft is restored when the same form is opened again, cleared when the form is saved,
 * expires after 7 days and is wiped at Log out. Photos / files are never stored.
 */
const PREFIX = "km:draft:";
export const DRAFT_TTL_MS = 7 * 24 * 60 * 60 * 1000;

type Stored<T> = { at: number; data: T };

export function loadDraft<T>(key: string, now = Date.now()): Stored<T> | null {
  try {
    const raw = localStorage.getItem(PREFIX + key);
    if (!raw) return null;
    const d = JSON.parse(raw) as Stored<T>;
    if (typeof d?.at !== "number" || now - d.at > DRAFT_TTL_MS) {
      localStorage.removeItem(PREFIX + key);
      return null;
    }
    return d;
  } catch {
    return null;
  }
}

export function saveDraft<T>(key: string, data: T, now = Date.now()) {
  try { localStorage.setItem(PREFIX + key, JSON.stringify({ at: now, data })); } catch { /* storage full / blocked */ }
}

export function clearDraft(key: string) {
  try { localStorage.removeItem(PREFIX + key); } catch { /* ignore */ }
}

function draftKeys(): string[] {
  const keys: string[] = [];
  for (let i = 0; i < localStorage.length; i++) {
    const k = localStorage.key(i);
    if (k?.startsWith(PREFIX)) keys.push(k);
  }
  return keys;
}

/** at Log out: nothing typed by this user stays in the browser */
export function clearAllDrafts() {
  try { draftKeys().forEach((k) => localStorage.removeItem(k)); } catch { /* ignore */ }
}

/** drop drafts older than 7 days (also done lazily when one is read) */
export function pruneDrafts(now = Date.now()) {
  try { draftKeys().forEach((k) => loadDraft(k.slice(PREFIX.length), now)); } catch { /* ignore */ }
}

export type Draft = {
  /** a draft from earlier was put back into the form */
  restored: boolean;
  savedAt: number | null;
  /** call after a successful save */
  clear: () => void;
  /** "ล้างฟอร์ม": forget the draft and put the form back as it was opened */
  discard: () => void;
};

/**
 * Keep a form's values as a draft.
 * `values` is what to remember (plain JSON), `apply` puts saved values back into the form's state.
 * Nothing is stored while the form still equals what it was when opened. `key` null = don't keep drafts.
 */
export function useFormDraft<T>(key: string | null, values: T, apply: (v: T) => void): Draft {
  const initial = useRef<string>(JSON.stringify(values));
  const initialValues = useRef<T>(values);
  const applyRef = useRef(apply);
  applyRef.current = apply;
  const [restored, setRestored] = useState(false);
  const [savedAt, setSavedAt] = useState<number | null>(null);
  const done = useRef(false);  // set once the form is saved / discarded: stop writing
  const ready = useRef(false);
  const written = useRef(false);

  useEffect(() => {
    if (!key) return;
    pruneDrafts();
    const d = loadDraft<T>(key);
    if (d && JSON.stringify(d.data) !== initial.current) {
      applyRef.current(d.data);
      setRestored(true);
      setSavedAt(d.at);
    }
    ready.current = true;
  }, [key]);

  const json = JSON.stringify(values);
  useEffect(() => {
    if (done.current && json === initial.current) done.current = false;  // saved, then the form was reset for the next entry
    if (!key || !ready.current || done.current) return;
    if (json !== initial.current) { saveDraft(key, JSON.parse(json) as T); written.current = true; }
    else if (written.current) clearDraft(key);  // typed, then put back as it was: nothing to keep
  }, [key, json]);

  const clear = useCallback(() => {
    done.current = true;
    if (key) clearDraft(key);
    setRestored(false);
  }, [key]);
  const discard = useCallback(() => {
    if (key) clearDraft(key);
    setRestored(false);
    applyRef.current(initialValues.current);
  }, [key]);

  return { restored, savedAt, clear, discard };
}
