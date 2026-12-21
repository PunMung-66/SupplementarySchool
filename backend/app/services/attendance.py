"""Attendance business rules: QR scan, manual check-in, audited edits, forgotten check-outs."""

from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from ..config import settings
from ..errors import Forbidden, Gone, Invalid, NotFound, Conflict
from ..models import Attendance, AttendanceEdit, AttendanceMethod, AttendanceStatus, Student, StudentStatus
from ..repositories.attendance import AttendanceRepository
from ..repositories.cards import CardRepository
from ..repositories.students import StudentRepository
from ..schemas import AttendanceEditIn, AttendanceEditOut, AttendanceOut, ManualAttendanceIn
from ..timeutil import iso_utc, local_date, to_utc

EDITABLE = ("status", "check_in_at", "check_out_at", "billable_hours", "note")


def round_half_hours(delta: timedelta) -> Decimal:
    """Duration rounded to the nearest 0.5 hour (half-up): 1h14m -> 1.0, 1h15m -> 1.5."""
    seconds = max(Decimal(int(delta.total_seconds())), Decimal(0))
    halves = (seconds / Decimal(1800)).quantize(Decimal(1), rounding=ROUND_HALF_UP)
    return (halves / 2).quantize(Decimal("0.01"))


def is_forgot_checkout(rec: Attendance, today: date) -> bool:
    return (
        rec.status == AttendanceStatus.present.value
        and rec.check_in_at is not None
        and rec.check_out_at is None
        and rec.attend_date < today
    )


def fmt_value(v) -> str | None:
    """String form used in the attendance_edits audit table."""
    if v is None:
        return None
    if isinstance(v, datetime):
        return iso_utc(v)
    if isinstance(v, Decimal):
        return format(v.normalize(), "f")
    return str(v)


def count_by_status(records: list[Attendance], today: date) -> dict[str, int]:
    out = {"present": 0, "leave": 0, "absent": 0, "forgot_checkout": 0}
    for r in records:
        if r.status in out:
            out[r.status] += 1
        if is_forgot_checkout(r, today):
            out["forgot_checkout"] += 1
    return out


def _validate_times(status: str, check_in: datetime | None, check_out: datetime | None) -> None:
    if status == AttendanceStatus.present.value and check_in is None:
        raise Invalid("สถานะ 'มาเรียน' ต้องมีเวลาเข้า")
    if check_out is not None and check_in is None:
        raise Invalid("มีเวลาออกแต่ไม่มีเวลาเข้า")
    if check_in and check_out and check_out < check_in:
        raise Invalid("เวลาออกต้องไม่ก่อนเวลาเข้า")


