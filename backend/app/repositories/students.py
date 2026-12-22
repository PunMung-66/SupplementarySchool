from sqlalchemy import func
from sqlmodel import col, or_, select

from ..models import Student
from .base import BaseRepository


class StudentRepository(BaseRepository[Student]):
    model = Student

    def codes_with_prefix(self, prefix: str) -> list[str]:
        return list(self.session.exec(
            select(Student.student_code).where(col(Student.student_code).startswith(prefix))
        ).all())

    def page(self, q: str | None, status: str | None, offset: int, limit: int) -> tuple[list[Student], int]:
        """One page of the search, and how many match in all."""
        stmt = self._filtered(select(Student), q, status)
        total = self.session.exec(self._filtered(select(func.count()).select_from(Student), q, status)).one()
        return list(self.session.exec(stmt.order_by(Student.student_code).offset(offset).limit(limit)).all()), int(total)

    @staticmethod
    def _filtered(stmt, q: str | None, status: str | None):
        if q:
            like = f"%{q.strip()}%"
            stmt = stmt.where(or_(
                col(Student.nickname).ilike(like), col(Student.first_name).ilike(like),
                col(Student.last_name).ilike(like), col(Student.student_code).ilike(like),
            ))
        if status:
            stmt = stmt.where(Student.status == status)
        return stmt.where(col(Student.is_archived) == False)  # noqa: E712 - deleted students are hidden

    def search(self, q: str | None, status: str | None, limit: int = 500) -> list[Student]:
        stmt = select(Student)
        if q:
            like = f"%{q.strip()}%"
            stmt = stmt.where(or_(
                col(Student.nickname).ilike(like),
                col(Student.first_name).ilike(like),
                col(Student.last_name).ilike(like),
                col(Student.student_code).ilike(like),
            ))
        if status:
            stmt = stmt.where(Student.status == status)
        stmt = stmt.where(col(Student.is_archived) == False)  # noqa: E712
        return list(self.session.exec(stmt.order_by(Student.student_code).limit(limit)).all())

    def by_code(self, code: str) -> Student | None:
        return self.session.exec(select(Student).where(func.upper(Student.student_code) == code.upper())).first()

    def by_ids(self, ids: set[int]) -> dict[int, Student]:
        if not ids:
            return {}
        return {s.id: s for s in self.session.exec(select(Student).where(col(Student.id).in_(ids))).all()}
