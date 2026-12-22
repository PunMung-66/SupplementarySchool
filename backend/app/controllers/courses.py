from fastapi import APIRouter

from ..deps import CourseServiceDep, CourseTypeServiceDep, NowDep, QuotaServiceDep, StaffDep
from ..errors import Invalid
from ..schemas import (CourseIn, CourseOut, CourseTypeChangeOut, CourseTypePreviewOut, CourseUpdate, EndCourseOut, EnrollmentCreate, EnrollmentOut, EnrollmentPageOut,
                       EnrollmentUpdate, LedgerOut, QuotaAdjustIn, RemoveOut)
from pydantic import BaseModel

from ..services.search import search

router = APIRouter(prefix="/api", tags=["courses & packages"])


@router.get("/courses", response_model=list[CourseOut])
def list_courses(_: StaffDep, svc: CourseServiceDep, active_only: bool = False, q: str | None = None):
    return search(svc.describe(svc.list(active_only)), q, "name", "subject", "level", "teacher_name")


@router.post("/courses", response_model=CourseOut, status_code=201)
def create_course(data: CourseIn, _: StaffDep, svc: CourseServiceDep, now: NowDep):
    return svc.describe([svc.create(data, now)])[0]


@router.patch("/courses/{course_id}", response_model=CourseOut)
def update_course(course_id: int, data: CourseUpdate, user: StaffDep, svc: CourseServiceDep, types: CourseTypeServiceDep, now: NowDep):
    """Edit a course. Changing no_makeup re-books the leaves / absences of every student still taking it
    (see GET /courses/{id}/type-preview first)."""
    c = svc.get(course_id)
    if data.no_makeup is not None and data.no_makeup != c.no_makeup:
        types.apply(c, data.no_makeup, user.id, now)
    return svc.describe([svc.update(course_id, data, now)])[0]


@router.get("/courses/{course_id}/type-preview", response_model=CourseTypePreviewOut)
def course_type_preview(course_id: int, no_makeup: bool, user: StaffDep, types: CourseTypeServiceDep, now: NowDep):
    """What switching make-up allowed / no make-up would change: earned revenue per month and per student."""
    return types.preview(course_id, no_makeup, user.id, now)


@router.get("/courses/{course_id}/type-changes", response_model=list[CourseTypeChangeOut])
def course_type_changes(course_id: int, _: StaffDep, types: CourseTypeServiceDep):
    return types.history(course_id)


@router.delete("/courses/{course_id}", response_model=RemoveOut)
def remove_course(course_id: int, _: StaffDep, svc: CourseServiceDep, quota: QuotaServiceDep, now: NowDep):
    """Delete for real when no package / timetable uses it, otherwise archive (hidden, history kept).
    Refused while a student is still taking it (end their course first)."""
    svc.get(course_id)
    if who := quota.takers(course_id, now):
        raise Invalid(f"ลบไม่ได้: ยังมีนักเรียนเรียนคอร์สนี้อยู่ ({', '.join(who)}) กด End course ให้ครบก่อน")
    return svc.remove(course_id)


@router.get("/students/{student_id}/enrollments", response_model=list[EnrollmentOut])
def student_packages(student_id: int, _: StaffDep, svc: QuotaServiceDep, now: NowDep):
    return svc.for_student(student_id, now)


@router.post("/students/{student_id}/enrollments", response_model=EnrollmentOut, status_code=201)
def sell_package(student_id: int, data: EnrollmentCreate, user: StaffDep, svc: QuotaServiceDep, now: NowDep):
    return svc.describe([svc.sell(student_id, data, user.id, now)], now)[0]


@router.get("/enrollments/alerts", response_model=list[EnrollmentOut])
def package_alerts(_: StaffDep, svc: QuotaServiceDep, now: NowDep):
    """Packages of active students that are low (<=2), used up, or recently expired."""
    return svc.alerts(now)


@router.get("/enrollments/remaining", response_model=EnrollmentPageOut)
def remaining(_: StaffDep, svc: QuotaServiceDep, now: NowDep, q: str | None = None, page: int = 1, page_size: int = 20):
    """Dashboard: what each active student has left, per course (lowest first), one page."""
    rows = svc.remaining(now, q)
    page, page_size = max(page, 1), min(max(page_size, 1), 100)
    return EnrollmentPageOut(items=rows[(page - 1) * page_size: page * page_size], total=len(rows), page=page, page_size=page_size)


class EndCourseIn(BaseModel):
    note: str | None = None


@router.get("/enrollments/{enrollment_id}/end", response_model=EndCourseOut)
def end_preview(enrollment_id: int, _: StaffDep, svc: QuotaServiceDep, now: NowDep):
    """What ending this course now means: paid vs used, the refund or what is still owed."""
    return svc.end_preview(enrollment_id, now)


@router.post("/enrollments/{enrollment_id}/end", response_model=EndCourseOut)
def end_course(enrollment_id: int, data: EndCourseIn, user: StaffDep, svc: QuotaServiceDep, now: NowDep):
    """End a course early: take off what is left, refund the unused part (or keep what is owed)."""
    return svc.end(enrollment_id, user.id, now, data.note)


@router.get("/enrollments/{enrollment_id}", response_model=EnrollmentOut)
def get_package(enrollment_id: int, _: StaffDep, svc: QuotaServiceDep, now: NowDep):
    return svc.describe([svc.get(enrollment_id)], now)[0]


@router.patch("/enrollments/{enrollment_id}", response_model=EnrollmentOut)
def update_package(enrollment_id: int, data: EnrollmentUpdate, _: StaffDep, svc: QuotaServiceDep, now: NowDep):
    """Edit a student's course: price, last day of use (expires_on), teacher, note."""
    return svc.describe([svc.update(enrollment_id, data)], now)[0]


@router.delete("/enrollments/{enrollment_id}", response_model=RemoveOut)
def remove_package(enrollment_id: int, _: StaffDep, svc: QuotaServiceDep):
    """Take the course off the student: deleted if never used / paid, otherwise archived."""
    return svc.remove(enrollment_id)


@router.post("/enrollments/{enrollment_id}/adjust", response_model=EnrollmentOut)
def adjust_quota(enrollment_id: int, data: QuotaAdjustIn, user: StaffDep, svc: QuotaServiceDep, now: NowDep):
    return svc.describe([svc.adjust(enrollment_id, data, user.id, now)], now)[0]


@router.get("/enrollments/{enrollment_id}/ledger", response_model=list[LedgerOut])
def ledger(enrollment_id: int, _: StaffDep, svc: QuotaServiceDep):
    return svc.ledger(enrollment_id)
