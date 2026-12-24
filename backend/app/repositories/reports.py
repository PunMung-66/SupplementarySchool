"""Read-only queries for the money reports (plus the pay adjustment table)."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import func
from sqlmodel import col, select

from ..models import (
    Attendance, AttendanceStatus, AttendanceTeacher, Course, CoursePurge, Enrollment, LedgerReason, Payment, PurgedTotal,
    QuotaLedger, StaffUser, Student, Teacher, TeacherPayAdjustment,
)
from .base import BaseRepository


class ReportRepository(BaseRepository[TeacherPayAdjustment]):
    model = TeacherPayAdjustment

    # ---------- revenue ----------
    def sales(self, start: datetime, end: datetime) -> list[tuple[Enrollment, Student, Course, int | None]]:
        """Packages bought in [start, end) with the teacher of their class (if any)."""
        stmt = (
            select(Enrollment, Student, Course, Course.teacher_id)
            .join(Student, Student.id == Enrollment.student_id)
            .join(Course, Course.id == Enrollment.course_id)
            .where(Enrollment.purchased_at >= start, Enrollment.purchased_at < end)
            .order_by(Enrollment.purchased_at, Enrollment.id)
        )
        return list(self.session.exec(stmt).all())

    def visit_fees(self, start: date, end: date) -> list[tuple[Attendance, Student, str | None]]:
        """Per-visit charges with attend_date in [start, end]: pay-per-visit fees and the overflow part
        of course check-ins (then with the course name)."""
        stmt = (
            select(Attendance, Student, Course.name)
            .join(Student, Student.id == Attendance.student_id)
            .join(Enrollment, Enrollment.id == Attendance.enrollment_id, isouter=True)
            .join(Course, Course.id == Enrollment.course_id, isouter=True)
            .where(Attendance.attend_date >= start, Attendance.attend_date <= end,
                   Attendance.status == AttendanceStatus.present.value,
                   col(Attendance.fee).is_not(None), Attendance.fee > 0)
            .order_by(Attendance.attend_date, Attendance.id)
        )
        return list(self.session.exec(stmt).all())

    def visit_payments_between(self, start: datetime, end: datetime) -> list[tuple[Payment, Attendance, Student]]:
        """Money received for per-visit charges, by paid_at in [start, end)."""
        stmt = (
            select(Payment, Attendance, Student)
            .join(Attendance, Attendance.id == Payment.attendance_id)
            .join(Student, Student.id == Attendance.student_id)
            .where(Payment.paid_at >= start, Payment.paid_at < end, col(Payment.voided_at).is_(None))
            .order_by(Payment.paid_at, Payment.id)
        )
        return list(self.session.exec(stmt).all())

    def refunds(self, start: datetime, end: datetime) -> list[tuple[QuotaLedger, Enrollment, Student, Course, int | None]]:
        stmt = (
            select(QuotaLedger, Enrollment, Student, Course, Course.teacher_id)
            .join(Enrollment, Enrollment.id == QuotaLedger.enrollment_id)
            .join(Student, Student.id == Enrollment.student_id)
            .join(Course, Course.id == Enrollment.course_id)
            .where(QuotaLedger.reason == LedgerReason.refund.value, col(QuotaLedger.amount).is_not(None),
                   QuotaLedger.created_at >= start, QuotaLedger.created_at < end)
            .order_by(QuotaLedger.created_at, QuotaLedger.id)
        )
        return list(self.session.exec(stmt).all())

    def teacher_names(self) -> dict[int, str]:
        return {t.id: t.name for t in self.session.exec(select(Teacher)).all()}

    # ---------- teacher pay ----------
    def taught_checkins(self, start: date, end: date) -> list[tuple[Attendance, Student, str | None]]:
        """Present check-ins with a teacher in [start, end], with the course of the package (None = pay-per-visit)."""
        stmt = (
            select(Attendance, Student, Course.name)
            .join(Student, Student.id == Attendance.student_id)
            .outerjoin(Enrollment, Enrollment.id == Attendance.enrollment_id)
            .outerjoin(Course, Course.id == Enrollment.course_id)
            .where(Attendance.attend_date >= start, Attendance.attend_date <= end,
                   col(Attendance.teacher_id).is_not(None), Attendance.status == AttendanceStatus.present.value)
            .order_by(Attendance.attend_date, col(Attendance.check_in_at), Attendance.id)
        )
        return list(self.session.exec(stmt).all())

    def teacher_parts(self, ids: set[int]) -> dict[int, list[AttendanceTeacher]]:
        """'Multiple teachers' parts of these check-ins, in time order."""
        out: dict[int, list[AttendanceTeacher]] = {}
        if not ids:
            return out
        for p in self.session.exec(select(AttendanceTeacher).where(col(AttendanceTeacher.attendance_id).in_(ids))
                                   .order_by(AttendanceTeacher.start_at, AttendanceTeacher.id)).all():
            out.setdefault(p.attendance_id, []).append(p)
        return out

    def usage_for(self, enrollment_ids: set[int]) -> dict[int, list[tuple[int, Decimal]]]:
        """enrollment id -> (attendance id, units) of every check-in that used it, oldest first."""
        if not enrollment_ids:
            return {}
        rows = self.session.exec(
            select(QuotaLedger.enrollment_id, Attendance.id, func.sum(QuotaLedger.delta))
            .join(Attendance, Attendance.id == QuotaLedger.attendance_id)
            .where(col(QuotaLedger.enrollment_id).in_(enrollment_ids), QuotaLedger.reason == LedgerReason.attend.value)
            .group_by(QuotaLedger.enrollment_id, Attendance.id, Attendance.attend_date)
            .order_by(Attendance.attend_date, Attendance.id)
        ).all()
        out: dict[int, list[tuple[int, Decimal]]] = {}
        for eid, aid, total in rows:
            if Decimal(str(total or 0)) != 0:
                out.setdefault(eid, []).append((aid, -Decimal(str(total))))
        return out

    def earned_rows(self, start: date, end: date) -> list[tuple[Attendance, Enrollment, Course, Student, Decimal]]:
        """Package units used by attendance dated in [start, end] (net of corrections), one row per attendance."""
        units = func.sum(QuotaLedger.delta)
        stmt = (
            select(Attendance, Enrollment, Course, Student, units)
            .join(Attendance, Attendance.id == QuotaLedger.attendance_id)
            .join(Enrollment, Enrollment.id == QuotaLedger.enrollment_id)
            .join(Course, Course.id == Enrollment.course_id)
            .join(Student, Student.id == Attendance.student_id)
            .where(QuotaLedger.reason == LedgerReason.attend.value,
                   Attendance.attend_date >= start, Attendance.attend_date <= end)
            .group_by(Attendance.id, Enrollment.id, Course.id, Student.id)
            .order_by(Attendance.attend_date, Attendance.id)
        )
        return [(a, e, c, s, -Decimal(str(u or 0))) for a, e, c, s, u in self.session.exec(stmt).all()
                if Decimal(str(u or 0)) != 0]

    def payments_between(self, start: datetime, end: datetime) -> list[tuple[Payment, Enrollment, Student, Course, int | None]]:
        stmt = (
            select(Payment, Enrollment, Student, Course, Course.teacher_id)
            .join(Enrollment, Enrollment.id == Payment.enrollment_id)
            .join(Student, Student.id == Enrollment.student_id)
            .join(Course, Course.id == Enrollment.course_id)
            .where(Payment.paid_at >= start, Payment.paid_at < end, col(Payment.voided_at).is_(None))
            .order_by(Payment.paid_at, Payment.id)
        )
        return list(self.session.exec(stmt).all())

    def adjustments(self, year: int, month: int) -> list[TeacherPayAdjustment]:
        return list(self.session.exec(
            select(TeacherPayAdjustment)
            .where(TeacherPayAdjustment.year == year, TeacherPayAdjustment.month == month)
            .order_by(TeacherPayAdjustment.created_at, TeacherPayAdjustment.id)
        ).all())

    def user_names(self, ids: set[int]) -> dict[int, str]:
        if not ids:
            return {}
        return {u.id: u.display_name for u in self.session.exec(select(StaffUser).where(col(StaffUser.id).in_(ids))).all()}

    # ---------- deleted courses (Clean up) ----------
    def purged_totals(self, start: date, end: date) -> list[PurgedTotal]:
        return list(self.session.exec(
            select(PurgedTotal).where(PurgedTotal.day >= start, PurgedTotal.day <= end)
            .order_by(PurgedTotal.day, PurgedTotal.id)).all())

    def purges_by_id(self) -> dict[int, CoursePurge]:
        return {p.id: p for p in self.session.exec(select(CoursePurge)).all()}

    # ---------- to-do ----------
    def missing_fees(self, limit: int = 200) -> list[tuple[Attendance, Student]]:
        """Pay-per-visit check-ins without a fee yet: the visit has not been charged."""
        stmt = (
            select(Attendance, Student)
            .join(Student, Student.id == Attendance.student_id)
            .where(Attendance.status == AttendanceStatus.present.value, col(Attendance.pay_per_visit).is_(True),
                   col(Attendance.enrollment_id).is_(None), col(Attendance.fee).is_(None))
            .order_by(col(Attendance.attend_date).desc(), col(Attendance.id).desc())
            .limit(limit)
        )
        return list(self.session.exec(stmt).all())
