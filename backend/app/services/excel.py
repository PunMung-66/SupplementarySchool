"""Build .xlsx files for the money reports (openpyxl). xlsx stores Unicode, so Thai opens correctly in Excel.
Dates are written as DD/MM/YYYY text with the Buddhist year (21/12/2569), the same as on screen."""

from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from ..schemas import PayReportOut, RevenueOut
from ..timeutil import thai_date

FONT = "Tahoma"
MONEY = "#,##0.00"
KIND_TH = {"payment": "รับชำระ", "fee": "ค่าเรียนรายครั้ง", "refund": "คืนเงิน"}
MONTHS_TH = ["มกราคม", "กุมภาพันธ์", "มีนาคม", "เมษายน", "พฤษภาคม", "มิถุนายน", "กรกฎาคม", "สิงหาคม",
             "กันยายน", "ตุลาคม", "พฤศจิกายน", "ธันวาคม"]


def _sheet(ws: Worksheet, title: str, header: list[str], rows: list[list], money_cols: set[int] = frozenset()) -> None:
    ws.append([title])
    ws["A1"].font = Font(name=FONT, bold=True, size=14)
    ws.append([])
    ws.append(header)
    for c in range(1, len(header) + 1):
        cell = ws.cell(row=3, column=c)
        cell.font = Font(name=FONT, bold=True)
        cell.fill = PatternFill("solid", fgColor="DDE7F7")
        cell.alignment = Alignment(horizontal="center")
    for r in rows:
        ws.append(r)
    for row in ws.iter_rows(min_row=4, max_row=ws.max_row):
        for cell in row:
            cell.font = Font(name=FONT, bold=row[0].value in ("รวม", "Total"))
            if cell.column - 1 in money_cols:
                cell.number_format = MONEY
    for c in range(1, len(header) + 1):
        width = max(len(str(ws.cell(row=r, column=c).value or "")) for r in range(3, ws.max_row + 1))
        ws.column_dimensions[get_column_letter(c)].width = min(max(10, width + 4), 45)
    ws.freeze_panes = "A4"


def _bytes(wb: Workbook) -> bytes:
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def revenue_xlsx(rep: RevenueOut, school: str) -> bytes:
    wb = Workbook()
    period = f"{thai_date(rep.start)} – {thai_date(rep.end)}"
    ws = wb.active
    ws.title = "สรุป"
    _sheet(ws, f"{school} · รายได้ {period}", ["รายการ", "จำนวนเงิน (บาท)"], [
        ["เงินรับ: ชำระค่าคอร์ส", rep.payments], ["เงินรับ: ค่าเรียนรายครั้ง", rep.fees], ["คืนเงิน", rep.refunds],
        ["เงินรับสุทธิ", rep.net], [], ["รายได้จากการเรียนจริง", rep.earned], ["ค่าสอนครู", -rep.teacher_pay],
        ["กำไร", rep.profit], ["ชั่วโมงสอน", rep.hours], ["กำไรต่อชั่วโมง", rep.profit_per_hour or 0], [],
        ["ยอดค้างชำระทั้งหมด (ตอนนี้)", rep.outstanding],
    ], {1})
    head = ["", "รับชำระ", "รายครั้ง", "คืนเงิน", "เงินรับสุทธิ", "รายได้จากการเรียน", "ค่าสอน", "ชม.สอน", "กำไร", "กำไร/ชม."]
    for title, label, groups in (("รายวัน", "วันที่", rep.by_day), ("รายคอร์ส", "คอร์ส", rep.by_course), ("รายครู", "ครู", rep.by_teacher)):
        rows = [[_key(g.key), g.payments, g.fees, g.refunds, g.net, g.earned, g.teacher_pay, g.hours, g.profit, g.profit_per_hour]
                for g in groups]
        rows.append(["รวม", rep.payments, rep.fees, rep.refunds, rep.net, rep.earned, rep.teacher_pay, rep.hours, rep.profit,
                     rep.profit_per_hour])
        _sheet(wb.create_sheet(title), f"รายได้{title} {period}", [label, *head[1:]], rows, {1, 2, 3, 4, 5, 6, 8, 9})
    _sheet(wb.create_sheet("ค้างชำระ"), "นักเรียนที่ค้างชำระ (ตอนนี้)",
           ["รหัส", "ชื่อเล่น", "ค้างชำระ", "เรียนไปแล้วแต่ยังไม่จ่าย"],
           [[d.student_code, d.nickname, d.outstanding, d.uncovered_value] for d in rep.debtors], {2, 3})
    _sheet(wb.create_sheet("รายการ"), f"รายการทั้งหมด {period}",
           ["วันที่", "ประเภท", "รหัส", "ชื่อเล่น", "คอร์ส", "ครู", "จำนวนเงิน", "หมายเหตุ"],
           [[thai_date(ln.date), KIND_TH[ln.kind], ln.student_code, ln.nickname, ln.course_name or "", ln.teacher_name or "",
             ln.amount, ln.note or ""] for ln in rep.lines], {6})
    return _bytes(wb)


