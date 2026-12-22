from __future__ import annotations  # "list[...]" below must not resolve to the method named list (Python < 3.14)

from datetime import datetime

from ..errors import Invalid, NotFound
from ..models import Course, Enrollment, QuotaUnit, SchoolClass
from ..repositories.courses import CourseRepository
from ..repositories.schedule import TeacherRepository
from ..schemas import CourseIn, CourseOut, CourseUpdate, RemoveOut
from .removal import remove_or_archive


class CourseService:
    def __init__(self, courses: CourseRepository, teachers: TeacherRepository | None = None):
        self.courses = courses
        self.teachers = teachers

    def get(self, course_id: int) -> Course:
        c = self.courses.get(course_id)
        if c is None or c.is_archived:
            raise NotFound("ไม่พบคอร์ส")
        return c

    def list(self, active_only: bool = False) -> list[Course]:
        return self.courses.list(active_only)

    def describe(self, items: list[Course]) -> list[CourseOut]:
        names = {t.id: t.name for t in self.teachers.by_ids({c.teacher_id for c in items if c.teacher_id}).values()} \
            if self.teachers else {}
        out = []
        for c in items:
            o = CourseOut.model_validate(c)
            o.teacher_name = names.get(c.teacher_id)
            out.append(o)
        return out

    def _validate(self, c: Course) -> None:
        if c.absent_deducts and c.quota_unit != QuotaUnit.session.value:
            raise Invalid("การหักโควตาเมื่อขาดเรียน ใช้ได้กับคอร์สแบบนับครั้งเท่านั้น")
        if c.teacher_id is not None and self.teachers is not None:
            t = self.teachers.get(c.teacher_id)
            if t is None or t.is_archived:
                raise NotFound("ไม่พบครู")

    def create(self, data: CourseIn, now: datetime) -> Course:
        c = Course(**data.model_dump(), created_at=now, updated_at=now)
        self._validate(c)
        return self.courses.save(c)

    def update(self, course_id: int, data: CourseUpdate, now: datetime) -> Course:
        c = self.get(course_id)
        if data.no_makeup is not None and data.no_makeup != c.no_makeup:
            raise Invalid("เปลี่ยนแบบชดเชยได้ / ไม่ชดเชย ไม่ได้ ถ้าต้องการเปลี่ยน ให้ลบคอร์สแล้วสร้างใหม่")
        for k, v in data.model_dump(exclude_unset=True).items():
            if isinstance(v, str):
                v = v.strip() or None
            if k in ("name", "price", "quota_unit", "quota_amount", "absent_deducts", "no_makeup", "is_active") and v is None:
                continue
            setattr(c, k, v)
        self._validate(c)
        c.updated_at = now
        return self.courses.save(c)

    def remove(self, course_id: int) -> RemoveOut:
        c = self.get(course_id)
        refs = self.courses.count(Enrollment.course_id, c.id) + self.courses.count(SchoolClass.course_id, c.id)
        return remove_or_archive(self.courses, c, refs, "คอร์ส")