class AttendanceService:
    def __init__(self, attendance: AttendanceRepository, students: StudentRepository, cards: CardRepository):
        self.attendance = attendance
        self.students = students
        self.cards = cards

    # ---------- output helpers ----------
    def to_out(self, rec: Attendance, today: date, student: Student | None = None, edited: bool | None = None) -> AttendanceOut:
        student = student or self.students.get(rec.student_id)
        out = AttendanceOut.model_validate(rec)
        out.forgot_checkout = is_forgot_checkout(rec, today)
        out.edited = edited if edited is not None else bool(self.attendance.edited_ids([rec.id]))
        if student:
            out.student_code = student.student_code
            out.student_nickname = student.nickname
            out.student_name = f"{student.first_name} {student.last_name or ''}".strip()
        return out

    def records_out(self, records: list[Attendance], today: date) -> list[AttendanceOut]:
        students = self.students.by_ids({r.student_id for r in records})
        edited = self.attendance.edited_ids([r.id for r in records])
        return [self.to_out(r, today, students.get(r.student_id), r.id in edited) for r in records]

    def get(self, attendance_id: int) -> Attendance:
        rec = self.attendance.get(attendance_id)
        if rec is None:
            raise NotFound("ไม่พบรายการ")
        return rec

    def by_date(self, day: date) -> list[Attendance]:
        return self.attendance.in_range(day, day + timedelta(days=1))

    def forgotten_checkouts(self, today: date) -> list[Attendance]:
        """'Auto close' rule: records from previous days that were checked in but never
        checked out are left open (we don't guess the time) and flagged 'ลืมสแกนออก'
        so staff can fix them with an audited edit."""
        return self.attendance.open_before(today)

    def _log(self, rec: Attendance, field: str, old, new, reason: str, user_id: int, now: datetime) -> None:
        self.attendance.add_edit(AttendanceEdit(
            attendance_id=rec.id, field=field, old_value=fmt_value(old), new_value=fmt_value(new),
            reason=reason, edited_by=user_id, edited_at=now,
        ))

    # ---------- scan ----------
    def scan(self, qr_token: str, user_id: int, now: datetime) -> tuple[str, str, Student, Attendance]:
        card = self.cards.by_token(qr_token.strip())
        if card is None:
            raise NotFound("ไม่พบบัตรนี้ในระบบ")
        if card.revoked_at is not None:
            raise Gone("บัตรนี้ถูกยกเลิกแล้ว กรุณาใช้บัตรใบใหม่")
        student = self.students.get(card.student_id)
        if student is None or student.status != StudentStatus.active.value:
            raise Forbidden("นักเรียนคนนี้ไม่ได้อยู่ในสถานะใช้งาน")

        today = local_date(now)
        rec = self.attendance.day_record(student.id, today)
        hello = f"เช็คอินแล้ว สวัสดี {student.nickname}"

        if rec is None:
            rec = self.attendance.save(Attendance(
                student_id=student.id, attend_date=today, status=AttendanceStatus.present.value,
                method=AttendanceMethod.qr.value, check_in_at=now, created_by=user_id, created_at=now,
            ))
            return "check_in", hello, student, rec

        if rec.status != AttendanceStatus.present.value or rec.check_in_at is None:
            # was marked leave/absent but the student showed up: convert to present (audited)
            reason = "สแกนบัตรเข้าเรียน (เดิมบันทึกเป็นลา/ขาด)"
            self._log(rec, "status", rec.status, AttendanceStatus.present.value, reason, user_id, now)
            self._log(rec, "check_in_at", rec.check_in_at, now, reason, user_id, now)
            rec.status = AttendanceStatus.present.value
            rec.check_in_at = now
            return "check_in", hello, student, self.attendance.save(rec)

        last_scan = rec.check_out_at or rec.check_in_at
        if now - last_scan < timedelta(seconds=settings.duplicate_scan_seconds):
            return "duplicate", "สแกนซ้ำ ระบบบันทึกไว้แล้ว", student, rec
        if rec.check_out_at is not None:
            return "already_checked_out", f"{student.nickname} สแกนออกไปแล้ววันนี้", student, rec

        rec.check_out_at = now
        rec.billable_hours = round_half_hours(now - rec.check_in_at)
        return "check_out", f"เช็คเอาท์แล้ว บ๊ายบาย {student.nickname}", student, self.attendance.save(rec)

    # ---------- manual ----------
    def manual_checkin(self, data: ManualAttendanceIn, user_id: int, now: datetime) -> Attendance:
        student = self.students.get(data.student_id)
        if student is None:
            raise NotFound("ไม่พบนักเรียน")
        if data.attend_date > local_date(now):
            raise Invalid("ไม่สามารถบันทึกล่วงหน้าได้")
        if self.attendance.day_record(student.id, data.attend_date) is not None:
            raise Conflict("มีบันทึกของนักเรียนคนนี้ในวันนั้นแล้ว กรุณาแก้ไขรายการเดิม")

        present = data.status == AttendanceStatus.present.value
        check_in = to_utc(data.check_in_at) if present and data.check_in_at else None
        check_out = to_utc(data.check_out_at) if present and data.check_out_at else None
        _validate_times(data.status, check_in, check_out)
        hours = data.billable_hours
        if hours is None and check_in and check_out:
            hours = round_half_hours(check_out - check_in)
        return self.attendance.save(Attendance(
            student_id=student.id, attend_date=data.attend_date, status=data.status,
            method=AttendanceMethod.manual.value, check_in_at=check_in, check_out_at=check_out,
            billable_hours=hours if present else None, note=data.note, created_by=user_id, created_at=now,
        ))

    # ---------- edit ----------
    def edit(self, attendance_id: int, data: AttendanceEditIn, user_id: int, now: datetime) -> Attendance:
        """Apply an edit; every changed field writes one attendance_edits row with old/new values."""
        rec = self.get(attendance_id)
        provided = data.model_fields_set - {"reason"}
        new = {f: getattr(rec, f) for f in EDITABLE}
        for f in provided:
            v = getattr(data, f)
            if f in ("check_in_at", "check_out_at") and v is not None:
                v = to_utc(v)
            elif f == "billable_hours" and v is not None:
                v = Decimal(v).quantize(Decimal("0.01"))
            elif f == "note" and isinstance(v, str):
                v = v.strip() or None
            new[f] = v

        if "status" in provided and new["status"] != AttendanceStatus.present.value:
            new["check_in_at"] = new["check_out_at"] = new["billable_hours"] = None  # leave/absent carry no time
        times_changed = new["check_in_at"] != rec.check_in_at or new["check_out_at"] != rec.check_out_at
        if times_changed and "billable_hours" not in provided and new["check_in_at"] and new["check_out_at"]:
            new["billable_hours"] = round_half_hours(new["check_out_at"] - new["check_in_at"])
        _validate_times(new["status"], new["check_in_at"], new["check_out_at"])

        changed = [f for f in EDITABLE if fmt_value(new[f]) != fmt_value(getattr(rec, f))]
        if not changed:
            raise Invalid("ไม่มีข้อมูลที่เปลี่ยนแปลง")
        for f in changed:
            self._log(rec, f, getattr(rec, f), new[f], data.reason, user_id, now)
            setattr(rec, f, new[f])
        return self.attendance.save(rec)

    def edit_history(self, attendance_id: int) -> list[AttendanceEditOut]:
        self.get(attendance_id)
        out = []
        for edit_row, name in self.attendance.edits_with_editor(attendance_id):
            o = AttendanceEditOut.model_validate(edit_row)
            o.edited_by_name = name
            out.append(o)
        return out
