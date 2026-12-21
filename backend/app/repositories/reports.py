"""Read-only queries for the money reports (plus the pay adjustment table)."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import func
from sqlmodel import col, select

from ..models import (
    Attendance, AttendanceStatus, ClassSession, Course, Enrollment, LedgerReason, Payment, QuotaLedger, SchoolClass,
    SessionStatus, StaffUser, Student, Teacher, TeacherPayAdjustment,
)
from .base import BaseRepository


class ReportRepository(BaseRepository[TeacherPayAdjustment]):
    model = TeacherPayAdjustment

    # ---------- revenue ----------
    def sales(self, start: datetime, end: datetime) -> list[tuple[Enrollment, Student, Course, int | None]]:
        """Packages bought in [start, end) with the teacher of their class (if any)."""
        stmt = (
            select(Enrollment, Student, Course, SchoolClass.teacher_id)
            .join(Student, Student.id == Enrollment.student_id)
            .join(Course, Course.id == Enrollment.course_id)
            .outerjoin(SchoolClass, SchoolClass.id == Enrollment.class_id)
            .where(Enrollment.purchased_at >= start, Enrollment.purchased_at < end)
            .order_by(Enrollment.purchased_at, Enrollment.id)
        )
        return list(self.session.exec(stmt).all())

    def visit_fees(self, start: date, end: date) -> list[tuple[Attendance, Student, str | None]]:
        """Pay-per-visit fees (no package) with attend_date in [start, end], plus the course of the session's class."""
        stmt = (
            select(Attendance, Student, Course.name)
            .join(Student, Student.id == Attendance.student_id)
            .outerjoin(ClassSession, ClassSession.id == Attendance.session_id)
            .outerjoin(SchoolClass, SchoolClass.id == ClassSession.class_id)
            .outerjoin(Course, Course.id == SchoolClass.course_id)
            .where(Attendance.attend_date >= start, Attendance.attend_date <= end,
                   col(Attendance.enrollment_id).is_(None), col(Attendance.fee).is_not(None))
            .order_by(Attendance.attend_date, Attendance.id)
        )
        return list(self.session.exec(stmt).all())

    def refunds(self, start: datetime, end: datetime) -> list[tuple[QuotaLedger, Enrollment, Student, Course, int | None]]:
        stmt = (
            select(QuotaLedger, Enrollment, Student, Course, SchoolClass.teacher_id)
            .join(Enrollment, Enrollment.id == QuotaLedger.enrollment_id)
            .join(Student, Student.id == Enrollment.student_id)
            .join(Course, Course.id == Enrollment.course_id)
            .outerjoin(SchoolClass, SchoolClass.id == Enrollment.class_id)
            .where(QuotaLedger.reason == LedgerReason.refund.value, col(QuotaLedger.amount).is_not(None),
                   QuotaLedger.created_at >= start, QuotaLedger.created_at < end)
            .order_by(QuotaLedger.created_at, QuotaLedger.id)
        )
        return list(self.session.exec(stmt).all())

    def teacher_names(self) -> dict[int, str]:
        return {t.id: t.name for t in self.session.exec(select(Teacher)).all()}

    # ---------- teacher pay ----------
    def taught_sessions(self, start: date, end: date) -> list[tuple[ClassSession, SchoolClass | None, str | None]]:
        stmt = (
            select(ClassSession, SchoolClass, Course.name)
            .outerjoin(SchoolClass, SchoolClass.id == ClassSession.class_id)
            .outerjoin(Course, Course.id == SchoolClass.course_id)
            .where(ClassSession.session_date >= start, ClassSession.session_date <= end,
                   ClassSession.status == SessionStatus.normal.value)
            .order_by(ClassSession.session_date, ClassSession.start_time, ClassSession.id)
        )
        return list(self.session.exec(stmt).all())

    def present_per_session(self, session_ids: set[int]) -> dict[int, int]:
        if not session_ids:
            return {}
        rows = self.session.exec(
            select(Attendance.session_id, func.count(Attendance.id))
            .where(col(Attendance.session_id).in_(session_ids), Attendance.status == AttendanceStatus.present.value)
            .group_by(Attendance.session_id)
        ).all()
        return {sid: n for sid, n in rows}

    def private_lessons(self, start: date, end: date) -> list[tuple[Attendance, Student, str | None]]:
        """Attendance with a teacher but no scheduled session (e.g. one-to-one lessons)."""
        stmt = (
            select(Attendance, Student, Course.name)
            .join(Student, Student.id == Attendance.student_id)
            .outerjoin(Enrollment, Enrollment.id == Attendance.enrollment_id)
            .outerjoin(Course, Course.id == Enrollment.course_id)
            .where(Attendance.attend_date >= start, Attendance.attend_date <= end,
                   col(Attendance.teacher_id).is_not(None), col(Attendance.session_id).is_(None),
                   Attendance.status == AttendanceStatus.present.value)
            .order_by(Attendance.attend_date, Attendance.id)
        )
        return list(self.session.exec(stmt).all())

    def earned_rows(self, start: date, end: date) -> list[tuple[Attendance, Enrollment, Course, Student, int | None, Decimal]]:
        """Package units used by attendance dated in [start, end] (net of corrections), one row per attendance."""
        units = func.sum(QuotaLedger.delta)
        stmt = (
            select(Attendance, Enrollment, Course, Student, SchoolClass.teacher_id, units)
            .join(Attendance, Attendance.id == QuotaLedger.attendance_id)
            .join(Enrollment, Enrollment.id == QuotaLedger.enrollment_id)
            .join(Course, Course.id == Enrollment.course_id)
            .join(Student, Student.id == Attendance.student_id)
            .outerjoin(SchoolClass, SchoolClass.id == Enrollment.class_id)
            .where(QuotaLedger.reason == LedgerReason.attend.value,
                   Attendance.attend_date >= start, Attendance.attend_date <= end)
            .group_by(Attendance.id, Enrollment.id, Course.id, Student.id, SchoolClass.teacher_id)
            .order_by(Attendance.attend_date, Attendance.id)
        )
        return [(a, e, c, s, t, -Decimal(str(u or 0))) for a, e, c, s, t, u in self.session.exec(stmt).all()
                if Decimal(str(u or 0)) != 0]

    def payments_between(self, start: datetime, end: datetime) -> list[tuple[Payment, Enrollment, Student, Course, int | None]]:
        stmt = (
            select(Payment, Enrollment, Student, Course, SchoolClass.teacher_id)
            .join(Enrollment, Enrollment.id == Payment.enrollment_id)
            .join(Student, Student.id == Enrollment.student_id)
            .join(Course, Course.id == Enrollment.course_id)
            .outerjoin(SchoolClass, SchoolClass.id == Enrollment.class_id)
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

    # ---------- to-do ----------
    def missing_fees(self, limit: int = 200) -> list[tuple[Attendance, Student]]:
        """Present without a package and without a fee: the visit has not been charged yet."""
        stmt = (
            select(Attendance, Student)
            .join(Student, Student.id == Attendance.student_id)
            .where(Attendance.status == AttendanceStatus.present.value,
                   col(Attendance.enrollment_id).is_(None), col(Attendance.fee).is_(None))
            .order_by(col(Attendance.attend_date).desc(), col(Attendance.id).desc())
            .limit(limit)
        )
        return list(self.session.exec(stmt).all())
