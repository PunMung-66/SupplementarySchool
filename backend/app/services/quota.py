"""Packages (enrollments) and the append-only quota ledger.

Rules
- Remaining quota = SUM(quota_ledger.delta). Status (active / low / used_up / expired) is computed.
- An attendance row linked to a package costs:
    present  -> 1 (session unit) or billable_hours (hour unit; 0 until hours are known)
    leave    -> 0, or in a no-make-up course (ไม่ชดเชย) the same as a class: 1 session, or the hours of
                the leave's start-end time (deduct_hours, hour unit)
    absent   -> like leave in a no-make-up course; else 1 if the course has absent_deducts (session unit), else 0
  A leave / absence never takes more than is left and is never charged per visit.
- Whenever an attendance row changes, `sync_attendance` writes compensating ledger rows so the
  net booked for that row equals its current cost (and 0 on any package it no longer uses).
  Ledger rows are never updated or deleted.
- A package never goes below 0: a check-in takes at most what is left; the rest is "overflow",
  charged per visit by the attendance service (see AttendanceService._sync).
"""

from datetime import date, datetime, time, timedelta
from decimal import Decimal

from ..errors import Invalid, NotFound
from ..models import Attendance, AttendanceStatus, Course, Enrollment, LedgerReason, Payment, QuotaLedger, QuotaUnit
from ..repositories.courses import CourseRepository
from ..repositories.enrollments import EnrollmentRepository
from ..repositories.payments import PaymentRepository
from ..repositories.schedule import ClassRepository, TeacherRepository
from ..repositories.students import StudentRepository
from ..schemas import EndCourseOut, EnrollmentCreate, EnrollmentOut, EnrollmentUpdate, LedgerOut, QuotaAdjustIn, RemoveOut
from ..timeutil import local_date, local_tz, to_utc
from .money import r2, summarize, value_of

LOW_THRESHOLD = Decimal(2)
ZERO = Decimal(0)


def day_start(day: date) -> datetime:
    """Start of a Bangkok-local day, as aware UTC."""
    return to_utc(datetime.combine(day, time.min).replace(tzinfo=local_tz()))


def valid_on(enr: Enrollment, day: date) -> bool:
    return enr.expires_at is None or day_start(day) < enr.expires_at


def status_of(enr: Enrollment, remaining: Decimal, now: datetime) -> str:
    if enr.ended_at is not None:
        return "ended"
    if enr.expires_at is not None and now >= enr.expires_at:
        return "expired"
    if remaining <= 0:
        return "used_up"
    if remaining <= LOW_THRESHOLD:
        return "low"
    return "active"


def attendance_cost(rec: Attendance, course: Course, enr: Enrollment | None = None) -> Decimal:
    if rec.status == AttendanceStatus.present.value:
        if course.quota_unit == QuotaUnit.session.value:
            return Decimal(1)
        return Decimal(rec.billable_hours or 0)
    if enr is not None and enr.no_makeup:  # ไม่ชดเชย: the class was booked, leave / absence counts as a class
        if course.quota_unit == QuotaUnit.session.value:
            return Decimal(1)
        return Decimal(rec.deduct_hours or 0)
    if rec.status == AttendanceStatus.absent.value and course.absent_deducts:
        return Decimal(1)
    return ZERO


def _num(d: Decimal) -> float:
    return float(d)


