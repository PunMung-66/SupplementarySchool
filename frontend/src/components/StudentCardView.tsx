import type { Student } from "@/lib/api";
import { useTheme } from "@/lib/theme";
import { cn } from "@/lib/utils";

/** Credit-card sized (85.6 × 54 mm) student card rendered in HTML so Thai text shapes correctly. */
export function StudentCardView({ student, className }: { student: Student; className?: string }) {
  const card = student.active_card;
  const { theme } = useTheme();
  const school = theme.school_name || "รร.สอนพิเศษครูหมวย";
  return (
    <div
      className={cn("relative flex flex-col overflow-hidden rounded-[3mm] border border-slate-200 bg-card text-foreground", className)}
      style={{ width: "85.6mm", height: "54mm", printColorAdjust: "exact", WebkitPrintColorAdjust: "exact" }}
    >
      <div className="flex items-center gap-[2mm] bg-primary px-[3mm] py-[1.6mm] text-white" style={{ borderBottom: "0.8mm solid #ec4899" }}>
        {theme.logo_url && <img src={theme.logo_url} alt="" className="h-[8mm] max-w-[16mm] rounded-[1mm] bg-white object-contain p-[0.3mm]" />}
        <div className="leading-tight">
          <div className="text-[3.4mm] font-bold">{school}</div>
          <div className="text-[2.1mm] text-blue-100">บัตรประจำตัวนักเรียน · STUDENT CARD</div>
        </div>
      </div>
      <div className="flex flex-1 gap-[2.5mm] px-[3mm] pt-[2.5mm]">
        {student.photo_url ? (
          <img src={student.photo_url} alt="" className="h-[28mm] w-[22mm] shrink-0 rounded-[1mm] border border-slate-300 object-cover" />
        ) : (
          <div className="flex h-[28mm] w-[22mm] shrink-0 items-center justify-center rounded-[1mm] border border-slate-300 bg-slate-100 text-[2.5mm] text-slate-400">รูปถ่าย</div>
        )}
        <div className="min-w-0 flex-1 leading-tight">
          <div className="text-[2.1mm] text-slate-500">ชื่อเล่น</div>
          <div className="truncate text-[5.5mm] font-bold">{student.nickname}</div>
          <div className="mt-[1mm] text-[2.1mm] text-slate-500">ชื่อ-นามสกุล</div>
          <div className="truncate text-[2.9mm]">{student.first_name} {student.last_name}</div>
          <div className="mt-[1mm] text-[2.1mm] text-slate-500">รหัสนักเรียน</div>
          <div className="text-[3.6mm] font-bold text-primary">{student.student_code}</div>
        </div>
        <div className="flex shrink-0 flex-col items-center">
          {card ? (
            <img src={`/api/students/${student.id}/qr.png?c=${card.id}`} alt="QR" className="h-[24mm] w-[24mm]" style={{ imageRendering: "pixelated" }} />
          ) : (
            <div className="flex h-[24mm] w-[24mm] items-center justify-center border border-dashed border-slate-300 text-center text-[2.2mm] text-slate-400">ยังไม่ออกบัตร</div>
          )}
          <div className="mt-[0.8mm] text-[2mm] text-slate-500">สแกนเพื่อเช็คชื่อ</div>
        </div>
      </div>
      <div className="h-[2mm] bg-primary" />
    </div>
  );
}
