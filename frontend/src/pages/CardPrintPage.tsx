import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, type Student } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { StudentCardView } from "@/components/StudentCardView";

/** Print sheet: A4, 2 × 5 credit-card-size cards. Use the browser's Print → Save as PDF. */
export default function CardPrintPage() {
  const [params] = useSearchParams();
  const ids = (params.get("ids") ?? "").split(",").map(Number).filter(Boolean);
  const [students, setStudents] = useState<Student[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    (async () => {
      try {
        const out: Student[] = [];
        for (const id of ids) {
          let s = await api<Student>(`/api/students/${id}`);
          if (!s.active_card) {
            await api(`/api/students/${id}/card`, { method: "POST" });
            s = await api<Student>(`/api/students/${id}`);
          }
          out.push(s);
        }
        setStudents(out);
      } catch (e) {
        setError((e as Error).message);
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [params]);

  return (
    <div>
      <style>{`@page { size: A4; margin: 8mm; }`}</style>
      <div className="no-print flex flex-wrap items-center gap-2 border-b border-border bg-white p-3">
        <Button asChild variant="outline"><Link to="/students">← กลับ</Link></Button>
        <Button onClick={() => window.print()}>พิมพ์ / บันทึกเป็น PDF</Button>
        <a className="text-sm text-primary underline" href={`/api/cards/pdf?student_ids=${ids.join(",")}`} target="_blank" rel="noreferrer">
          PDF จากเซิร์ฟเวอร์ (สำรอง)
        </a>
        <span className="text-sm text-muted-foreground">{students.length} ใบ · ตั้งค่าพิมพ์: A4, ขนาดจริง 100%, เปิด “กราฟิกพื้นหลัง”</span>
        {error && <span className="text-sm text-destructive">{error}</span>}
      </div>
      <div className="mx-auto grid w-fit grid-cols-2 gap-x-[6mm] gap-y-[2.5mm] p-[4mm] print:p-0">
        {students.map((s) => (
          <div key={s.id} style={{ breakInside: "avoid" }}>
            <StudentCardView student={s} />
          </div>
        ))}
      </div>
    </div>
  );
}
