"""Payments (full or installments) for packages, and which used classes they cover."""

from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal

from ..errors import Invalid, NotFound
from ..models import Attendance, Payment
from ..repositories.payments import PaymentRepository
from ..schemas import (
    CoverageOut, OutstandingOut, PaymentBoardRow, PaymentIn, PaymentOut, UsageCoverage, VisitChargeOut, VisitPaidIn,
    VisitPaymentsOut, VoidIn,
)
from ..timeutil import local_date, to_utc
from .money import ZERO, fifo, units_for
from .quota import QuotaService, day_start


class PaymentService:
    def __init__(self, payments: PaymentRepository, quota: QuotaService):
        self.payments = payments
        self.quota = quota

    def _out(self, items: list[Payment]) -> list[PaymentOut]:
        names = self.payments.user_names({p.received_by for p in items} | {p.voided_by for p in items if p.voided_by})
        out = []
        for p in items:
            o = PaymentOut.model_validate(p)
            o.received_by_name = names.get(p.received_by)
            o.voided_by_name = names.get(p.voided_by) if p.voided_by else None
            out.append(o)
        return out

    def record(self, enrollment_id: int, data: PaymentIn, user_id: int, now: datetime) -> PaymentOut:
        enr = self.quota.get(enrollment_id)
        paid = self.payments.paid_totals({enr.id}).get(enr.id, ZERO)
        if enr.ended_at is not None:  # ended: only what was used and not paid can still be collected
            owed = Decimal(str(self.quota.end_preview(enr.id, now).owed))
            if data.amount > owed:
                raise Invalid(f"คอร์สนี้จบแล้ว รับได้อีกไม่เกิน {owed:,.2f} บาท (ส่วนที่เรียนไปแต่ยังไม่จ่าย)")
        elif paid + data.amount > Decimal(enr.price):
            raise Invalid(f"ยอดเกินราคาคอร์ส (ค้างอยู่ {Decimal(enr.price) - paid:,.2f} บาท)")
        p = self.payments.save(Payment(
            enrollment_id=enr.id, amount=data.amount.quantize(Decimal("0.01")),
            paid_at=to_utc(data.paid_at) if data.paid_at else now, method=data.method,
            note=(data.note or "").strip() or None, received_by=user_id, created_at=now,
        ))
        return self._out([p])[0]

    def void(self, payment_id: int, data: VoidIn, user_id: int, now: datetime) -> PaymentOut:
        p = self.payments.get(payment_id)
        if p is None:
            raise NotFound("ไม่พบรายการชำระเงิน")
        if p.voided_at is not None:
            raise Invalid("รายการนี้ถูกยกเลิกไปแล้ว")
        p.voided_at, p.voided_by, p.void_reason = now, user_id, data.reason
        return self._out([self.payments.save(p)])[0]

    def update(self, payment_id: int, data: PaymentIn, now: datetime) -> PaymentOut:
        """Fix a payment in place (amount, date, method, note). Only the saved values are kept: no edit history."""
        p = self._live(payment_id)
        if p.enrollment_id is not None:
            enr = self.quota.get(p.enrollment_id)
            others = self.payments.paid_totals({enr.id}).get(enr.id, ZERO) - Decimal(p.amount)
            if others + data.amount > Decimal(enr.price):
                raise Invalid(f"ยอดเกินราคาคอร์ส (รับได้อีกไม่เกิน {Decimal(enr.price) - others:,.2f} บาท)")
        elif p.attendance_id is not None:
            rec = self._visit(p.attendance_id)
            others = self.payments.visit_paid_totals({rec.id}).get(rec.id, ZERO) - Decimal(p.amount)
            if others + data.amount > Decimal(rec.fee):
                raise Invalid(f"ยอดเกินค่าเรียนครั้งนี้ (รับได้อีกไม่เกิน {Decimal(rec.fee) - others:,.2f} บาท)")
        p.amount = data.amount.quantize(Decimal("0.01"))
        if data.paid_at:
            p.paid_at = to_utc(data.paid_at)
        p.method, p.note = data.method, (data.note or "").strip() or None
        return self._out([self.payments.save(p)])[0]

    def delete(self, payment_id: int) -> None:
        """Remove a payment for good (a mistake, or the money was not received after all)."""
        self.payments.delete(self._live(payment_id))

    def _live(self, payment_id: int) -> Payment:
        p = self.payments.get(payment_id)
        if p is None:
            raise NotFound("ไม่พบรายการชำระเงิน")
        return p

    def coverage(self, enrollment_id: int, now: datetime) -> CoverageOut:
        enr = self.quota.get(enrollment_id)
        desc = self.quota.describe([enr], now)[0]
        paid_units = units_for(enr.price, enr.quota_total, Decimal(str(desc.paid_total)) - Decimal(str(desc.refunded)))
        rows = fifo(self.payments.usage(enr.id), paid_units, enr.price, enr.quota_total)
        used = sum((Decimal(str(r["units"])) for r in rows), ZERO)
        return CoverageOut(
            enrollment=desc, payments=self._out(self.payments.for_enrollment(enr.id)),
            usage=[UsageCoverage(**r) for r in rows], prepaid_units=float(round(max(paid_units - used, ZERO), 2)),
        )

    # ---------- per-visit charges ----------
    def visit_charges(self, student_id: int | None = None, rows=None) -> list[VisitChargeOut]:
        """Per-visit charges (pay-per-visit fees and overflow of course check-ins) with what was paid."""
        recs = rows if rows is not None else self.payments.visit_charges(student_id)
        ids = {r.id for r in recs}
        paid = self.payments.visit_paid_totals(ids)
        last = {}
        for pm in self.payments.payments_for_attendances(ids):
            if pm.voided_at is None:
                last[pm.attendance_id] = max(last.get(pm.attendance_id, pm.paid_at), pm.paid_at)
        courses = {}
        for r in recs:
            if r.enrollment_id is not None and r.enrollment_id not in courses:
                e = self.quota.enrollments.get(r.enrollment_id)
                courses[r.enrollment_id] = self.quota.courses.get(e.course_id).name if e else None
        out = []
        for r in recs:
            fee, got = Decimal(r.fee), paid.get(r.id, ZERO)
            out.append(VisitChargeOut(
                attendance_id=r.id, student_id=r.student_id, date=r.attend_date,
                course_name=courses.get(r.enrollment_id) if r.enrollment_id else None,
                hours=float(r.billable_hours) if r.billable_hours is not None else None,
                overflow_hours=float(r.overflow_hours) if r.overflow_hours is not None else None,
                fee=float(fee), paid=float(got), outstanding=float(max(fee - got, ZERO)),
                state="paid" if got >= fee else ("partial" if got > 0 else "unpaid"), last_paid_at=last.get(r.id),
            ))
        return out

    def _visit(self, attendance_id: int):
        rec = self.payments.session.get(Attendance, attendance_id)
        if rec is None:
            raise NotFound("ไม่พบการเช็คชื่อ")
        if not rec.fee or Decimal(rec.fee) <= 0:
            raise Invalid("เช็คชื่อนี้ไม่มีค่าเรียนรายครั้ง")
        return rec

    def visit_detail(self, attendance_id: int) -> VisitPaymentsOut:
        rec = self._visit(attendance_id)
        return VisitPaymentsOut(charge=self.visit_charges(rows=[rec])[0], payments=self._out(self.payments.for_attendance(rec.id)))

    def record_visit(self, attendance_id: int, data: PaymentIn, user_id: int, now: datetime) -> PaymentOut:
        rec = self._visit(attendance_id)
        paid = self.payments.visit_paid_totals({rec.id}).get(rec.id, ZERO)
        if paid + data.amount > Decimal(rec.fee):
            raise Invalid(f"ยอดเกินค่าเรียนครั้งนี้ (ค้างอยู่ {Decimal(rec.fee) - paid:,.2f} บาท)")
        p = self.payments.save(Payment(
            attendance_id=rec.id, amount=data.amount.quantize(Decimal("0.01")),
            paid_at=to_utc(data.paid_at) if data.paid_at else now, method=data.method,
            note=(data.note or "").strip() or None, received_by=user_id, created_at=now,
        ))
        return self._out([p])[0]

    def set_visit_paid(self, attendance_id: int, data: VisitPaidIn, user_id: int, now: datetime) -> VisitPaymentsOut:
        """The "Paid" tick: paid = one payment of what is left (dated now); not paid = its payments are deleted."""
        rec = self._visit(attendance_id)
        paid = self.payments.visit_paid_totals({rec.id}).get(rec.id, ZERO)
        if data.paid:
            left = Decimal(rec.fee) - paid
            if left > 0:
                self.payments.save(Payment(attendance_id=rec.id, amount=left.quantize(Decimal("0.01")), paid_at=now,
                                           method=data.method, note="ติ๊กจ่ายแล้ว", received_by=user_id, created_at=now))
        else:
            for p in self.payments.for_attendance(rec.id):
                self.payments.delete(p)
        return self.visit_detail(rec.id)

    # ---------- per student ----------
    def board(self, now: datetime, show_all: bool = False, q: str | None = None) -> list[PaymentBoardRow]:
        """Per student: price, paid, outstanding, last payment, state - courses and per-visit charges.
        Default: only students who still owe (or took classes not paid for); show_all adds those who paid in full."""
        packages = self.quota.describe(self.quota.enrollments.all(), now)
        visits = self.visit_charges()
        last = self.payments.last_paid({p.id for p in packages})
        today = day_start(local_date(now))
        came_today = self.payments.checked_in_between(today, today + timedelta(days=1))
        students = self.quota.students.by_ids({p.student_id for p in packages} | {v.student_id for v in visits})
        by_student: dict[int, list] = defaultdict(list)
        for p in packages:
            # removed courses only matter while money is still owed on them
            if p.is_archived and p.outstanding <= 0 and p.uncovered_units <= 0:
                continue
            by_student[p.student_id].append(p)
        visits_of: dict[int, list] = defaultdict(list)
        for v in visits:
            if show_all or v.outstanding > 0:
                visits_of[v.student_id].append(v)
        local_today = local_date(now)
        rows = []
        for sid in set(by_student) | set(visits_of):
            ps, vs = by_student.get(sid, []), visits_of.get(sid, [])
            st = students.get(sid)
            if st is None:
                continue
            price = round(sum(float(p.price) for p in ps) + sum(v.fee for v in vs), 2)
            paid = round(sum(float(p.paid_total) for p in ps) + sum(v.paid for v in vs), 2)
            owe = round(sum(float(p.outstanding) for p in ps) + sum(v.outstanding for v in vs), 2)
            unc = round(sum(float(p.uncovered_value) for p in ps), 2)
            if not show_all and owe <= 0 and unc <= 0:
                continue
            full = f"{st.first_name} {st.last_name or ''}".strip()
            if q and not any(q.lower() in (x or "").lower() for x in
                             [st.nickname, st.student_code, full, *[p.course_name for p in ps]]):
                continue
            lp = [last[p.id] for p in ps if p.id in last] + [v.last_paid_at for v in vs if v.last_paid_at]
            rows.append(PaymentBoardRow(
                student_id=sid, student_code=st.student_code, nickname=st.nickname,
                full_name=full, student_status=st.status,
                price=price, paid=paid, outstanding=owe, uncovered_value=unc, last_paid_at=max(lp) if lp else None,
                state="paid" if owe <= 0 and unc <= 0 else ("unpaid" if paid <= 0 else "partial"),
                studied_today_unpaid=any((sid, p.id) in came_today and (p.uncovered_units > 0 or p.pay_status == "unpaid") for p in ps)
                or any(v.date == local_today and v.outstanding > 0 for v in vs),
                packages=sorted(ps, key=lambda p: (p.is_archived, p.purchased_at)),
                visits=sorted(vs, key=lambda v: v.date, reverse=True),
            ))
        return sorted(rows, key=lambda r: (not r.studied_today_unpaid, -r.uncovered_value, -r.outstanding, r.nickname))

    def outstanding(self, now: datetime) -> list[OutstandingOut]:
        """Students with money still to pay (courses or per-visit) or classes taken but not paid for (worst first)."""
        packages = self.quota.describe(self.quota.enrollments.all(), now)
        by_student: dict[int, list] = defaultdict(list)
        for p in packages:
            if p.outstanding > 0 or p.uncovered_units > 0:
                by_student[p.student_id].append(p)
        visits_of: dict[int, list] = defaultdict(list)
        for v in self.visit_charges():
            if v.outstanding > 0:
                visits_of[v.student_id].append(v)
        students = self.quota.students.by_ids(set(by_student) | set(visits_of))
        out = []
        for sid in set(by_student) | set(visits_of):
            ps, vs, st = by_student.get(sid, []), visits_of.get(sid, []), students.get(sid)
            if st is None:
                continue
            v_owe = sum(v.outstanding for v in vs)
            out.append(OutstandingOut(
                student_id=sid, student_code=st.student_code, nickname=st.nickname,
                outstanding=round(sum(float(p.outstanding) for p in ps) + v_owe, 2),
                uncovered_value=round(sum(float(p.uncovered_value) for p in ps) + v_owe, 2),
                packages=ps, visits=vs,
            ))
        return sorted(out, key=lambda o: (-o.uncovered_value, -o.outstanding, o.nickname))
