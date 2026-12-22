from datetime import datetime
from decimal import Decimal

from sqlalchemy import func
from sqlmodel import col, select

from ..models import Attendance, LedgerReason, Payment, QuotaLedger, StaffUser
from .base import BaseRepository


class PaymentRepository(BaseRepository[Payment]):
    model = Payment

    def last_paid(self, enrollment_ids: set[int]) -> dict[int, datetime]:
        """Latest (not voided) payment time per package."""
        if not enrollment_ids:
            return {}
        rows = self.session.exec(
            select(Payment.enrollment_id, func.max(Payment.paid_at))
            .where(col(Payment.enrollment_id).in_(enrollment_ids), col(Payment.voided_at).is_(None))
            .group_by(Payment.enrollment_id)
        ).all()
        return {eid: at for eid, at in rows}

    def checked_in_between(self, start: datetime, end: datetime) -> set[tuple[int, int]]:
        """(student_id, enrollment_id) of present check-ins on a course in [start, end) (check-in time)."""
        rows = self.session.exec(
            select(Attendance.student_id, Attendance.enrollment_id)
            .where(Attendance.status == "present", col(Attendance.enrollment_id).is_not(None),
                   col(Attendance.check_in_at) >= start, col(Attendance.check_in_at) < end)
        ).all()
        return {(s, e) for s, e in rows}

    def visit_paid_totals(self, attendance_ids: set[int]) -> dict[int, Decimal]:
        """Paid (not voided) per per-visit charge (check-in)."""
        if not attendance_ids:
            return {}
        rows = self.session.exec(
            select(Payment.attendance_id, func.sum(Payment.amount))
            .where(col(Payment.attendance_id).in_(attendance_ids), col(Payment.voided_at).is_(None))
            .group_by(Payment.attendance_id)
        ).all()
        return {aid: Decimal(str(total or 0)) for aid, total in rows}

    def payments_for_attendances(self, attendance_ids: set[int]) -> list[Payment]:
        if not attendance_ids:
            return []
        return list(self.session.exec(select(Payment).where(col(Payment.attendance_id).in_(attendance_ids))).all())

    def for_attendance(self, attendance_id: int) -> list[Payment]:
        return list(self.session.exec(
            select(Payment).where(Payment.attendance_id == attendance_id).order_by(Payment.paid_at, Payment.id)
        ).all())

    def visit_charges(self, student_id: int | None = None) -> list[Attendance]:
        """Check-ins with a per-visit charge (pay-per-visit fee or the overflow part of a course check-in)."""
        stmt = select(Attendance).where(col(Attendance.fee).is_not(None), Attendance.fee > 0,
                                        Attendance.status == "present")
        if student_id is not None:
            stmt = stmt.where(Attendance.student_id == student_id)
        return list(self.session.exec(stmt.order_by(Attendance.attend_date, Attendance.id)).all())

    def for_enrollment(self, enrollment_id: int) -> list[Payment]:
        return list(self.session.exec(
            select(Payment).where(Payment.enrollment_id == enrollment_id).order_by(Payment.paid_at, Payment.id)
        ).all())

    def paid_totals(self, enrollment_ids: set[int]) -> dict[int, Decimal]:
        """Sum of payments that are not voided."""
        if not enrollment_ids:
            return {}
        rows = self.session.exec(
            select(Payment.enrollment_id, func.sum(Payment.amount))
            .where(col(Payment.enrollment_id).in_(enrollment_ids), col(Payment.voided_at).is_(None))
            .group_by(Payment.enrollment_id)
        ).all()
        return {eid: Decimal(str(total or 0)) for eid, total in rows}

    def refunded_totals(self, enrollment_ids: set[int]) -> dict[int, Decimal]:
        if not enrollment_ids:
            return {}
        rows = self.session.exec(
            select(QuotaLedger.enrollment_id, func.sum(QuotaLedger.amount))
            .where(col(QuotaLedger.enrollment_id).in_(enrollment_ids), QuotaLedger.reason == LedgerReason.refund.value,
                   col(QuotaLedger.amount).is_not(None))
            .group_by(QuotaLedger.enrollment_id)
        ).all()
        return {eid: Decimal(str(total or 0)) for eid, total in rows}

    def used_units(self, enrollment_ids: set[int]) -> dict[int, Decimal]:
        """Units consumed by attendance (net of corrections)."""
        if not enrollment_ids:
            return {}
        rows = self.session.exec(
            select(QuotaLedger.enrollment_id, func.sum(QuotaLedger.delta))
            .where(col(QuotaLedger.enrollment_id).in_(enrollment_ids), QuotaLedger.reason == LedgerReason.attend.value)
            .group_by(QuotaLedger.enrollment_id)
        ).all()
        return {eid: -Decimal(str(total or 0)) for eid, total in rows}

    def usage(self, enrollment_id: int) -> list[tuple[int, object, Decimal]]:
        """(attendance_id, attend_date, units) for each attendance that used this package, oldest first."""
        rows = self.session.exec(
            select(Attendance.id, Attendance.attend_date, func.sum(QuotaLedger.delta))
            .join(Attendance, Attendance.id == QuotaLedger.attendance_id)
            .where(QuotaLedger.enrollment_id == enrollment_id, QuotaLedger.reason == LedgerReason.attend.value)
            .group_by(Attendance.id, Attendance.attend_date)
            .order_by(Attendance.attend_date, Attendance.id)
        ).all()
        return [(aid, d, -Decimal(str(total or 0))) for aid, d, total in rows if Decimal(str(total or 0)) != 0]

    def received_between(self, start: datetime, end: datetime) -> list[Payment]:
        return list(self.session.exec(
            select(Payment).where(Payment.paid_at >= start, Payment.paid_at < end, col(Payment.voided_at).is_(None))
            .order_by(Payment.paid_at, Payment.id)
        ).all())

    def user_names(self, ids: set[int]) -> dict[int, str]:
        if not ids:
            return {}
        return {u.id: u.display_name for u in self.session.exec(select(StaffUser).where(col(StaffUser.id).in_(ids))).all()}
