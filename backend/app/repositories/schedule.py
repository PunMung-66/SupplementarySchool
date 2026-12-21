from datetime import date

from sqlmodel import col, or_, select

from ..models import ClassSession, Room, SchoolClass, Teacher
from .base import BaseRepository


class TeacherRepository(BaseRepository[Teacher]):
    model = Teacher

    def list(self, active_only: bool = False) -> list[Teacher]:
        stmt = select(Teacher)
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
        return list(self.session.exec(select(Room).order_by(Room.name)).all())

    def by_name(self, name: str) -> Room | None:
        return self.session.exec(select(Room).where(Room.name == name)).first()

    def by_ids(self, ids: set[int]) -> dict[int, Room]:
        if not ids:
            return {}
        return {r.id: r for r in self.session.exec(select(Room).where(col(Room.id).in_(ids))).all()}


class ClassRepository(BaseRepository[SchoolClass]):
    model = SchoolClass

    def list(self) -> list[SchoolClass]:
        return list(self.session.exec(
            select(SchoolClass).order_by(SchoolClass.weekday, SchoolClass.start_time, SchoolClass.id)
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


class SessionRepository(BaseRepository[ClassSession]):
    model = ClassSession

    def existing_keys(self, class_ids: set[int], start: date, end: date) -> set[tuple[int, date]]:
        if not class_ids:
            return set()
        rows = self.session.exec(
            select(ClassSession.class_id, ClassSession.session_date).where(
                col(ClassSession.class_id).in_(class_ids),
                ClassSession.session_date >= start, ClassSession.session_date <= end,
            )
        ).all()
        return {(cid, d) for cid, d in rows}

    def in_range(self, start: date, end: date, teacher_id: int | None = None, room_id: int | None = None,
                 class_ids: set[int] | None = None, session_ids: set[int] | None = None) -> list[ClassSession]:
        stmt = select(ClassSession).where(ClassSession.session_date >= start, ClassSession.session_date <= end)
        if teacher_id is not None:
            stmt = stmt.where(ClassSession.teacher_id == teacher_id)
        if room_id is not None:
            stmt = stmt.where(ClassSession.room_id == room_id)
        if class_ids is not None or session_ids is not None:
            stmt = stmt.where(or_(
                col(ClassSession.class_id).in_(class_ids or set()),
                col(ClassSession.id).in_(session_ids or set()),
            ))
        return list(self.session.exec(
            stmt.order_by(ClassSession.session_date, ClassSession.start_time, ClassSession.id)
        ).all())

    def for_class_on(self, class_id: int, day: date) -> ClassSession | None:
        return self.session.exec(
            select(ClassSession).where(ClassSession.class_id == class_id, ClassSession.session_date == day)
        ).first()
