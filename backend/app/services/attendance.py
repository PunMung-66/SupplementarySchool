"""Attendance business rules: QR scan, manual check-in, audited edits, forgotten check-outs.

The check-in decides money (Phase 7): each check-in says which package it uses, or that it is
pay-per-visit (a fee), and which teacher taught it. The timetable is not used here.
- A scan always records the visit at once. No usable package -> pay-per-visit; exactly one -> that one;
  several -> "course not chosen yet" (unassigned) until staff pick one on the result card or the dashboard.
- Quota is deducted only while a package is assigned; switching moves it with compensating ledger rows.
- Pay-per-visit fee defaults to the per-hour visit rate (Settings) x billable hours; staff can change it.
- A course never goes below 0: hours beyond what is left are "overflow" and are charged per visit
  (visit rate x overflow hours, in attendance.fee). Derived: recomputed whenever the check-in changes,
  so fixing a late check-in time that fits the course again removes the per-visit part.
- Per-visit charges are unpaid until paid (Payments page / "Paid" tick); see PaymentService.
- Teacher: picked by staff at each check-in. None = the school teaches it (no teacher pay).
  "Multiple teachers": the check-in lists who taught which part (attendance_teachers); teacher pay comes from
  those parts, quota and revenue still from the whole check-in.
- The same course can be checked in more than once a day (09-11 and 16-18): each visit is its own check-in.
  Two check-ins of one student must not overlap in time.
"""

from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from ..config import settings
from ..errors import Forbidden, Gone, Invalid, NotFound, Conflict
from ..models import Attendance, AttendanceEdit, AttendanceMethod, AttendanceStatus, AttendanceTeacher, Student, StudentStatus
from ..repositories.attendance import AttendanceRepository
from ..repositories.cards import CardRepository
from ..repositories.schedule import TeacherRepository
from ..repositories.students import StudentRepository
from ..schemas import AttendanceEditIn, AttendanceEditOut, AttendanceOut, EnrollmentOut, ManualAttendanceIn, TeacherPartIn, TeacherPartOut
from .quota import QuotaService
from ..timeutil import iso_utc, local_date, thai_date, to_local, to_utc

EDITABLE = ("status", "check_in_at", "check_out_at", "billable_hours", "deduct_hours", "note", "enrollment_id", "pay_per_visit", "fee",
            "makeup_for_id", "teacher_id", "attend_date")


def is_unassigned(rec: Attendance) -> bool:
    return rec.status == AttendanceStatus.present.value and rec.enrollment_id is None and not rec.pay_per_visit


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
    if status == AttendanceStatus.leave.value and (check_in is None or check_out is None):
        raise Invalid("การลาต้องใส่ช่วงเวลาที่ลา (เวลาเริ่ม และเวลาจบ)")
    if status != AttendanceStatus.present.value and (check_in is None) != (check_out is None):
        raise Invalid("ช่วงเวลาที่ลา ต้องมีทั้งเวลาเริ่มและเวลาจบ")
    if check_out is not None and check_in is None:
        raise Invalid("มีเวลาออกแต่ไม่มีเวลาเข้า")
    if check_in and check_out and check_out < check_in:
        raise Invalid("เวลาออกต้องไม่ก่อนเวลาเข้า")


def parts_summary(parts: list[AttendanceTeacher]) -> str | None:
    """Audit-log form of the teacher parts: "teacher_id@HH:MM-HH:MM; ..." (None = one teacher)."""
    if not parts:
        return None
    return "; ".join(f"{p.teacher_id}@{to_local(p.start_at):%H:%M}-{to_local(p.end_at):%H:%M}" for p in parts)


def _span(rec: Attendance) -> tuple[datetime, datetime] | None:
    """The time a record takes (an open check-in = one minute from its check-in), None = no time."""
    if rec.check_in_at is None:
        return None
    return rec.check_in_at, rec.check_out_at or rec.check_in_at + timedelta(minutes=1)


