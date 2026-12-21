"""Payments (full or installments) for packages, and which used classes they cover."""

from collections import defaultdict
from datetime import datetime
from decimal import Decimal

from ..errors import Invalid, NotFound
from ..models import Payment
from ..repositories.payments import PaymentRepository
from ..schemas import CoverageOut, OutstandingOut, PaymentIn, PaymentOut, UsageCoverage, VoidIn
from ..timeutil import to_utc
from .money import ZERO, fifo, unit_price
from .quota import QuotaService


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