def _key(key: str) -> str:
    """Group keys that are ISO dates become DD/MM/YYYY (พ.ศ.)."""
    try:
        from datetime import date
        return thai_date(date.fromisoformat(key))
    except ValueError:
        return key


def pay_xlsx(rep: PayReportOut, school: str) -> bytes:
    wb = Workbook()
    period = f"{MONTHS_TH[rep.month - 1]} {rep.year + 543}"
    ws = wb.active
    ws.title = "สรุป"
    rows = [[t.name, "รายชั่วโมง" if t.pay_type == "hour" else "รายครั้ง", t.pay_rate, t.checkins, t.hours, t.base,
             t.adjustments_total, t.total] for t in rep.teachers]
    rows.append(["รวม", "", "", sum(t.checkins for t in rep.teachers), sum(t.hours for t in rep.teachers),
                 sum(t.base for t in rep.teachers), sum(t.adjustments_total for t in rep.teachers), rep.total])
    _sheet(ws, f"{school} · ค่าสอนครู {period} (ถึง {thai_date(rep.until)})",
           ["ครู", "คิดแบบ", "อัตรา", "จำนวนเช็คชื่อ", "ชั่วโมง", "ค่าสอน", "ปรับเพิ่ม/ลด", "รวมจ่าย"], rows, {2, 5, 6, 7})
    for t in rep.teachers:
        lines = [[thai_date(ln.date), f"{ln.nickname} ({ln.student_code})", ln.course_name or "",
                  f"{ln.check_in or ''}–{ln.check_out or ''}".strip("–"), ln.hours, ln.amount, ln.note or ""]
                 for ln in t.lines]
        lines.append(["ค่าสอน", "", "", "", t.hours, t.base, ""])
        for a in t.adjustments:
            if a.voided_at is None:
                lines.append(["ปรับ", a.reason, "", "", "", a.amount, f"โดย {a.created_by_name or ''}"])
        lines.append(["รวม", "", "", "", "", t.total, ""])
        safe = "".join(ch for ch in t.name if ch not in "[]:*?/\\")[:28]
        sheet = wb.create_sheet(safe or f"ครู {t.teacher_id}")
        _sheet(sheet, f"ค่าสอน ครู{t.name} {period}",
               ["วันที่", "นักเรียน", "คอร์ส", "เวลา", "ชั่วโมง", "จำนวนเงิน", "หมายเหตุ"], lines, {5})
    return _bytes(wb)


STATE_TH = {"paid": "จ่ายแล้ว", "partial": "จ่ายบางส่วน", "unpaid": "ยังไม่จ่าย"}


def course_xlsx(rep, school: str) -> bytes:
    wb = Workbook()
    rows = [[r.course, r.students, r.checkins, r.hours, r.earned, r.teacher_pay, r.net] for r in rep.rows]
    t = rep.total
    rows.append(["Total", t.students, t.checkins, t.hours, t.earned, t.teacher_pay, t.net])
    _sheet(wb.active, f"{school} · Revenue by course {thai_date(rep.start)} – {thai_date(rep.end)}",
           ["Course", "Students", "Check-ins", "Hours taught", "Revenue", "Teacher pay", "Net"],
           rows, {4, 5, 6})
    wb.active.title = "Revenue by course"
    return _bytes(wb)


def checkins_xlsx(rep, school: str) -> bytes:
    wb = Workbook()
    rows = [[thai_date(r.date), r.student_code, r.nickname, r.course_name, r.teacher_name or "", r.hours,
             r.units if r.kind == "package" else "", r.amount, STATE_TH[r.pay_state]] for r in rep.rows]
    rows.append(["Total", "", "", "", "", "", "", rep.total, ""])
    _sheet(wb.active, f"{school} · Check-in revenue {thai_date(rep.start)} – {thai_date(rep.end)}",
           ["Date", "Code", "Student", "Course", "Teacher", "Hours", "Units", "Amount", "Payment"], rows, {7})
    wb.active.title = "Check-ins"
    return _bytes(wb)