class AttendanceService:
    def __init__(self, attendance: AttendanceRepository, students: StudentRepository, cards: CardRepository,
                 quota: QuotaService, teachers: TeacherRepository | None = None, settings=None):
        self.attendance = attendance
        self.students = students
        self.cards = cards
        self.quota = quota
        self.teachers = teachers
        self.settings = settings  # SettingsService: pay-per-visit rate

    def _auto_fee(self, rec: Attendance) -> None:
        """Pay-per-visit without a fee yet: rate x billable hours, once the hours are known."""
        if rec.pay_per_visit and rec.fee is None and rec.billable_hours and self.settings is not None:
            rec.fee = (self.settings.visit_rate() * Decimal(rec.billable_hours)).quantize(Decimal("0.01"))

    def _check_teacher(self, teacher_id: int) -> None:
        t = self.teachers.get(teacher_id) if self.teachers is not None else None
        if t is None or t.is_archived:
            raise NotFound("ไม่พบครู")

    def _sync(self, rec: Attendance, user_id: int, now: datetime, note: str | None = None) -> None:
        """Book the course use and derive the per-visit part of a course check-in (overflow)."""
        over = self.quota.sync_attendance(rec, user_id, now, note)
        if rec.enrollment_id is None:
            rec.overflow_hours = None
            return
        hours = None
        if over > 0 and rec.billable_hours is not None:
            unit = self.quota.courses.get(self.quota.get(rec.enrollment_id).course_id).quota_unit
            hours = Decimal(over) if unit == "hour" else Decimal(rec.billable_hours)
        rec.overflow_hours = hours
        rate = self.settings.visit_rate() if self.settings is not None else Decimal(0)
        rec.fee = (rate * hours).quantize(Decimal("0.01")) if hours else None

    # ---------- several teachers in one check-in ----------
    def _build_parts(self, parts_in: list[TeacherPartIn], status: str, check_in: datetime | None,
                     check_out: datetime | None) -> list[AttendanceTeacher]:
        """Validate the teacher parts against the check-in's times: inside check-in..check-out, no overlaps
        (gaps are fine: nobody is paid for them)."""
        if not parts_in:
            return []
        if status != AttendanceStatus.present.value:
            raise Invalid("ครูหลายคนใส่ได้เฉพาะสถานะ 'มาเรียน'")
        parts = []
        for p in parts_in:
            self._check_teacher(p.teacher_id)
            start, end = to_utc(p.start_at), to_utc(p.end_at)
            if end <= start:
                raise Invalid("ช่วงเวลาของครู: เวลาจบต้องหลังเวลาเริ่ม")
            if check_in is None or start < check_in or (check_out is not None and end > check_out):
                raise Invalid("ช่วงเวลาของครูแต่ละคนต้องอยู่ในเวลาเข้า–ออกของเช็คอินนี้")
            parts.append(AttendanceTeacher(attendance_id=0, teacher_id=p.teacher_id, start_at=start, end_at=end))
        parts.sort(key=lambda x: x.start_at)
        for a, b in zip(parts, parts[1:]):
            if b.start_at < a.end_at:
                raise Invalid("ช่วงเวลาของครูซ้อนกัน: แต่ละช่วงต้องไม่ทับกัน (เว้นช่วงพักได้)")
        return parts

    @staticmethod
    def _copy_parts(parts: list[AttendanceTeacher], shift: timedelta = timedelta(0)) -> list[AttendanceTeacher]:
        return [AttendanceTeacher(attendance_id=0, teacher_id=p.teacher_id, start_at=p.start_at + shift, end_at=p.end_at + shift)
                for p in parts]

    def parts(self, attendance_id: int) -> list[AttendanceTeacher]:
        return self.attendance.parts_of({attendance_id}).get(attendance_id, [])

    def _check_overlap(self, student_id: int, day: date, check_in: datetime | None, check_out: datetime | None,
                       enrollment_id: int | None, self_id: int | None = None) -> None:
        """One student can't be in two check-ins at the same time (the same course twice a day is fine).
        Records without times: one per course a day, as before."""
        mine = _span(Attendance(student_id=student_id, attend_date=day, status="", method="", created_by=0,
                                check_in_at=check_in, check_out_at=check_out))
        for r in self.attendance.day_records(student_id, day):
            if r.id == self_id:
                continue
            other = _span(r)
            if mine is None or other is None:
                if mine is None and other is None and r.enrollment_id == enrollment_id:
                    raise Conflict("มีบันทึกของนักเรียนคนนี้ในวันนั้น (คอร์สเดียวกัน ไม่มีเวลา) แล้ว กรุณาแก้ไขรายการเดิม")
                continue
            if mine[0] < other[1] and other[0] < mine[1]:
                end = f"{to_local(r.check_out_at):%H:%M}" if r.check_out_at else "ยังไม่สแกนออก"
                raise Conflict(f"เวลาซ้อนกับเช็คชื่ออื่นของนักเรียนคนนี้ในวันนั้น ({to_local(r.check_in_at):%H:%M}–{end}) "
                               "กรุณาแก้เวลา หรือแก้รายการเดิม")

    def unassigned(self) -> list[Attendance]:
        return self.attendance.unassigned()

    # ---------- output helpers ----------
    def _teacher_names(self, ids: set[int]) -> dict[int, str]:
        return {t.id: t.name for t in self.teachers.by_ids(ids).values()} if self.teachers is not None and ids else {}

    def to_out(self, rec: Attendance, now: datetime, student: Student | None = None, edited: bool | None = None,
               packages: dict[int, EnrollmentOut] | None = None, teachers: dict[int, str] | None = None,
               fee_paid: dict[int, Decimal] | None = None, parts: list[AttendanceTeacher] | None = None) -> AttendanceOut:
        student = student or self.students.get(rec.student_id)
        out = AttendanceOut.model_validate(rec)
        out.forgot_checkout = is_forgot_checkout(rec, local_date(now))
        out.unassigned = is_unassigned(rec)
        out.edited = edited if edited is not None else bool(self.attendance.edited_ids([rec.id]))
        parts = parts if parts is not None else (self.parts(rec.id) if rec.id else [])
        if rec.teacher_id is not None or parts:
            ids = {rec.teacher_id} | {p.teacher_id for p in parts}
            teachers = teachers if teachers is not None else self._teacher_names({i for i in ids if i})
            out.teacher_name = teachers.get(rec.teacher_id)
        if parts:
            out.teachers = [TeacherPartOut(teacher_id=p.teacher_id, teacher_name=teachers.get(p.teacher_id), start_at=p.start_at,
                                           end_at=p.end_at, hours=float(round_half_hours(p.end_at - p.start_at))) for p in parts]
            out.teacher_name = ", ".join(dict.fromkeys(t.teacher_name or "?" for t in out.teachers))
        if student:
            out.student_code = student.student_code
            out.student_nickname = student.nickname
            out.student_name = f"{student.first_name} {student.last_name or ''}".strip()
        if rec.fee is not None and Decimal(rec.fee) > 0:
            paid = Decimal(fee_paid.get(rec.id, 0) if fee_paid is not None else
                           (self.quota.payments.visit_paid_totals({rec.id}).get(rec.id, 0) if self.quota.payments else 0))
            out.fee_paid = float(paid)
            out.fee_state = "paid" if paid >= Decimal(rec.fee) else ("partial" if paid > 0 else "unpaid")
        if rec.enrollment_id is not None:
            if packages is None:
                packages = self.quota.describe_ids({rec.enrollment_id}, now)
            if pkg := packages.get(rec.enrollment_id):
                out.course_name, out.quota_unit = pkg.course_name, pkg.quota_unit
                out.no_makeup = pkg.no_makeup
                out.quota_remaining, out.quota_status = pkg.remaining, pkg.status
        return out

    def records_out(self, records: list[Attendance], now: datetime) -> list[AttendanceOut]:
        students = self.students.by_ids({r.student_id for r in records})
        edited = self.attendance.edited_ids([r.id for r in records])
        packages = self.quota.describe_ids({r.enrollment_id for r in records if r.enrollment_id}, now)
        parts = self.attendance.parts_of({r.id for r in records})
        teachers = self._teacher_names({r.teacher_id for r in records if r.teacher_id}
                                       | {p.teacher_id for ps in parts.values() for p in ps})
        fee_paid = self.quota.payments.visit_paid_totals({r.id for r in records if r.fee}) if self.quota.payments else {}
        return [self.to_out(r, now, students.get(r.student_id), r.id in edited, packages, teachers, fee_paid, parts.get(r.id, []))
                for r in records]

    def quota_info(self, rec: Attendance, now: datetime) -> tuple[EnrollmentOut | None, list[str]]:
        """The package used by this attendance (if any) and warnings to show staff."""
        if rec.enrollment_id is None:
            if is_unassigned(rec):
                return None, ["ยังไม่ระบุคอร์ส: เลือกคอร์สที่จะตัดได้เลย หรือเลือกทีหลังที่หน้า Dashboard"]
            return None, ["จ่ายรายครั้ง (ไม่ตัดแพ็กเกจ)"]
        pkg = self.quota.describe_ids({rec.enrollment_id}, now)[rec.enrollment_id]
        unit = "ครั้ง" if pkg.quota_unit == "session" else "ชม."
        rem = f"{pkg.remaining:g}"
        warn = {
            "low": [f"โควตาใกล้หมด เหลือ {rem} {unit}"],
            "used_up": [f"โควตาหมดแล้ว (คงเหลือ {rem} {unit})"],
            "expired": ["แพ็กเกจหมดอายุแล้ว"],
        }.get(pkg.status, [])
        if rec.overflow_hours:
            warn.append(f"เกินคอร์ส {Decimal(rec.overflow_hours):g} ชม. คิดเป็นรายครั้ง {Decimal(rec.fee or 0):,.0f} บาท (ถ้าเวลาเช็คอินผิด แก้เวลาแล้วระบบคำนวณใหม่)")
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
    def _check_in(self, student: Student, day: date, user_id: int, now: datetime, enrollment_id: int | None,
                  teacher_id: int | None = None, pay_per_visit: bool = False) -> Attendance:
        if teacher_id is not None:
            self._check_teacher(teacher_id)
        rec = Attendance(
            student_id=student.id, attend_date=day, status=AttendanceStatus.present.value,
            method=AttendanceMethod.qr.value, check_in_at=now, enrollment_id=enrollment_id,
            pay_per_visit=pay_per_visit and enrollment_id is None, teacher_id=teacher_id, created_by=user_id, created_at=now,
        )
        self.attendance.add(rec)
        self.attendance.flush()
        self._sync(rec, user_id, now)
        return self.attendance.save(rec)

    def scan(self, qr_token: str | None, user_id: int, now: datetime, student_id: int | None = None,
             student_code: str | None = None, enrollment_id: int | None = None, no_package: bool = False,
             teacher_id: int | None = None) -> tuple[str, str, Student, Attendance | None, list]:
        """Check in / out by card QR token, or by student (id or code) when the card is not at hand.
        Returns (action, message, student, record, options); options = the usable packages (course picker)."""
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
        chosen = enrollment_id is not None or no_package

        usable_today = self.quota.usable(student.id, today)

        def start_new(exclude: set[int], msg: str):
            """New check-in: the package staff chose, else the only usable one not used yet today (else the only
            usable one: the same course again), else pay-per-visit when there is none, else (several) choose later."""
            fresh = [e for e in usable_today if e.id not in exclude]
            ppv = no_package
            if no_package:
                eid = None
            elif enrollment_id is not None:
                eid = self.quota.check_belongs(enrollment_id, student.id).id
            elif len(fresh) == 1:
                eid = fresh[0].id
            elif not fresh and len(usable_today) == 1:
                eid = usable_today[0].id
            else:
                eid, ppv = None, not usable_today
            rec = self._check_in(student, today, user_id, now, eid, teacher_id, ppv)
            return "check_in", msg, student, rec, usable_today

        if not records:
            return start_new(set(), hello)

        if not present:
            # was marked leave/absent but the student showed up: convert to present (audited)
            rec = records[-1]
            reason = "สแกนบัตรเข้าเรียน (เดิมบันทึกเป็นลา/ขาด)"
            self._log(rec, "status", rec.status, AttendanceStatus.present.value, reason, user_id, now)
            self._log(rec, "check_in_at", rec.check_in_at, now, reason, user_id, now)
            rec.status = AttendanceStatus.present.value
            rec.check_in_at = now
            rec.check_out_at = rec.deduct_hours = None
            if rec.teacher_id is None and teacher_id is not None:
                self._check_teacher(teacher_id)
                rec.teacher_id = teacher_id
            self._sync(rec, user_id, now)
            return "check_in", hello, student, self.attendance.save(rec), usable_today

        open_recs = [r for r in present if r.check_out_at is None]
        if open_recs:
            rec = open_recs[-1]
            if now - rec.check_in_at < window:
                return "duplicate", "สแกนซ้ำ ระบบบันทึกไว้แล้ว", student, rec, usable_today
            rec.check_out_at = now
            rec.billable_hours = round_half_hours(now - rec.check_in_at)
            self._auto_fee(rec)
            self._sync(rec, user_id, now)
            return "check_out", f"เช็คเอาท์แล้ว บ๊ายบาย {student.nickname}", student, self.attendance.save(rec), usable_today

        last = max(present, key=lambda r: r.check_out_at)
        if now - last.check_out_at < window and not chosen:
            return "duplicate", "สแกนซ้ำ ระบบบันทึกไว้แล้ว", student, last, usable_today
        # checked out already: a scan now is the next class today (another course, or the same one again)
        used = {r.enrollment_id for r in records if r.enrollment_id is not None}
        return start_new(used, f"{hello} (รอบที่ {len(present) + 1} วันนี้)")

    # ---------- manual ----------
    def _validate_makeup(self, rec_student_id: int, makeup_for_id: int, self_id: int | None = None) -> Attendance:
        leave = self.attendance.get(makeup_for_id)
        if leave is None or leave.student_id != rec_student_id or leave.id == self_id:
            raise Invalid("รายการลาที่จะชดเชยไม่ถูกต้อง")
        if leave.status != AttendanceStatus.leave.value:
            raise Invalid("ชดเชยได้เฉพาะรายการที่ลา")
        if leave.enrollment_id is not None and self.quota.get(leave.enrollment_id).no_makeup:
            raise Invalid("คอร์สนี้เป็นแบบไม่ชดเชย: วันที่ลาถูกนับเป็นการเรียนไปแล้ว")
        existing = self.attendance.makeup_of(leave.id)
        if existing is not None and existing.id != self_id:
            raise Conflict("รายการลานี้ถูกชดเชยไปแล้ว")
        return leave

    def _check_leave_hours(self, status: str, enrollment_id: int | None, hours) -> None:
        """A leave / absence in an hour-based no-make-up course must say which hours it missed."""
        if status == AttendanceStatus.present.value or enrollment_id is None or hours:
            return
        enr = self.quota.get(enrollment_id)
        if enr.no_makeup and self.quota.courses.get(enr.course_id).quota_unit == "hour":
            raise Invalid("คอร์สไม่ชดเชยแบบนับชั่วโมง: กรุณาใส่ช่วงเวลาที่ลา (เริ่ม-จบ) เพื่อหักชั่วโมง")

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

        ppv_auto = False
        if data.no_package:
            enrollment_id = None
        elif data.enrollment_id is not None:
            enrollment_id = self.quota.check_belongs(data.enrollment_id, student.id).id
        elif leave is not None and leave.enrollment_id is not None:
            enrollment_id = leave.enrollment_id
        else:
            used = {r.enrollment_id for r in self.attendance.day_records(student.id, data.attend_date) if r.enrollment_id}
            usable = self.quota.usable(student.id, data.attend_date)
            fresh = [e for e in usable if e.id not in used]
            enrollment_id = fresh[0].id if len(fresh) == 1 else (usable[0].id if not fresh and len(usable) == 1 else None)
            ppv_auto = not usable

        check_in = to_utc(data.check_in_at) if data.check_in_at else None
        check_out = to_utc(data.check_out_at) if data.check_out_at else None
        _validate_times(data.status, check_in, check_out)
        self._check_overlap(student.id, data.attend_date, check_in, check_out, enrollment_id)
        parts = self._build_parts(data.teachers or [], data.status, check_in, check_out)
        hours = data.billable_hours
        if hours is None and check_in and check_out:
            hours = round_half_hours(check_out - check_in)
        deduct = None if present else (data.deduct_hours if data.deduct_hours is not None else hours)
        self._check_leave_hours(data.status, enrollment_id, deduct)
        rec = Attendance(
            student_id=student.id, attend_date=data.attend_date, status=data.status,
            method=AttendanceMethod.manual.value, check_in_at=check_in, check_out_at=check_out,
            billable_hours=hours if present else None, note=data.note, fee=data.fee,
            deduct_hours=deduct,
            enrollment_id=enrollment_id, makeup_for_id=leave.id if leave else None,
            pay_per_visit=enrollment_id is None and (data.no_package or ppv_auto),
            created_by=user_id, created_at=now,
        )
        if data.teacher_id is not None:
            self._check_teacher(data.teacher_id)
            rec.teacher_id = data.teacher_id
        if parts:
            rec.teacher_id = parts[0].teacher_id
        self._auto_fee(rec)
        self.attendance.add(rec)
        self.attendance.flush()
        if parts:
            self.attendance.set_parts(rec.id, parts)
        self._sync(rec, user_id, now)
        return self.attendance.save(rec)

    def makeup_candidates(self, student_id: int) -> list[Attendance]:
        if self.students.get(student_id) is None:
            raise NotFound("ไม่พบนักเรียน")
        no_makeup = {e.id for e in self.quota.enrollments.for_student(student_id) if e.no_makeup}
        return [r for r in self.attendance.leaves_without_makeup(student_id) if r.enrollment_id not in no_makeup]

    # ---------- edit ----------
    def edit(self, attendance_id: int, data: AttendanceEditIn, user_id: int, now: datetime) -> Attendance:
        """Apply an edit; every changed field writes one attendance_edits row with old/new values."""
        rec = self.get(attendance_id)
        provided = data.model_fields_set - {"reason", "teachers"}
        if "attend_date" in provided and data.attend_date is None:
            provided.discard("attend_date")
        new = {f: getattr(rec, f) for f in EDITABLE}
        old_parts = self.parts(rec.id)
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
            new["pay_per_visit"] = False  # a package replaces pay-per-visit (and its fee)
            if "fee" not in provided:
                new["fee"] = None
        elif new["pay_per_visit"] is True and "pay_per_visit" in provided:
            new["enrollment_id"] = None  # pay-per-visit replaces the package
        elif new["pay_per_visit"] is False and "pay_per_visit" in provided and "enrollment_id" not in provided:
            new["fee"] = None if "fee" not in provided else new["fee"]  # back to "course not chosen yet"
        if new["pay_per_visit"] is None:
            new["pay_per_visit"] = rec.pay_per_visit
        moved = new["attend_date"] != rec.attend_date
        shift = timedelta(days=(new["attend_date"] - rec.attend_date).days) if moved else timedelta(0)
        if moved:
            if new["attend_date"] > local_date(now):
                raise Invalid("ย้ายไปวันที่ยังไม่ถึงไม่ได้")
            for f in ("check_in_at", "check_out_at"):  # the same times on the new day, unless new ones are given
                if f not in provided and new[f] is not None:
                    new[f] = new[f] + shift
        if "teacher_id" in provided and new["teacher_id"] != rec.teacher_id and new["teacher_id"] is not None:
            self._check_teacher(new["teacher_id"])
        if new["makeup_for_id"] is not None and new["makeup_for_id"] != rec.makeup_for_id:
            self._validate_makeup(rec.student_id, new["makeup_for_id"], rec.id)

        present = new["status"] == AttendanceStatus.present.value
        times_changed = new["check_in_at"] != rec.check_in_at or new["check_out_at"] != rec.check_out_at
        if present:
            new["deduct_hours"] = None  # only a leave / absence uses deduct_hours
            if times_changed and "billable_hours" not in provided and new["check_in_at"] and new["check_out_at"]:
                new["billable_hours"] = round_half_hours(new["check_out_at"] - new["check_in_at"])
        else:
            new["billable_hours"] = None  # a leave is not a class taken: its time only says what it missed
            if (times_changed or "status" in provided) and "deduct_hours" not in provided:
                new["deduct_hours"] = (round_half_hours(new["check_out_at"] - new["check_in_at"])
                                       if new["check_in_at"] and new["check_out_at"] else None)
        _validate_times(new["status"], new["check_in_at"], new["check_out_at"])
        self._check_leave_hours(new["status"], new["enrollment_id"], new["deduct_hours"])
        if times_changed or moved or new["enrollment_id"] != rec.enrollment_id:
            self._check_overlap(rec.student_id, new["attend_date"], new["check_in_at"], new["check_out_at"],
                                new["enrollment_id"], rec.id)
        # teacher parts: the ones given, else the old ones (moved with the day); a leave has none
        if not present:
            new_parts = []
        elif data.teachers is not None:
            new_parts = self._build_parts(data.teachers, new["status"], new["check_in_at"], new["check_out_at"])
        else:
            new_parts = self._copy_parts(old_parts, shift)
            if new_parts and (times_changed or moved):
                try:
                    self._build_parts([TeacherPartIn(teacher_id=p.teacher_id, start_at=p.start_at, end_at=p.end_at)
                                       for p in new_parts], new["status"], new["check_in_at"], new["check_out_at"])
                except Invalid:
                    raise Invalid("เวลาเข้า–ออกใหม่ไม่ครอบคลุมช่วงเวลาของครู กรุณาแก้ช่วงเวลาของครูด้วย")
        if new_parts:
            new["teacher_id"] = new_parts[0].teacher_id
        parts_changed = parts_summary(new_parts) != parts_summary(old_parts) or (moved and bool(old_parts))
        if new["pay_per_visit"] and new["fee"] is None and "fee" not in provided and new["billable_hours"] and self.settings:
            new["fee"] = (self.settings.visit_rate() * Decimal(new["billable_hours"])).quantize(Decimal("0.01"))

        changed = [f for f in EDITABLE if fmt_value(new[f]) != fmt_value(getattr(rec, f))]
        if not changed and not parts_changed:
            raise Invalid("ไม่มีข้อมูลที่เปลี่ยนแปลง")
        for f in changed:
            self._log(rec, f, getattr(rec, f), new[f], data.reason, user_id, now)
            setattr(rec, f, new[f])
        if parts_changed:
            if parts_summary(new_parts) != parts_summary(old_parts):
                self._log(rec, "teachers", parts_summary(old_parts), parts_summary(new_parts), data.reason, user_id, now)
            self.attendance.set_parts(rec.id, new_parts)
        self._sync(rec, user_id, now, note="แก้ไขการเช็คชื่อ" + (f": {data.reason}" if data.reason else ""))
        return self.attendance.save(rec)

    def delete(self, attendance_id: int, user_id: int, now: datetime) -> None:
        """Remove a check-in record. Quota it used is given back with compensating ledger rows
        (the ledger stays append-only; its rows just lose the link to the deleted record)."""
        rec = self.get(attendance_id)
        if self.quota.payments is not None and self.quota.payments.visit_paid_totals({rec.id}).get(rec.id, 0) > 0:
            raise Invalid("เช็คชื่อนี้มีการจ่ายเงินรายครั้งแล้ว เอาติ๊ก \"จ่ายแล้ว\" ออก (หรือยกเลิกการจ่าย) ก่อนลบ")
        rec.enrollment_id = None
        self.quota.sync_attendance(rec, user_id, now, note=f"ลบการเช็คชื่อวันที่ {thai_date(rec.attend_date)}")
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
