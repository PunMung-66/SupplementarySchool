import { useEffect, useState } from "react";

/** The running app version (git tag such as v1.1.0, master-<sha>, or "dev"), from /api/health. */
export function useAppVersion(): string | null {
  const [v, setV] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    fetch("/api/health").then((r) => (r.ok ? r.json() : null)).then((j) => {
      if (alive && j?.version) setV(String(j.version));
    }).catch(() => {});
    return () => { alive = false; };
  }, []);
  return v;
}
