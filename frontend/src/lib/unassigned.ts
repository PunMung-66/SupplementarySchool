import { useEffect, useState } from "react";
import { api, type Attendance } from "./api";

/** Fire after anything that may change which check-ins still need a course. */
export function notifyAttendanceChanged(): void {
  window.dispatchEvent(new Event("km:attendance-changed"));
}

/** Check-ins that still need a course chosen (any day). Refreshes on change events and every minute. */
export function useUnassignedCount(enabled = true): number {
  const [n, setN] = useState(0);
  useEffect(() => {
    if (!enabled) return;
    let alive = true;
    const load = () => api<Attendance[]>("/api/attendance/unassigned").then((r) => alive && setN(r.length)).catch(() => {});
    void load();
    const t = setInterval(load, 60_000);
    window.addEventListener("km:attendance-changed", load);
    return () => { alive = false; clearInterval(t); window.removeEventListener("km:attendance-changed", load); };
  }, [enabled]);
  return n;
}
