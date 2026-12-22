from __future__ import annotations  # "list[...]" below must not resolve to the method named list (Python < 3.14)

from datetime import date

from sqlmodel import col, or_, select

from ..models import Room, SchoolClass, Teacher
from .base import BaseRepository


class TeacherRepository(BaseRepository[Teacher]):
    model = Teacher

    def list(self, active_only: bool = False, archived: bool = False) -> list[Teacher]:
        stmt = select(Teacher)
        if not archived:
            stmt = stmt.where(col(Teacher.is_archived).is_(False))
        if active_only:
            stmt = stmt.where(col(Teacher.is_active).is_(True))
        return list(self.session.exec(stmt.order_by(Teacher.name)).all())

    def by_name(self, name: str) -> Teacher | None:
        return self.session.exec(select(Teacher).where(Teacher.name == name)).first()

    def by_ids(self, ids: set[int]) -> dict[int, Teacher]:
        if not ids:
            return {}
        return {t.id: t for t in self.session.exec(select(Teacher).where(col(Teacher.id).in_(ids))).all()}


class RoomRepository(BaseRepository[Room]):
    model = Room

    def list(self) -> list[Room]:
        return list(self.session.exec(select(Room).where(col(Room.is_archived).is_(False)).order_by(Room.name)).all())

    def by_name(self, name: str) -> Room | None:
        return self.session.exec(select(Room).where(Room.name == name)).first()

    def by_ids(self, ids: set[int]) -> dict[int, Room]:
        if not ids:
            return {}
        return {r.id: r for r in self.session.exec(select(Room).where(col(Room.id).in_(ids))).all()}


class ClassRepository(BaseRepository[SchoolClass]):
    model = SchoolClass

    def list(self, teacher_id: int | None = None) -> list[SchoolClass]:
        stmt = select(SchoolClass).where(col(SchoolClass.is_archived).is_(False))
        if teacher_id is not None:
            stmt = stmt.where(SchoolClass.teacher_id == teacher_id)
        return list(self.session.exec(
            stmt.order_by(SchoolClass.weekday, SchoolClass.start_time, SchoolClass.id)
        ).all())

    def by_ids(self, ids: set[int]) -> dict[int, SchoolClass]:
        if not ids:
            return {}
        return {c.id: c for c in self.session.exec(select(SchoolClass).where(col(SchoolClass.id).in_(ids))).all()}

    def overlapping_range(self, start: date, end: date) -> list[SchoolClass]:
        """Classes whose [start_date, end_date] overlaps [start, end]."""
        return list(self.session.exec(
            select(SchoolClass).where(
                SchoolClass.start_date <= end,
                or_(col(SchoolClass.end_date).is_(None), col(SchoolClass.end_date) >= start),
            )
        ).all())