class QuotaService:
    def __init__(self, enrollments: EnrollmentRepository, courses: CourseRepository, students: StudentRepository,
                 classes: ClassRepository | None = None, payments: PaymentRepository | None = None,
                 teachers: TeacherRepository | None = None):
        self.enrollments = enrollments
        self.courses = courses
        self.students = students
        self.classes = classes
        self.payments = payments
        self.teachers = teachers

    # ---------- reading ----------
    def get(self, enrollment_id: int) -> Enrollment:
        e = self.enrollments.get(enrollment_id)
        if e is None:
            raise NotFound("ไม่พบแพ็กเกจ")
        return e

    def describe(self, items: list[Enrollment], now: datetime) -> list[EnrollmentOut]:
        courses = self.courses.by_ids({e.course_id for e in items})
        remaining = self.enrollments.remaining_for({e.id for e in items})
        students = self.students.by_ids({e.student_id for e in items})
        classes = self.classes.by_ids({e.class_id for e in items if e.class_id}) if self.classes else {}
        ids = {e.id for e in items}
        paid = self.payments.paid_totals(ids) if self.payments else {}
        refunded = self.payments.refunded_totals(ids) if self.payments else {}
        used = self.payments.used_units(ids) if self.payments else {}
        out = []
        for e in items:
            c, rem = courses[e.course_id], remaining.get(e.id, ZERO)
            o = EnrollmentOut.model_validate(e)
            o.course_name, o.subject, o.quota_unit = c.name, c.subject, c.quota_unit
            o.no_makeup = e.no_makeup
            o.remaining, o.used = _num(rem), _num(Decimal(e.quota_total) - rem)
            o.status = status_of(e, rem, now)
            if s := students.get(e.student_id):
                o.student_code, o.student_nickname = s.student_code, s.nickname
            if cls := classes.get(e.class_id):
                o.class_label = f"{cls.name or c.name} ({['จ', 'อ', 'พ', 'พฤ', 'ศ', 'ส', 'อา'][cls.weekday]} {cls.start_time:%H:%M})"
            if self.payments is not None:
                ps = summarize(e.price, e.quota_total, paid.get(e.id, ZERO), refunded.get(e.id, ZERO), used.get(e.id, ZERO))
                o.unit_price, o.paid_total, o.refunded, o.outstanding = r2(ps.unit_price), r2(ps.paid_total), r2(ps.refunded), r2(ps.outstanding)
                o.pay_status, o.paid_units = ps.status, float(round(ps.paid_units, 2))
                o.uncovered_units, o.uncovered_value = float(round(ps.uncovered_units, 2)), r2(ps.uncovered_value)
                if e.ended_at is not None:  # ended: only what was used counts, the unused part was refunded
                    o.used = float(round(ps.used_units, 2))
                    o.outstanding = r2(ps.uncovered_value)
                    net = ps.paid_total - ps.refunded
                    o.pay_status = "paid" if ps.uncovered_value <= 0 else ("partial" if net > 0 else "unpaid")
            out.append(o)
        return out

    def describe_ids(self, ids: set[int], now: datetime) -> dict[int, EnrollmentOut]:
        items = list(self.enrollments.by_ids(ids).values())
        return {o.id: o for o in self.describe(items, now)}

    def for_student(self, student_id: int, now: datetime) -> list[EnrollmentOut]:
        if self.students.get(student_id) is None:
            raise NotFound("ไม่พบนักเรียน")
        return self.describe(self.enrollments.for_student(student_id), now)

    def alerts(self, now: datetime, recent_days: int = 30) -> list[EnrollmentOut]:
        """Packages of active students that are low, used up, or expired in the last `recent_days`."""
        out = []
        for o in self.describe(self.enrollments.all(), now):
            student = self.students.get(o.student_id)
            if student is None or student.status != "active" or o.status in ("active", "ended") or o.is_archived:
                continue
            if o.status == "expired" and o.expires_at and o.expires_at < now - timedelta(days=recent_days):
                continue
            out.append(o)
        return sorted(out, key=lambda o: (o.status != "used_up", o.remaining))

    def remaining(self, now: datetime, q: str | None = None) -> list[EnrollmentOut]:  # noqa: C901
        """What each active student has left, per course: used up / expired / low first, then by what is left.
        A used-up or expired course is left out once the student has a newer one of the same course."""
        from .search import matches
        out = [o for o in self.describe(self.enrollments.all(), now) if not o.is_archived and o.status != "ended"]
        students = self.students.by_ids({o.student_id for o in out})
        live = {(o.student_id, o.course_id) for o in out if o.status in ("active", "low")}
        rank = {"used_up": 0, "expired": 1, "low": 2, "active": 3}
        rows = []
        for o in out:
            st = students.get(o.student_id)
            if st is None or st.status != "active":
                continue
            if o.status in ("used_up", "expired") and (o.student_id, o.course_id) in live:
                continue
            if not matches(q, o.student_nickname, o.student_code, st.first_name, st.last_name, o.course_name):
                continue
            rows.append(o)
        return sorted(rows, key=lambda o: (rank[o.status], o.remaining, o.student_nickname or ""))

    def ledger(self, enrollment_id: int) -> list[LedgerOut]:
        self.get(enrollment_id)
        balance = ZERO
        out = []
        for row, name, attend_date in self.enrollments.ledger_with_details(enrollment_id):
            balance += Decimal(row.delta)
            o = LedgerOut.model_validate(row)
            o.created_by_name, o.attend_date, o.balance = name, attend_date, _num(balance)
            out.append(o)
        return out

    # ---------- choosing a package for an attendance ----------
    def usable(self, student_id: int, day: date, exclude: set[int] = frozenset()) -> list[Enrollment]:
        """Packages valid on `day` with quota left, soonest-expiring first."""
        items = [e for e in self.enrollments.for_student(student_id)
                 if e.id not in exclude and not e.is_archived and e.ended_at is None and valid_on(e, day)]
        remaining = self.enrollments.remaining_for({e.id for e in items})
        items = [e for e in items if remaining[e.id] > 0]
        far = datetime.max.replace(tzinfo=day_start(day).tzinfo)
        return sorted(items, key=lambda e: (e.expires_at or far, e.purchased_at, e.id))

    def pick(self, student_id: int, day: date, exclude: set[int] = frozenset()) -> Enrollment | None:
        items = self.usable(student_id, day, exclude)
        return items[0] if items else None

    def check_belongs(self, enrollment_id: int, student_id: int) -> Enrollment:
        e = self.get(enrollment_id)
        if e.student_id != student_id:
            raise Invalid("แพ็กเกจนี้ไม่ใช่ของนักเรียนคนนี้")
        return e

    # ---------- writing ----------
    def check_sellable(self, course_id: int) -> Course:
        course = self.courses.get(course_id)
        if course is None or course.is_archived:
            raise NotFound("ไม่พบคอร์ส")
        if not course.is_active:
            raise Invalid("คอร์สนี้ปิดการขายแล้ว")
        return course

    def sell(self, student_id: int, data: EnrollmentCreate, user_id: int, now: datetime) -> Enrollment:
        if self.students.get(student_id) is None:
            raise NotFound("ไม่พบนักเรียน")
        course = self.check_sellable(data.course_id)
        self._check_class(data.class_id)
        purchased = to_utc(data.purchased_at) if data.purchased_at else now
        expires = None
        if course.valid_days:
            # valid through the end of day (purchase day + valid_days - 1), Bangkok time
            expires = day_start(local_date(purchased) + timedelta(days=course.valid_days))
        quota = Decimal(data.quota_total if data.quota_total is not None else course.quota_amount)
        enr = Enrollment(
            student_id=student_id, course_id=course.id, quota_total=quota,
            price=data.price if data.price is not None else course.price,
            purchased_at=purchased, expires_at=expires, note=data.note, class_id=data.class_id,
            no_makeup=course.no_makeup,
            created_by=user_id, created_at=now,
        )
        self.enrollments.add(enr)
        self.enrollments.flush()
        self.enrollments.add_ledger(QuotaLedger(
            enrollment_id=enr.id, delta=quota, reason=LedgerReason.purchase.value,
            note=f"ซื้อแพ็กเกจ {course.name}", created_by=user_id, created_at=now,
        ))
        paid_now = Decimal(enr.price) if data.paid_now is None else min(Decimal(data.paid_now), Decimal(enr.price))
        if paid_now > 0 and self.payments is not None:
            self.payments.add(Payment(
                enrollment_id=enr.id, amount=paid_now.quantize(Decimal("0.01")), paid_at=purchased,
                method=data.payment_method, note="ชำระตอนซื้อแพ็กเกจ" if paid_now >= Decimal(enr.price) else "ชำระงวดแรก",
                received_by=user_id, created_at=now,
            ))
        return self.enrollments.save(enr)

    def _check_class(self, class_id: int | None) -> None:
        if class_id is not None and (self.classes is None or self.classes.get(class_id) is None):
            raise NotFound("ไม่พบคลาส")

    def update(self, enrollment_id: int, data: EnrollmentUpdate) -> Enrollment:
        """Edit a student's course: agreed price, last day of use, this student's teacher, note."""
        enr = self.get(enrollment_id)
        values = data.model_dump(exclude_unset=True)
        if "note" in values:
            enr.note = (values["note"] or "").strip() or None
        if values.get("price") is not None:
            paid = Decimal(0)
            if self.payments is not None:
                paid = self.payments.paid_totals({enr.id}).get(enr.id, ZERO) - self.payments.refunded_totals({enr.id}).get(enr.id, ZERO)
            if Decimal(values["price"]) < paid:
                raise Invalid(f"ราคาต้องไม่น้อยกว่ายอดที่จ่ายแล้ว ({paid:,.2f} บาท)")
            enr.price = Decimal(values["price"]).quantize(Decimal("0.01"))
        if "expires_on" in values:
            d = values["expires_on"]
            enr.expires_at = day_start(d + timedelta(days=1)) if d else None
        if "teacher_id" in values:
            tid = values["teacher_id"]
            if tid is not None and (self.teachers is None or (t := self.teachers.get(tid)) is None or t.is_archived):
                raise NotFound("ไม่พบครู")
            enr.teacher_id = tid
        return self.enrollments.save(enr)

    def remove(self, enrollment_id: int) -> RemoveOut:
        """Take a course off a student. Never used and never paid -> deleted; otherwise archived
        (hidden from the student's courses and pickers, check-ins and payments keep pointing at it)."""
        enr = self.get(enrollment_id)
        r = self.enrollments
        refs = r.count(Attendance.enrollment_id, enr.id) + r.count(Payment.enrollment_id, enr.id)
        other_ledger = [x for x in r.ledger_rows(enr.id) if x.reason != LedgerReason.purchase.value]
        if refs == 0 and not other_ledger:
            r.delete_with_ledger(enr)
            return RemoveOut(deleted=True, archived=False, message="ลบคอร์สออกจากนักเรียนแล้ว")
        enr.is_archived = True
        r.save(enr)
        return RemoveOut(deleted=False, archived=True,
                         message="ซ่อนคอร์สนี้แล้ว (มีการเช็คชื่อหรือการจ่ายเงิน จึงเก็บไว้ในประวัติ)")

    def takers(self, course_id: int, now: datetime) -> list[str]:
        """Nicknames of (not deleted) students still taking a course: not ended, quota left, not expired."""
        items = [e for e in self.enrollments.all() if e.course_id == course_id and not e.is_archived and e.ended_at is None]
        names = []
        for o in self.describe(items, now):
            st = self.students.get(o.student_id)
            if st is not None and not st.is_archived and o.status in ("active", "low"):
                names.append(o.student_nickname or "")
        return sorted(set(names))

    # ---------- switching a course between make-up allowed / no make-up ----------
    def switch_no_makeup(self, course: Course, no_makeup: bool, user_id: int, now: datetime) -> list[tuple[Enrollment, Attendance, Decimal, Decimal]]:
        """Every student course of `course` that is still going (not ended, not removed) follows the new type,
        and its leaves / absences are booked again. Does not commit: the caller saves, or rolls back for a preview.
        Returns (student course, record, units before, units after) for each leave / absence."""
        note = "เปลี่ยนคอร์สเป็นแบบไม่ชดเชย" if no_makeup else "เปลี่ยนคอร์สเป็นแบบชดเชยได้"
        out = []
        for enr in self.enrollments.for_course(course.id):
            if enr.ended_at is not None or enr.is_archived or enr.no_makeup == no_makeup:
                continue
            enr.no_makeup = no_makeup
            self.enrollments.add(enr)
            for rec in self.enrollments.missed_classes(enr.id):
                before = -self.enrollments.attendance_totals(rec.id).get(enr.id, ZERO)
                self.sync_attendance(rec, user_id, now, note=note)
                self.enrollments.flush()
                after = -self.enrollments.attendance_totals(rec.id).get(enr.id, ZERO)
                out.append((enr, rec, before, after))
            if not any(e is enr for e, *_ in out):
                out.append((enr, None, ZERO, ZERO))  # type: ignore[arg-type]  # followed, nothing to re-book
        return out

    # ---------- ending a course early ----------
    def end_preview(self, enrollment_id: int, now: datetime) -> EndCourseOut:
        """Paid vs used (check-ins x price per session / hour): the refund, or what is still owed."""
        enr = self.get(enrollment_id)
        d = self.describe([enr], now)[0]
        net = Decimal(str(d.paid_total)) - Decimal(str(d.refunded))
        used_units = self.payments.used_units({enr.id}).get(enr.id, ZERO) if self.payments else Decimal(str(d.used))
        used_value = value_of(enr.price, enr.quota_total, used_units)  # never via the rounded unit price
        diff = net - used_value
        return EndCourseOut(
            enrollment_id=enr.id, course_name=d.course_name, price=d.price, quota_total=float(enr.quota_total),
            paid=float(net), used_units=float(used_units),
            unit=d.quota_unit, unit_price=d.unit_price, used_value=float(used_value), remaining=max(d.remaining, 0),
            refund=float(max(diff, ZERO)), owed=float(max(-diff, ZERO)), ended=enr.ended_at is not None,
        )

    def end(self, enrollment_id: int, user_id: int, now: datetime, note: str | None = None) -> EndCourseOut:
        """End a course now: what is left is taken off; money for the unused part is refunded
        (a refund row, so cash and revenue reports stay right); used but unpaid stays owed in Payments."""
        enr = self.get(enrollment_id)
        if enr.ended_at is not None:
            raise Invalid("คอร์สนี้จบไปแล้ว")
        p = self.end_preview(enrollment_id, now)
        why = (note or "").strip() or "จบคอร์ส"
        if p.remaining > 0:
            self.enrollments.add_ledger(QuotaLedger(enrollment_id=enr.id, delta=-Decimal(str(p.remaining)),
                                                    reason=LedgerReason.adjust.value, note=why, created_by=user_id, created_at=now))
        if p.refund > 0:
            self.enrollments.add_ledger(QuotaLedger(enrollment_id=enr.id, delta=ZERO, reason=LedgerReason.refund.value,
                                                    amount=Decimal(str(p.refund)), note=f"{why}: คืนเงินส่วนที่ไม่ได้เรียน",
                                                    created_by=user_id, created_at=now))
        enr.ended_at = now
        self.enrollments.save(enr)
        p.ended, p.remaining = True, 0
        return p

    def adjust(self, enrollment_id: int, data: QuotaAdjustIn, user_id: int, now: datetime) -> Enrollment:
        enr = self.get(enrollment_id)
        self.enrollments.add_ledger(QuotaLedger(
            enrollment_id=enr.id, delta=data.delta, reason=data.kind, note=data.note, amount=data.amount,
            created_by=user_id, created_at=now,
        ))
        self.enrollments.commit()
        return enr

    def sync_attendance(self, rec: Attendance, user_id: int, now: datetime, note: str | None = None) -> Decimal:
        """Book compensating ledger rows so this attendance's net cost is correct. Does not commit.
        Takes at most what the package has left (never below 0); returns the cost that did not fit
        (in the course's unit: sessions or hours), 0 when everything fit or there is no package."""
        booked = self.enrollments.attendance_totals(rec.id)
        targets: dict[int, Decimal] = {eid: ZERO for eid in booked}
        overflow = ZERO
        if rec.enrollment_id is not None:
            enr = self.get(rec.enrollment_id)
            cost = attendance_cost(rec, self.courses.get(enr.course_id), enr)
            # what is left on the package if this check-in had taken nothing
            left = self.enrollments.remaining_for({enr.id}).get(enr.id, ZERO) - booked.get(enr.id, ZERO)
            take = min(cost, max(left, ZERO))
            # only a class that took place can run over into a per-visit charge
            overflow = cost - take if rec.status == AttendanceStatus.present.value else ZERO
            targets[enr.id] = -take
        for eid, target in targets.items():
            diff = target - booked.get(eid, ZERO)
            if diff != 0:
                first = eid not in booked
                self.enrollments.add_ledger(QuotaLedger(
                    enrollment_id=eid, delta=diff, reason=LedgerReason.attend.value, attendance_id=rec.id,
                    note=note or ("เช็คชื่อ" if first else "ปรับตามการแก้ไขการเช็คชื่อ"),
                    created_by=user_id, created_at=now,
                ))
        return overflow
