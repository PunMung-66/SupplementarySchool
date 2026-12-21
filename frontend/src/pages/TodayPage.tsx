import { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { api, type SessionRoster } from "@/lib/api";
import { fmtThaiDate, todayBkk } from "@/lib/time";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { RosterList } from "@/components/SessionDialog";

/** Today's sessions: who should come vs who has scanned. Absences are highlighted. */
export default function TodayPage() {
  const [day, setDay] = useState(todayBkk());
  const [rosters, setRosters] = useState<SessionRoster[]>([]);
  const load = useCallback(async () => setRosters(await api<SessionRoster[]>(`/api/schedule/day?day=${day}`)), [day]);
  useEffect(() => {
    void load();
    const t = window.setInterval(() => void load(), 30_000); // keep in step with the scan desk
    return () => window.clearInterval(t);
  }, [load]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="mr-auto text-2xl font-bold">Today's classes <span className="text-base font-normal text-muted-foreground">{fmtThaiDate(day)}</span></h1>
        <Input type="date" value={day} onChange={(e) => setDay(e.target.value)} className="w-44" />
        <Button variant="outline" onClick={() => void load()}><RefreshCw className="h-4 w-4" />Refresh</Button>
      </div>
      {!rosters.length && <p className="text-muted-foreground">ไม่มีคาบเรียนในวันนี้</p>}
      <div className="grid gap-4 lg:grid-cols-2">
        {rosters.map((r) => (
          <Card key={r.session.id} className={r.missing_count ? "border-red-300" : ""}>
            <CardContent className="space-y-3 p-4">
              <div className="flex flex-wrap items-baseline gap-2">
                <span className="text-lg font-bold">{r.session.start_time}–{r.session.end_time}</span>
                <span className="font-semibold">{r.session.label}</span>
                <span className="text-sm text-muted-foreground">ครู{r.session.teacher_name}{r.session.room_name && ` · ${r.session.room_name}`}</span>
                <span className="ml-auto flex gap-1">
                  <Badge variant="success">มา {r.present_count}/{r.expected_count}</Badge>
                  {r.missing_count > 0 && <Badge variant="danger">ไม่มา {r.missing_count}</Badge>}
                </span>
              </div>
              {r.session.conflicts.map((c) => <div key={c} className="rounded bg-red-50 px-2 py-1 text-xs text-red-700">⚠ {c}</div>)}
              <RosterList roster={r} onChanged={() => void load()} />
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
