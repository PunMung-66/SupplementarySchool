from datetime import date

from sqlmodel import col, select, update, delete

from ..models import Attendance, AttendanceEdit, AttendanceStatus, AttendanceTeacher, Enrollment, Payment, QuotaLedger, StaffUser
from .base import BaseRepository


class AttendanceRepository(BaseRepository[Attendance]):
    model = Attendance

    def day_record(self, student_id: int, day: date) -> Attendance | None:
        return self.session.exec(
            select(Attendance)
            .where(Attendance.student_id == student_id, Attendance.attend_date == day)
            .order_by(col(Attendance.id).desc())
        ).first()

    def day_records(self, student_id: int, day: date) -> list[Attendance]:
        return list(self.session.exec(
            select(Attendance)
            .where(Attendance.student_id == student_id, Attendance.attend_date == day)
            .order_by(Attendance.id)
        ).all())

    def on_date(self, day: date) -> list[Attendance]:
        return list(self.session.exec(select(Attendance).where(Attendance.attend_date == day)).all())

    def last_with(self, student_id: int, enrollment_ids: set[int] | None = None, course_id: int | None = None,
                  no_package: bool = False, teacher_set: bool = False) -> Attendance | None:
        """The student's most recent check-in matching the filters (used for 'same as last time' defaults)."""
        stmt = select(Attendance).where(Attendance.student_id == student_id)
        if enrollment_ids is not None:
            stmt = stmt.where(col(Attendance.enrollment_id).in_(enrollment_ids or {-1}))
        if course_id is not None:
            stmt = stmt.join(Enrollment, Enrollment.id == Attendance.enrollment_id).where(Enrollment.course_id == course_id)
        if no_package:
            stmt = stmt.where(col(Attendance.enrollment_id).is_(None))
        if teacher_set:
            stmt = stmt.where(col(Attendance.teacher_id).is_not(None))
        return self.session.exec(stmt.order_by(col(Attendance.attend_date).desc(), col(Attendance.id).desc())).first()

    def makeup_of(self, leave_id: int) -> Attendance | None:
        return self.session.exec(select(Attendance).where(Attendance.makeup_for_id == leave_id)).first()

    def leaves_without_makeup(self, student_id: int) -> list[Attendance]:
        made_up = select(Attendance.makeup_for_id).where(col(Attendance.makeup_for_id).is_not(None))
        return list(self.session.exec(
            select(Attendance).where(
                Attendance.student_id == student_id,
                Attendance.status == AttendanceStatus.leave.value,
                col(Attendance.id).not_in(made_up),
            ).order_by(col(Attendance.attend_date).desc())
        ).all())

    def in_range(self, start: date, end: date, student_id: int | None = None) -> list[Attendance]:
        """Records with start <= attend_date < end."""
        stmt = select(Attendance).where(Attendance.attend_date >= start, Attendance.attend_date < end)
        if student_id is not None:
            stmt = stmt.where(Attendance.student_id == student_id)
        return list(self.session.exec(
            stmt.order_by(Attendance.attend_date, col(Attendance.check_in_at), Attendance.id)
        ).all())

    def unassigned(self, limit: int = 500) -> list[Attendance]:
        """Present check-ins with no package that are not pay-per-visit: course still to choose."""
        return list(self.session.exec(
            select(Attendance).where(
                Attendance.status == AttendanceStatus.present.value,
                col(Attendance.enrollment_id).is_(None), col(Attendance.pay_per_visit).is_(False),
            ).order_by(col(Attendance.attend_date).desc(), col(Attendance.id).desc()).limit(limit)
        ).all())

    def open_before(self, day: date) -> list[Attendance]:
        """Present records before `day` with a check-in but no check-out."""
        return list(self.session.exec(
            select(Attendance).where(
                Attendance.status == AttendanceStatus.present.value,
                col(Attendance.check_in_at).is_not(None),
                col(Attendance.check_out_at).is_(None),
                Attendance.attend_date < day,
            ).order_by(Attendance.attend_date, Attendance.id)
        ).all())

    # ---- several teachers in one check-in ----
    def parts_of(self, ids: set[int]) -> dict[int, list[AttendanceTeacher]]:
        """Teacher parts of these check-ins, each list in time order (no key = one teacher for all of it)."""
        out: dict[int, list[AttendanceTeacher]] = {}
        if not ids:
            return out
        for p in self.session.exec(
            select(AttendanceTeacher).where(col(AttendanceTeacher.attendance_id).in_(ids))
            .order_by(AttendanceTeacher.start_at, AttendanceTeacher.id)
        ).all():
            out.setdefault(p.attendance_id, []).append(p)
        return out

    def set_parts(self, attendance_id: int, parts: list[AttendanceTeacher]) -> None:
        """Replace the teacher parts of one check-in (no commit)."""
        self.session.exec(delete(AttendanceTeacher).where(AttendanceTeacher.attendance_id == attendance_id))
        for p in parts:
            p.attendance_id = attendance_id
            self.session.add(p)

    # ---- edit history ----
    def delete_record(self, rec: Attendance) -> None:
        """Delete one attendance row and unlink everything that points at it, then commit."""
        s = self.session
        s.exec(update(QuotaLedger).where(QuotaLedger.attendance_id == rec.id).values(attendance_id=None))
        # only voided per-visit payments can be left (the service refuses otherwise): keep them, unlinked
        s.exec(update(Payment).where(Payment.attendance_id == rec.id).values(attendance_id=None))
        s.exec(update(Attendance).where(Attendance.makeup_for_id == rec.id).values(makeup_for_id=None))
        s.exec(delete(AttendanceEdit).where(AttendanceEdit.attendance_id == rec.id))
        s.exec(delete(AttendanceTeacher).where(AttendanceTeacher.attendance_id == rec.id))
        s.delete(rec)
        s.commit()

    def add_edit(self, edit: AttendanceEdit) -> None:
        self.session.add(edit)

    def edited_ids(self, ids: list[int]) -> set[int]:
        if not ids:
            return set()
        return set(self.session.exec(
            select(AttendanceEdit.attendance_id).where(col(AttendanceEdit.attendance_id).in_(ids)).distinct()
        ).all())

    def edits_with_editor(self, attendance_id: int) -> list[tuple[AttendanceEdit, str]]:
        return list(self.session.exec(
            select(AttendanceEdit, StaffUser.display_name)
            .join(StaffUser, StaffUser.id == AttendanceEdit.edited_by)
            .where(AttendanceEdit.attendance_id == attendance_id)
            .order_by(AttendanceEdit.edited_at, AttendanceEdit.id)
        ).all())
