"""FastAPI dependency wiring: session -> repositories -> services, plus auth guards.
Tests can override any of these with app.dependency_overrides."""

from datetime import datetime
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlmodel import Session

from .clock import get_now
from .db import get_session
from .models import Role, StaffUser
from .repositories.attendance import AttendanceRepository
from .repositories.cards import CardRepository
from .repositories.courses import CourseRepository
from .repositories.enrollments import EnrollmentRepository
from .repositories.payments import PaymentRepository
from .repositories.reports import ReportRepository
from .repositories.settings import SettingsRepository
from .repositories.schedule import ClassRepository, RoomRepository, TeacherRepository
from .repositories.students import StudentRepository
from .repositories.users import UserRepository
from .security import COOKIE_NAME, decode_user_id
from .services.attendance import AttendanceService
from .services.auth import AuthService
from .services.cards import CardService
from .services.cleanup import CleanupService
from .services.courses import CourseService
from .services.dashboard import DashboardService
from .services.photo_storage import PhotoStorage
from .services.quota import QuotaService
from .services.payments import PaymentService
from .services.reports import ReportService
from .services.course_type import CourseTypeService
from .services.settings import SettingsService
from .services.schedule import ResourceService, ScheduleService
from .services.students import StudentService

SessionDep = Annotated[Session, Depends(get_session)]
NowDep = Annotated[datetime, Depends(get_now)]


# ---------- repositories ----------
def get_user_repo(s: SessionDep) -> UserRepository:
    return UserRepository(s)


def get_student_repo(s: SessionDep) -> StudentRepository:
    return StudentRepository(s)


def get_card_repo(s: SessionDep) -> CardRepository:
    return CardRepository(s)


def get_attendance_repo(s: SessionDep) -> AttendanceRepository:
    return AttendanceRepository(s)


def get_course_repo(s: SessionDep) -> CourseRepository:
    return CourseRepository(s)


def get_enrollment_repo(s: SessionDep) -> EnrollmentRepository:
    return EnrollmentRepository(s)


def get_teacher_repo(s: SessionDep) -> TeacherRepository:
    return TeacherRepository(s)


def get_room_repo(s: SessionDep) -> RoomRepository:
    return RoomRepository(s)


def get_class_repo(s: SessionDep) -> ClassRepository:
    return ClassRepository(s)




def get_photo_storage() -> PhotoStorage:
    return PhotoStorage()


UserRepoDep = Annotated[UserRepository, Depends(get_user_repo)]
StudentRepoDep = Annotated[StudentRepository, Depends(get_student_repo)]
CardRepoDep = Annotated[CardRepository, Depends(get_card_repo)]
AttendanceRepoDep = Annotated[AttendanceRepository, Depends(get_attendance_repo)]
PhotoDep = Annotated[PhotoStorage, Depends(get_photo_storage)]
CourseRepoDep = Annotated[CourseRepository, Depends(get_course_repo)]
EnrollmentRepoDep = Annotated[EnrollmentRepository, Depends(get_enrollment_repo)]
TeacherRepoDep = Annotated[TeacherRepository, Depends(get_teacher_repo)]
RoomRepoDep = Annotated[RoomRepository, Depends(get_room_repo)]
ClassRepoDep = Annotated[ClassRepository, Depends(get_class_repo)]


# ---------- services ----------
def get_auth_service(users: UserRepoDep, teachers: TeacherRepoDep) -> AuthService:
    return AuthService(users, teachers)


def get_student_service(students: StudentRepoDep, cards: CardRepoDep, photos: PhotoDep) -> StudentService:
    return StudentService(students, cards, photos)


def get_card_service(students: StudentRepoDep, cards: CardRepoDep, photos: PhotoDep) -> CardService:
    return CardService(students, cards, photos)


def get_course_service(courses: CourseRepoDep, teachers: TeacherRepoDep) -> CourseService:
    return CourseService(courses, teachers)


def get_payment_repo(s: SessionDep) -> PaymentRepository:
    return PaymentRepository(s)


PaymentRepoDep = Annotated[PaymentRepository, Depends(get_payment_repo)]


def get_quota_service(enr: EnrollmentRepoDep, courses: CourseRepoDep, students: StudentRepoDep,
                      classes: ClassRepoDep, payments: PaymentRepoDep, teachers: TeacherRepoDep) -> QuotaService:
    return QuotaService(enr, courses, students, classes, payments, teachers)


