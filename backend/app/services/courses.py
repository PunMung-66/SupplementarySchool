from datetime import datetime

from ..errors import Invalid, NotFound
from ..models import Course, QuotaUnit
from ..repositories.courses import CourseRepository
from ..schemas import CourseIn, CourseUpdate


class CourseService:
    def __init__(self, courses: CourseRepository):
        self.courses = courses

    def get(self, course_id: int) -> Course:
        c = self.courses.get(course_id)
        if c is None:
            raise NotFound("ไม่พบคอร์ส")
        return c

    def list(self, active_only: bool = False) -> list[Course]:
        return self.courses.list(active_only)

    @staticmethod
    def _validate(c: Course) -> None:
        if c.absent_deducts and c.quota_unit != QuotaUnit.session.value:
            raise Invalid("การหักโควตาเมื่อขาดเรียน ใช้ได้กับคอร์สแบบนับครั้งเท่านั้น")

    def create(self, data: CourseIn, now: datetime) -> Course:
        c = Course(**data.model_dump(), created_at=now, updated_at=now)
        self._validate(c)
        return self.courses.save(c)

    def update(self, course_id: int, data: CourseUpdate, now: datetime) -> Course:
        c = self.get(course_id)
        for k, v in data.model_dump(exclude_unset=True).items():
            if isinstance(v, str):
                v = v.strip() or None
            if k in ("name", "price", "quota_unit", "quota_amount", "absent_deducts", "is_active") and v is None:
                continue
            setattr(c, k, v)
        self._validate(c)
        c.updated_at = now
        return self.courses.save(c)
