from __future__ import annotations  # "list[...]" below must not resolve to the method named list (Python < 3.14)

from sqlmodel import col, select

from ..models import Course
from .base import BaseRepository


class CourseRepository(BaseRepository[Course]):
    model = Course

    def list(self, active_only: bool = False) -> list[Course]:
        stmt = select(Course).where(col(Course.is_archived).is_(False))
        if active_only:
            stmt = stmt.where(col(Course.is_active).is_(True))
        return list(self.session.exec(stmt.order_by(Course.name, Course.id)).all())

    def by_ids(self, ids: set[int]) -> dict[int, Course]:
        if not ids:
            return {}
        return {c.id: c for c in self.session.exec(select(Course).where(col(Course.id).in_(ids))).all()}
