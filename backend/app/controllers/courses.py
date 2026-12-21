from fastapi import APIRouter

from ..deps import CourseServiceDep, NowDep, QuotaServiceDep, StaffDep
from ..schemas import CourseIn, CourseOut, CourseUpdate, EnrollmentCreate, EnrollmentOut, EnrollmentUpdate, LedgerOut, QuotaAdjustIn

from ..services.search import search

router = APIRouter(prefix="/api", tags=["courses & packages"])


@router.get("/courses", response_model=list[CourseOut])
def list_courses(_: StaffDep, svc: CourseServiceDep, active_only: bool = False, q: str | None = None):
    return search(svc.list(active_only), q, "name", "subject", "level")


@router.post("/courses", response_model=CourseOut, status_code=201)
def create_course(data: CourseIn, _: StaffDep, svc: CourseServiceDep, now: NowDep):
    return svc.create(data, now)


@router.patch("/courses/{course_id}", response_model=CourseOut)
def update_course(course_id: int, data: CourseUpdate, _: StaffDep, svc: CourseServiceDep, now: NowDep):
    return svc.update(course_id, data, now)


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


@router.get("/enrollments/{enrollment_id}", response_model=EnrollmentOut)
def get_package(enrollment_id: int, _: StaffDep, svc: QuotaServiceDep, now: NowDep):
    return svc.describe([svc.get(enrollment_id)], now)[0]


@router.patch("/enrollments/{enrollment_id}", response_model=EnrollmentOut)
def update_package(enrollment_id: int, data: EnrollmentUpdate, _: StaffDep, svc: QuotaServiceDep, now: NowDep):
    """Assign the package to a regular class (or clear it) / edit the note."""
    return svc.describe([svc.update(enrollment_id, data)], now)[0]


@router.post("/enrollments/{enrollment_id}/adjust", response_model=EnrollmentOut)
def adjust_quota(enrollment_id: int, data: QuotaAdjustIn, user: StaffDep, svc: QuotaServiceDep, now: NowDep):
    return svc.describe([svc.adjust(enrollment_id, data, user.id, now)], now)[0]


@router.get("/enrollments/{enrollment_id}/ledger", response_model=list[LedgerOut])
def ledger(enrollment_id: int, _: StaffDep, svc: QuotaServiceDep):
    return svc.ledger(enrollment_id)
