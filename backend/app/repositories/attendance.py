from datetime import date

from sqlmodel import col, select, update, delete

from ..models import Attendance, AttendanceEdit, AttendanceStatus, QuotaLedger, StaffUser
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

    def session_ids_for_student(self, student_id: int, start: date, end: date) -> set[int]:
        return set(self.session.exec(
            select(Attendance.session_id).where(
                Attendance.student_id == student_id, col(Attendance.session_id).is_not(None),
                Attendance.attend_date >= start, Attendance.attend_date <= end,
            )
        ).all())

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

    # ---- edit history ----
    def delete_record(self, rec: Attendance) -> None:
        """Delete one attendance row and unlink everything that points at it, then commit."""
        s = self.session
        s.exec(update(QuotaLedger).where(QuotaLedger.attendance_id == rec.id).values(attendance_id=None))
        s.exec(update(Attendance).where(Attendance.makeup_for_id == rec.id).values(makeup_for_id=None))
        s.exec(delete(AttendanceEdit).where(AttendanceEdit.attendance_id == rec.id))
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
