from decimal import Decimal

from sqlalchemy import func
from sqlmodel import col, select

from ..models import Attendance, Enrollment, QuotaLedger, StaffUser
from .base import BaseRepository


class EnrollmentRepository(BaseRepository[Enrollment]):
    model = Enrollment

    def for_student(self, student_id: int) -> list[Enrollment]:
        return list(self.session.exec(
            select(Enrollment).where(Enrollment.student_id == student_id)
            .order_by(col(Enrollment.purchased_at).desc(), col(Enrollment.id).desc())
        ).all())

    def by_ids(self, ids: set[int]) -> dict[int, Enrollment]:
        if not ids:
            return {}
        return {e.id: e for e in self.session.exec(select(Enrollment).where(col(Enrollment.id).in_(ids))).all()}

    def by_classes(self, class_ids: set[int]) -> list[Enrollment]:
        if not class_ids:
            return []
        return list(self.session.exec(select(Enrollment).where(col(Enrollment.class_id).in_(class_ids))).all())

    def all(self) -> list[Enrollment]:
        return list(self.session.exec(select(Enrollment)).all())

    # ---- ledger ----
    def add_ledger(self, row: QuotaLedger) -> None:
        self.session.add(row)

    def remaining_for(self, ids: set[int]) -> dict[int, Decimal]:
        """Remaining quota = SUM(delta) per enrollment."""
        if not ids:
            return {}
        rows = self.session.exec(
            select(QuotaLedger.enrollment_id, func.coalesce(func.sum(QuotaLedger.delta), 0))
            .where(col(QuotaLedger.enrollment_id).in_(ids))
            .group_by(QuotaLedger.enrollment_id)
        ).all()
        out = {i: Decimal(0) for i in ids}
        out.update({eid: Decimal(str(total)) for eid, total in rows})
        return out

    def for_course(self, course_id: int) -> list[Enrollment]:
        return list(self.session.exec(select(Enrollment).where(Enrollment.course_id == course_id).order_by(Enrollment.id)).all())

    def missed_classes(self, enrollment_id: int) -> list[Attendance]:
        """Leaves and absences booked on a student course, oldest first."""
        return list(self.session.exec(
            select(Attendance).where(Attendance.enrollment_id == enrollment_id, Attendance.status != "present")
            .order_by(Attendance.attend_date, Attendance.id)
        ).all())

    def attendance_totals(self, attendance_id: int) -> dict[int, Decimal]:
        """Net delta already booked for one attendance row, per enrollment."""
        rows = self.session.exec(
            select(QuotaLedger.enrollment_id, func.sum(QuotaLedger.delta))
            .where(QuotaLedger.attendance_id == attendance_id)
            .group_by(QuotaLedger.enrollment_id)
        ).all()
        return {eid: Decimal(str(total)) for eid, total in rows}

    def ledger_with_details(self, enrollment_id: int) -> list[tuple[QuotaLedger, str, object]]:
        return list(self.session.exec(
            select(QuotaLedger, StaffUser.display_name, Attendance.attend_date)
            .join(StaffUser, StaffUser.id == QuotaLedger.created_by)
            .join(Attendance, Attendance.id == QuotaLedger.attendance_id, isouter=True)
            .where(QuotaLedger.enrollment_id == enrollment_id)
            .order_by(QuotaLedger.created_at, QuotaLedger.id)
        ).all())

    def ledger_rows(self, enrollment_id: int) -> list[QuotaLedger]:
        return list(self.session.exec(select(QuotaLedger).where(QuotaLedger.enrollment_id == enrollment_id)).all())

    def delete_with_ledger(self, enr: Enrollment) -> None:
        """Remove a never-used, never-paid package together with its purchase ledger row (a mistake undone)."""
        for row in self.ledger_rows(enr.id):
            self.session.delete(row)
        self.session.flush()
        self.session.delete(enr)
        self.session.commit()
