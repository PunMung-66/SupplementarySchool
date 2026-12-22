"""Payments (full or installments) for packages, and which used classes they cover."""

from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal

from ..errors import Invalid, NotFound
from ..models import Payment
from ..repositories.payments import PaymentRepository
from ..schemas import CoverageOut, OutstandingOut, PaymentBoardRow, PaymentIn, PaymentOut, UsageCoverage, VoidIn
from ..timeutil import local_date, to_utc
from .money import ZERO, fifo, unit_price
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
        if paid + data.amount > Decimal(enr.price):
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

    def coverage(self, enrollment_id: int, now: datetime) -> CoverageOut:
        enr = self.quota.get(enrollment_id)
        desc = self.quota.describe([enr], now)[0]
        up = unit_price(enr.price, enr.quota_total)
        paid_units = Decimal(str(desc.paid_units))
        rows = fifo(self.payments.usage(enr.id), paid_units, up)
        used = sum((Decimal(str(r["units"])) for r in rows), ZERO)
        return CoverageOut(
            enrollment=desc, payments=self._out(self.payments.for_enrollment(enr.id)),
            usage=[UsageCoverage(**r) for r in rows], prepaid_units=float(round(max(paid_units - used, ZERO), 2)),
        )

    def board(self, now: datetime, show_all: bool = False, q: str | None = None) -> list[PaymentBoardRow]:
        """Per student: price, paid, outstanding, last payment, state. Default: only students who still owe
        (or took classes not paid for); show_all adds those who paid in full."""
        packages = self.quota.describe(self.quota.enrollments.all(), now)
        last = self.payments.last_paid({p.id for p in packages})
        today = day_start(local_date(now))
        came_today = self.payments.checked_in_between(today, today + timedelta(days=1))
        students = self.quota.students.by_ids({p.student_id for p in packages})
        by_student: dict[int, list] = defaultdict(list)
        for p in packages:
            # removed courses only matter while money is still owed on them
            if p.is_archived and p.outstanding <= 0 and p.uncovered_units <= 0:
                continue
            by_student[p.student_id].append(p)
        rows = []
        for sid, ps in by_student.items():
            price = round(sum(p.price for p in ps), 2)
            paid = round(sum(p.paid_total for p in ps), 2)
            owe = round(sum(p.outstanding for p in ps), 2)
            unc = round(sum(p.uncovered_value for p in ps), 2)
            if not show_all and owe <= 0 and unc <= 0:
                continue
            st = students.get(sid)
            full = f"{st.first_name} {st.last_name or ''}".strip() if st else ""
            if q and not any(q.lower() in (x or "").lower() for x in
                             [ps[0].student_nickname, ps[0].student_code, full, *[p.course_name for p in ps]]):
                continue
            lp = [last[p.id] for p in ps if p.id in last]
            rows.append(PaymentBoardRow(
                student_id=sid, student_code=ps[0].student_code or "", nickname=ps[0].student_nickname or "",
                full_name=full, student_status=st.status if st else "active",
                price=price, paid=paid, outstanding=owe, uncovered_value=unc, last_paid_at=max(lp) if lp else None,
                state="paid" if owe <= 0 and unc <= 0 else ("unpaid" if paid <= 0 else "partial"),
                studied_today_unpaid=any((sid, p.id) in came_today and (p.uncovered_units > 0 or p.pay_status == "unpaid") for p in ps),
                packages=sorted(ps, key=lambda p: (p.is_archived, p.purchased_at)),
            ))
        return sorted(rows, key=lambda r: (not r.studied_today_unpaid, -r.uncovered_value, -r.outstanding, r.nickname))

    def outstanding(self, now: datetime) -> list[OutstandingOut]:
        """Students with money still to pay or classes taken but not paid for (worst first)."""
        packages = self.quota.describe(self.quota.enrollments.all(), now)
        by_student: dict[int, list] = defaultdict(list)
        for p in packages:
            if p.outstanding > 0 or p.uncovered_units > 0:
                by_student[p.student_id].append(p)
        out = [
            OutstandingOut(
                student_id=sid, student_code=ps[0].student_code or "", nickname=ps[0].student_nickname or "",
                outstanding=round(sum(p.outstanding for p in ps), 2), uncovered_value=round(sum(p.uncovered_value for p in ps), 2),
                packages=ps,
            )
            for sid, ps in by_student.items()
        ]
        return sorted(out, key=lambda o: (-o.uncovered_value, -o.outstanding, o.nickname))