def get_resource_service(teachers: TeacherRepoDep, rooms: RoomRepoDep) -> ResourceService:
    return ResourceService(teachers, rooms)


def get_schedule_service(classes: ClassRepoDep, teachers: TeacherRepoDep, rooms: RoomRepoDep,
                         courses: CourseRepoDep, enr: EnrollmentRepoDep) -> ScheduleService:
    return ScheduleService(classes, teachers, rooms, courses, enr)


CourseServiceDep = Annotated[CourseService, Depends(get_course_service)]
QuotaServiceDep = Annotated[QuotaService, Depends(get_quota_service)]
ResourceServiceDep = Annotated[ResourceService, Depends(get_resource_service)]
ScheduleServiceDep = Annotated[ScheduleService, Depends(get_schedule_service)]


def get_report_service(s: SessionDep, teachers: TeacherRepoDep, payments: PaymentRepoDep,
                       quota: QuotaServiceDep) -> ReportService:
    return ReportService(ReportRepository(s), teachers, payments, quota)


ReportServiceDep = Annotated[ReportService, Depends(get_report_service)]


def get_course_type_service(quota: QuotaServiceDep, reports: ReportServiceDep) -> CourseTypeService:
    return CourseTypeService(quota, reports)


CourseTypeServiceDep = Annotated[CourseTypeService, Depends(get_course_type_service)]


def get_payment_service(payments: PaymentRepoDep, quota: QuotaServiceDep) -> PaymentService:
    return PaymentService(payments, quota)


PaymentServiceDep = Annotated[PaymentService, Depends(get_payment_service)]


def get_attendance_service(s: SessionDep, att: AttendanceRepoDep, students: StudentRepoDep, cards: CardRepoDep,
                           quota: QuotaServiceDep, teachers: TeacherRepoDep) -> AttendanceService:
    return AttendanceService(att, students, cards, quota, teachers, SettingsService(SettingsRepository(s)))


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
StudentServiceDep = Annotated[StudentService, Depends(get_student_service)]
CardServiceDep = Annotated[CardService, Depends(get_card_service)]
AttendanceServiceDep = Annotated[AttendanceService, Depends(get_attendance_service)]


def get_dashboard_service(att: AttendanceRepoDep, students: StudentRepoDep,
                          att_svc: AttendanceServiceDep, student_svc: StudentServiceDep) -> DashboardService:
    return DashboardService(att, students, att_svc, student_svc)


DashboardServiceDep = Annotated[DashboardService, Depends(get_dashboard_service)]


def get_cleanup_service(quota: QuotaServiceDep, payments: PaymentServiceDep, reports: ReportServiceDep) -> CleanupService:
    return CleanupService(quota, payments, reports)


CleanupServiceDep = Annotated[CleanupService, Depends(get_cleanup_service)]


# ---------- auth ----------
def get_current_user(request: Request, users: UserRepoDep) -> StaffUser:
    header = request.headers.get("Authorization", "")
    token = header[7:].strip() if header.lower().startswith("bearer ") else request.cookies.get(COOKIE_NAME)
    user_id = decode_user_id(token) if token else None
    user = users.get(user_id) if user_id else None
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "กรุณาเข้าสู่ระบบ")
    return user


def require_roles(*roles: Role):
    allowed = {r.value for r in roles}

    def checker(user: Annotated[StaffUser, Depends(get_current_user)]) -> StaffUser:
        if user.role not in allowed:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "ไม่มีสิทธิ์ใช้งานส่วนนี้")
        return user

    return checker


# Phase 1: admin and staff can use everything (teachers come later).
StaffDep = Annotated[StaffUser, Depends(require_roles(Role.admin, Role.staff))]
AdminDep = Annotated[StaffUser, Depends(require_roles(Role.admin))]
# Timetable (read-only) is also open to teachers; they only see their own classes.
TimetableUserDep = Annotated[StaffUser, Depends(require_roles(Role.admin, Role.staff, Role.teacher))]


def get_settings_service(s: SessionDep) -> SettingsService:
    return SettingsService(SettingsRepository(s))


SettingsServiceDep = Annotated[SettingsService, Depends(get_settings_service)]
