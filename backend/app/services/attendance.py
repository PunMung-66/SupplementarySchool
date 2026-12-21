"""Attendance business rules: QR scan, manual check-in, audited edits, forgotten check-outs."""

from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from ..config import settings
from ..errors import Forbidden, Gone, Invalid, NotFound, Conflict
from ..models import Attendance, AttendanceEdit, AttendanceMethod, AttendanceStatus, Student, StudentStatus
from ..repositories.attendance import AttendanceRepository
from ..repositories.cards import CardRepository
from ..repositories.students import StudentRepository
from ..schemas import AttendanceEditIn, AttendanceEditOut, AttendanceOut, EnrollmentOut, ManualAttendanceIn
from .quota import QuotaService
from .schedule import ScheduleService
from ..timeutil import iso_utc, local_date, to_local, to_utc

EDITABLE = ("status", "check_in_at", "check_out_at", "billable_hours", "note", "enrollment_id", "fee", "makeup_for_id",
            "teacher_id")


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
    def __init__(self, attendance: AttendanceRepository, students: StudentRepository, cards: CardRepository,
                 quota: QuotaService, schedule: ScheduleService | None = None):
        self.attendance = attendance
        self.students = students
        self.cards = cards
        self.quota = quota
        self.schedule = schedule

    def _link(self, rec: Attendance) -> None:
        if self.schedule is not None:
            self.schedule.link(rec)

    def _check_teacher(self, teacher_id: int) -> None:
        if self.schedule is None or self.schedule.teachers.get(teacher_id) is None:
            raise NotFound("ไม่พบครู")

    def _choose_package(self, student_id: int, day: date, now: datetime, exclude: set[int] = frozenset()):
        """Usable package for this visit. Prefers a package whose class has a session today
        (closest to the current time, not-yet-finished first); else the soonest-expiring one."""
        usable = self.quota.usable(student_id, day, exclude)
        if not usable or self.schedule is None:
            return usable[0] if usable else None
        local_now = to_local(now)
        minutes_now = local_now.hour * 60 + local_now.minute
        best = None
        for e in usable:
            s = self.schedule.session_for(e.class_id, day)
            if s is None:
                continue
            start = s.start_time.hour * 60 + s.start_time.minute
            end = s.end_time.hour * 60 + s.end_time.minute
            key = (minutes_now >= end, abs(minutes_now - start))
            if best is None or key < best[0]:
                best = (key, e)
        return best[1] if best else usable[0]

    # ---------- output helpers ----------
    def to_out(self, rec: Attendance, now: datetime, student: Student | None = None, edited: bool | None = None,
               packages: dict[int, EnrollmentOut] | None = None) -> AttendanceOut:
        student = student or self.students.get(rec.student_id)
        out = AttendanceOut.model_validate(rec)
        out.forgot_checkout = is_forgot_checkout(rec, local_date(now))
        out.edited = edited if edited is not None else bool(self.attendance.edited_ids([rec.id]))
        if student:
            out.student_code = student.student_code
            out.student_nickname = student.nickname
            out.student_name = f"{student.first_name} {student.last_name or ''}".strip()
        if rec.enrollment_id is not None:
            if packages is None:
                packages = self.quota.describe_ids({rec.enrollment_id}, now)
            if pkg := packages.get(rec.enrollment_id):
                out.course_name, out.quota_unit = pkg.course_name, pkg.quota_unit
                out.quota_remaining, out.quota_status = pkg.remaining, pkg.status
        return out

    def records_out(self, records: list[Attendance], now: datetime) -> list[AttendanceOut]:
        students = self.students.by_ids({r.student_id for r in records})
        edited = self.attendance.edited_ids([r.id for r in records])
        packages = self.quota.describe_ids({r.enrollment_id for r in records if r.enrollment_id}, now)
        return [self.to_out(r, now, students.get(r.student_id), r.id in edited, packages) for r in records]

    def quota_info(self, rec: Attendance, now: datetime) -> tuple[EnrollmentOut | None, list[str]]:
        """The package used by this attendance (if any) and warnings to show staff."""
        if rec.enrollment_id is None:
            has_any = bool(self.quota.enrollments.for_student(rec.student_id))
            return None, ["ไม่ได้ตัดแพ็กเกจ (ไม่มีแพ็กเกจที่ใช้ได้ / จ่ายรายครั้ง)" if has_any else "ไม่มีแพ็กเกจ (จ่ายรายครั้ง)"]
        pkg = self.quota.describe_ids({rec.enrollment_id}, now)[rec.enrollment_id]
        unit = "ครั้ง" if pkg.quota_unit == "session" else "ชม."
        rem = f"{pkg.remaining:g}"
        warn = {
            "low": [f"โควตาใกล้หมด เหลือ {rem} {unit}"],
            "used_up": [f"โควตาหมดแล้ว (คงเหลือ {rem} {unit})"],
            "expired": ["แพ็กเกจหมดอายุแล้ว"],
        }.get(pkg.status, [])
        if pkg.uncovered_units > 0:  # FIFO: the newest class is the first one not covered by payment
            warn.append(f"ครั้งนี้ยังไม่ได้ชำระเงิน (ใช้เกินยอดที่จ่าย {pkg.uncovered_units:g} {unit} · ค้าง {pkg.outstanding:,.0f} บาท)")
        return pkg, warn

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
            reason=reason or "-", edited_by=user_id, edited_at=now,
        ))

    # ---------- scan ----------
    def _check_in(self, student: Student, day: date, user_id: int, now: datetime, enrollment_id: int | None) -> Attendance:
        rec = Attendance(
            student_id=student.id, attend_date=day, status=AttendanceStatus.present.value,
            method=AttendanceMethod.qr.value, check_in_at=now, enrollment_id=enrollment_id,
            created_by=user_id, created_at=now,
        )
        self._link(rec)
        self.attendance.add(rec)
        self.attendance.flush()
        self.quota.sync_attendance(rec, user_id, now)
        return self.attendance.save(rec)

    def scan(self, qr_token: str | None, user_id: int, now: datetime, student_id: int | None = None,
             student_code: str | None = None) -> tuple[str, str, Student, Attendance]:
        """Check in / out by card QR token, or by student (id or code) when the card is not at hand."""
        if qr_token:
            card = self.cards.by_token(qr_token.strip())
            if card is None:
                raise NotFound("ไม่พบบัตรนี้ในระบบ")
            if card.revoked_at is not None:
                raise Gone("บัตรนี้ถูกยกเลิกแล้ว กรุณาใช้บัตรใบใหม่")
            student = self.students.get(card.student_id)
        elif student_id is not None:
            student = self.students.get(student_id)
        else:
            student = self.students.by_code((student_code or "").strip().upper())
        if student is None and not qr_token:
            raise NotFound("ไม่พบนักเรียนรหัสนี้")
        if student is None or student.status != StudentStatus.active.value:
            raise Forbidden("นักเรียนคนนี้ไม่ได้อยู่ในสถานะใช้งาน")

        today = local_date(now)
        hello = f"เช็คอินแล้ว สวัสดี {student.nickname}"
        window = timedelta(seconds=settings.duplicate_scan_seconds)
        records = self.attendance.day_records(student.id, today)
        present = [r for r in records if r.status == AttendanceStatus.present.value and r.check_in_at]

        if not records:
            pkg = self._choose_package(student.id, today, now)
            return "check_in", hello, student, self._check_in(student, today, user_id, now, pkg.id if pkg else None)

        if not present:
            # was marked leave/absent but the student showed up: convert to present (audited)
            rec = records[-1]
            reason = "สแกนบัตรเข้าเรียน (เดิมบันทึกเป็นลา/ขาด)"
            self._log(rec, "status", rec.status, AttendanceStatus.present.value, reason, user_id, now)
            self._log(rec, "check_in_at", rec.check_in_at, now, reason, user_id, now)
            rec.status = AttendanceStatus.present.value
            rec.check_in_at = now
            self._link(rec)
            self.quota.sync_attendance(rec, user_id, now)
            return "check_in", hello, student, self.attendance.save(rec)

        open_recs = [r for r in present if r.check_out_at is None]
        if open_recs:
            rec = open_recs[-1]
            if now - rec.check_in_at < window:
                return "duplicate", "สแกนซ้ำ ระบบบันทึกไว้แล้ว", student, rec
            rec.check_out_at = now
            rec.billable_hours = round_half_hours(now - rec.check_in_at)
            self.quota.sync_attendance(rec, user_id, now)
            return "check_out", f"เช็คเอาท์แล้ว บ๊ายบาย {student.nickname}", student, self.attendance.save(rec)

        last = max(present, key=lambda r: r.check_out_at)
        if now - last.check_out_at < window:
            return "duplicate", "สแกนซ้ำ ระบบบันทึกไว้แล้ว", student, last
        # another class today with a different package? -> new check-in for it
        used = {r.enrollment_id for r in records if r.enrollment_id is not None}
        if used and (pkg := self._choose_package(student.id, today, now, exclude=used)):
            return "check_in", f"{hello} (คอร์สถัดไป)", student, self._check_in(student, today, user_id, now, pkg.id)
        return "already_checked_out", f"{student.nickname} สแกนออกไปแล้ววันนี้", student, last

    # ---------- manual ----------
    def _validate_makeup(self, rec_student_id: int, makeup_for_id: int, self_id: int | None = None) -> Attendance:
        leave = self.attendance.get(makeup_for_id)
        if leave is None or leave.student_id != rec_student_id or leave.id == self_id:
            raise Invalid("รายการลาที่จะชดเชยไม่ถูกต้อง")
        if leave.status != AttendanceStatus.leave.value:
            raise Invalid("ชดเชยได้เฉพาะรายการที่ลา")
        existing = self.attendance.makeup_of(leave.id)
        if existing is not None and existing.id != self_id:
            raise Conflict("รายการลานี้ถูกชดเชยไปแล้ว")
        return leave

    def _check_day_conflict(self, student_id: int, day: date, enrollment_id: int | None, self_id: int | None = None) -> None:
        for r in self.attendance.day_records(student_id, day):
            if r.id != self_id and r.enrollment_id == enrollment_id:
                raise Conflict("มีบันทึกของนักเรียนคนนี้ในวันนั้น (แพ็กเกจเดียวกัน) แล้ว กรุณาแก้ไขรายการเดิม")

    def manual_checkin(self, data: ManualAttendanceIn, user_id: int, now: datetime) -> Attendance:
        student = self.students.get(data.student_id)
        if student is None:
            raise NotFound("ไม่พบนักเรียน")
        if data.attend_date > local_date(now):
            raise Invalid("ไม่สามารถบันทึกล่วงหน้าได้")

        present = data.status == AttendanceStatus.present.value
        leave = None
        if data.makeup_for_id is not None:
            if not present:
                raise Invalid("รายการชดเชยต้องเป็นสถานะ 'มาเรียน'")
            leave = self._validate_makeup(student.id, data.makeup_for_id)

        if data.no_package:
            enrollment_id = None
        elif data.enrollment_id is not None:
            enrollment_id = self.quota.check_belongs(data.enrollment_id, student.id).id
        elif leave is not None and leave.enrollment_id is not None:
            enrollment_id = leave.enrollment_id
        else:
            used = {r.enrollment_id for r in self.attendance.day_records(student.id, data.attend_date) if r.enrollment_id}
            at = to_utc(data.check_in_at) if data.check_in_at else now
            pkg = self._choose_package(student.id, data.attend_date, at, exclude=used)
            enrollment_id = pkg.id if pkg else None
        self._check_day_conflict(student.id, data.attend_date, enrollment_id)

        check_in = to_utc(data.check_in_at) if present and data.check_in_at else None
        check_out = to_utc(data.check_out_at) if present and data.check_out_at else None
        _validate_times(data.status, check_in, check_out)
        hours = data.billable_hours
        if hours is None and check_in and check_out:
            hours = round_half_hours(check_out - check_in)
        rec = Attendance(
            student_id=student.id, attend_date=data.attend_date, status=data.status,
            method=AttendanceMethod.manual.value, check_in_at=check_in, check_out_at=check_out,
            billable_hours=hours if present else None, note=data.note, fee=data.fee,
            enrollment_id=enrollment_id, makeup_for_id=leave.id if leave else None,
            created_by=user_id, created_at=now,
        )
        self._link(rec)
        if data.teacher_id is not None and rec.session_id is None:
            self._check_teacher(data.teacher_id)
            rec.teacher_id = data.teacher_id
        self.attendance.add(rec)
        self.attendance.flush()
        self.quota.sync_attendance(rec, user_id, now)
        return self.attendance.save(rec)

    def mark_for_session(self, session_id: int, student_id: int, status: str, note: str | None,
                         user_id: int, now: datetime) -> Attendance:
        """Record that a student did not attend a session (absent / leave), using their package for that class."""
        if self.schedule is None:
            raise Invalid("ระบบตารางเรียนไม่พร้อมใช้งาน")
        s = self.schedule.get_session(session_id)
        enr = self.schedule.enrollment_for(s, student_id)
        rec = self.manual_checkin(ManualAttendanceIn(
            student_id=student_id, attend_date=s.session_date, status=status, note=note,
            enrollment_id=enr.id if enr else None, no_package=enr is None,
        ), user_id, now)
        if rec.session_id != s.id:  # one-off session, or package not tied to the class
            rec.session_id, rec.teacher_id = s.id, s.teacher_id
            rec = self.attendance.save(rec)
        return rec

    def makeup_candidates(self, student_id: int) -> list[Attendance]:
        if self.students.get(student_id) is None:
            raise NotFound("ไม่พบนักเรียน")
        return self.attendance.leaves_without_makeup(student_id)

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
            elif f == "fee" and v is not None:
                v = Decimal(v).quantize(Decimal("0.01"))
            elif f == "note" and isinstance(v, str):
                v = v.strip() or None
            new[f] = v

        if "enrollment_id" in provided and new["enrollment_id"] is not None:
            self.quota.check_belongs(new["enrollment_id"], rec.student_id)
        if new["enrollment_id"] != rec.enrollment_id:
            self._check_day_conflict(rec.student_id, rec.attend_date, new["enrollment_id"], rec.id)
        if "teacher_id" in provided and new["teacher_id"] != rec.teacher_id:
            if rec.session_id is not None and "enrollment_id" not in provided:
                raise Invalid("รายการนี้ผูกกับคาบเรียนแล้ว ให้เปลี่ยนครูที่คาบเรียนแทน")
            if new["teacher_id"] is not None:
                self._check_teacher(new["teacher_id"])
        if new["makeup_for_id"] is not None and new["makeup_for_id"] != rec.makeup_for_id:
            self._validate_makeup(rec.student_id, new["makeup_for_id"], rec.id)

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
        if "enrollment_id" in changed:
            self._link(rec)
        self.quota.sync_attendance(rec, user_id, now, note="แก้ไขการเช็คชื่อ" + (f": {data.reason}" if data.reason else ""))
        return self.attendance.save(rec)

    def delete(self, attendance_id: int, user_id: int, now: datetime) -> None:
        """Remove a check-in record. Quota it used is given back with compensating ledger rows
        (the ledger stays append-only; its rows just lose the link to the deleted record)."""
        rec = self.get(attendance_id)
        rec.enrollment_id = None
        self.quota.sync_attendance(rec, user_id, now, note=f"ลบการเช็คชื่อวันที่ {rec.attend_date:%d/%m/%Y}")
        self.attendance.flush()
        self.attendance.delete_record(rec)

    def edit_history(self, attendance_id: int) -> list[AttendanceEditOut]:
        self.get(attendance_id)
        out = []
        for edit_row, name in self.attendance.edits_with_editor(attendance_id):
            o = AttendanceEditOut.model_validate(edit_row)
            o.edited_by_name = name
            out.append(o)
        return out
