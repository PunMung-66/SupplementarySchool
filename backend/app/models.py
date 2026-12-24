from datetime import date, datetime, time
from decimal import Decimal
from enum import Enum

from sqlalchemy import Column, Index, Numeric, UniqueConstraint
from sqlmodel import Field, SQLModel

from .timeutil import utcnow


class Role(str, Enum):
    admin = "admin"
    staff = "staff"
    teacher = "teacher"


class StudentStatus(str, Enum):
    active = "active"
    inactive = "inactive"


class AttendanceStatus(str, Enum):
    present = "present"
    leave = "leave"
    absent = "absent"


class AttendanceMethod(str, Enum):
    qr = "qr"
    manual = "manual"


class StaffUser(SQLModel, table=True):
    __tablename__ = "staff_users"

    id: int | None = Field(default=None, primary_key=True)
    username: str = Field(max_length=64, unique=True, index=True)
    password_hash: str = Field(max_length=255)
    display_name: str = Field(max_length=128)
    role: str = Field(max_length=16)  # Role
    teacher_id: int | None = Field(default=None, foreign_key="teachers.id")  # set for role=teacher
    is_active: bool = Field(default=True)
    created_at: datetime = Field(default_factory=utcnow)


class Student(SQLModel, table=True):
    __tablename__ = "students"

    id: int | None = Field(default=None, primary_key=True)
    student_code: str = Field(max_length=32, unique=True, index=True)
    nickname: str = Field(max_length=64)
    first_name: str = Field(max_length=128)
    last_name: str | None = Field(default=None, max_length=128)
    grade: str | None = Field(default=None, max_length=32)
    school: str | None = Field(default=None, max_length=128)
    parent_name: str | None = Field(default=None, max_length=128)
    parent_phone: str | None = Field(default=None, max_length=32)
    photo_path: str | None = Field(default=None, max_length=255)
    status: str = Field(default=StudentStatus.active.value, max_length=16)
    is_archived: bool = Field(default=False)  # deleted: hidden everywhere, records kept for reports
    note: str | None = Field(default=None)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class StudentCard(SQLModel, table=True):
    __tablename__ = "student_cards"

    id: int | None = Field(default=None, primary_key=True)
    student_id: int = Field(foreign_key="students.id", index=True)
    qr_token: str = Field(max_length=64, unique=True, index=True)
    issued_at: datetime = Field(default_factory=utcnow)
    revoked_at: datetime | None = Field(default=None)  # null = active card
    issued_by: int = Field(foreign_key="staff_users.id")


class Attendance(SQLModel, table=True):
    __tablename__ = "attendance"
    __table_args__ = (
        Index("ix_attendance_student_date", "student_id", "attend_date"),
    )

    id: int | None = Field(default=None, primary_key=True)
    student_id: int = Field(foreign_key="students.id")
    attend_date: date = Field(index=True)  # school-local (Bangkok) date
    status: str = Field(max_length=16)  # AttendanceStatus
    method: str = Field(max_length=16)  # AttendanceMethod
    check_in_at: datetime | None = Field(default=None)
    check_out_at: datetime | None = Field(default=None)
    billable_hours: Decimal | None = Field(
        default=None, sa_column=Column(Numeric(6, 2), nullable=True)
    )
    fee: Decimal | None = Field(
        default=None, sa_column=Column(Numeric(10, 2), nullable=True)
    )
    session_id: int | None = Field(default=None, foreign_key="class_sessions.id")
    teacher_id: int | None = Field(default=None, foreign_key="teachers.id")
    enrollment_id: int | None = Field(default=None, foreign_key="enrollments.id")
    # True = pay-per-visit (fee, no package). enrollment_id None and False = course not chosen yet ("ยังไม่ระบุคอร์ส")
    pay_per_visit: bool = Field(default=False)
    # hours of a course check-in beyond what was left on the course: charged per visit (fee), course stays at 0
    overflow_hours: Decimal | None = Field(default=None, sa_column=Column(Numeric(5, 2), nullable=True))
    # leave / absence in an hour-based no-make-up course: hours taken from the course (from the leave's start-end time)
    deduct_hours: Decimal | None = Field(default=None, sa_column=Column(Numeric(5, 2), nullable=True))
    makeup_for_id: int | None = Field(default=None, foreign_key="attendance.id")
    note: str | None = Field(default=None)
    created_by: int = Field(foreign_key="staff_users.id")
    created_at: datetime = Field(default_factory=utcnow)


class AttendanceTeacher(SQLModel, table=True):
    """Several teachers in one check-in ("Multiple teachers"): who taught which part of it.
    Without these rows the check-in's teacher_id taught all of it. With them, teacher_id is the first of them
    (for lists and search) and teacher pay comes from these parts; time no part covers is the school's."""

    __tablename__ = "attendance_teachers"

    id: int | None = Field(default=None, primary_key=True)
    attendance_id: int = Field(foreign_key="attendance.id", index=True)
    teacher_id: int = Field(foreign_key="teachers.id", index=True)
    start_at: datetime
    end_at: datetime


class AttendanceEdit(SQLModel, table=True):
    __tablename__ = "attendance_edits"

    id: int | None = Field(default=None, primary_key=True)
    attendance_id: int = Field(foreign_key="attendance.id", index=True)
    field: str = Field(max_length=32)
    old_value: str | None = Field(default=None)
    new_value: str | None = Field(default=None)
    reason: str
    edited_by: int = Field(foreign_key="staff_users.id")
    edited_at: datetime = Field(default_factory=utcnow)


# ======================= Phase 2: courses, packages, quota =======================
class QuotaUnit(str, Enum):
    session = "session"
    hour = "hour"


class LedgerReason(str, Enum):
    purchase = "purchase"
    attend = "attend"
    adjust = "adjust"
    refund = "refund"


class Course(SQLModel, table=True):
    """A sellable package. subject = None means a pooled package usable for any subject."""

    __tablename__ = "courses"

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(max_length=128)
    subject: str | None = Field(default=None, max_length=64)
    level: str | None = Field(default=None, max_length=64)
    price: Decimal = Field(sa_column=Column(Numeric(10, 2), nullable=False))
    quota_unit: str = Field(max_length=16)  # QuotaUnit
    quota_amount: Decimal = Field(sa_column=Column(Numeric(8, 2), nullable=False))
    valid_days: int | None = Field(default=None)
    absent_deducts: bool = Field(default=False)
    no_makeup: bool = Field(default=False)  # ไม่ชดเชย: a leave or absence costs quota as if the student came
    is_active: bool = Field(default=True)
    teacher_id: int | None = Field(default=None, foreign_key="teachers.id")  # usual teacher, pre-filled at check-in
    is_archived: bool = Field(default=False)  # "deleted" but kept because history points at it
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class CourseTypeChange(SQLModel, table=True):
    """Who switched a course between make-up allowed and no make-up (ไม่ชดเชย), when, and what it changed."""

    __tablename__ = "course_type_changes"

    id: int | None = Field(default=None, primary_key=True)
    course_id: int = Field(foreign_key="courses.id", index=True)
    no_makeup: bool  # the new type
    students: int = 0  # student courses that followed
    records: int = 0  # leaves / absences booked again
    earned_change: Decimal = Field(default=Decimal(0), sa_column=Column(Numeric(12, 2), nullable=False))
    changed_by: int = Field(foreign_key="staff_users.id")
    changed_at: datetime = Field(default_factory=utcnow)


class Enrollment(SQLModel, table=True):
    """A package bought by a student. Remaining quota = SUM(quota_ledger.delta)."""

    __tablename__ = "enrollments"

    id: int | None = Field(default=None, primary_key=True)
    student_id: int = Field(foreign_key="students.id", index=True)
    course_id: int = Field(foreign_key="courses.id", index=True)
    class_id: int | None = Field(default=None, foreign_key="classes.id")  # regular class of this package
    quota_total: Decimal = Field(sa_column=Column(Numeric(8, 2), nullable=False))
    price: Decimal = Field(sa_column=Column(Numeric(10, 2), nullable=False))  # agreed course price; payments track what was paid
    purchased_at: datetime = Field(default_factory=utcnow)
    expires_at: datetime | None = Field(default=None)  # first instant it is no longer valid
    teacher_id: int | None = Field(default=None, foreign_key="teachers.id")  # this student's teacher (else the course's)
    is_archived: bool = Field(default=False)  # removed from the student but kept for history
    ended_at: datetime | None = Field(default=None)  # "End course": closed early, unused part refunded
    no_makeup: bool = Field(default=False)  # copied from the course when sold: leave / absence costs quota
    note: str | None = Field(default=None)
    created_by: int = Field(foreign_key="staff_users.id")
    created_at: datetime = Field(default_factory=utcnow)


class QuotaLedger(SQLModel, table=True):
    """Append-only quota movements. Rows are never updated or deleted;
    corrections are compensating rows."""

    __tablename__ = "quota_ledger"

    id: int | None = Field(default=None, primary_key=True)
    enrollment_id: int = Field(foreign_key="enrollments.id", index=True)
    delta: Decimal = Field(sa_column=Column(Numeric(8, 2), nullable=False))
    reason: str = Field(max_length=16)  # LedgerReason
    attendance_id: int | None = Field(default=None, foreign_key="attendance.id", index=True)
    # money returned to the customer (refund rows only); positive number, reduces revenue
    amount: Decimal | None = Field(default=None, sa_column=Column(Numeric(10, 2), nullable=True))
    note: str | None = Field(default=None)
    created_by: int = Field(foreign_key="staff_users.id")
    created_at: datetime = Field(default_factory=utcnow)


# ======================= Phase 3: schedule / timetable =======================
class PayType(str, Enum):
    hour = "hour"
    session = "session"


class SessionStatus(str, Enum):
    normal = "normal"
    cancelled = "cancelled"


class Teacher(SQLModel, table=True):
    __tablename__ = "teachers"

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(max_length=128)
    phone: str | None = Field(default=None, max_length=32)
    pay_type: str = Field(max_length=16)  # PayType
    pay_rate: Decimal = Field(sa_column=Column(Numeric(10, 2), nullable=False))
    is_active: bool = Field(default=True)
    is_archived: bool = Field(default=False)
    created_at: datetime = Field(default_factory=utcnow)


class Room(SQLModel, table=True):
    __tablename__ = "rooms"

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(max_length=64, unique=True)
    capacity: int | None = Field(default=None)
    is_archived: bool = Field(default=False)


class SchoolClass(SQLModel, table=True):
    """A weekly timetable slot (who teaches, which room, when). weekday: 0=Monday .. 6=Sunday.
    Informational only since Phase 7: money and quota come from check-ins, not from the timetable."""

    __tablename__ = "classes"

    id: int | None = Field(default=None, primary_key=True)
    name: str | None = Field(default=None, max_length=128)  # optional label, default = course name
    course_id: int = Field(foreign_key="courses.id", index=True)
    teacher_id: int = Field(foreign_key="teachers.id", index=True)
    room_id: int | None = Field(default=None, foreign_key="rooms.id")
    weekday: int
    start_time: time
    end_time: time
    start_date: date
    end_date: date | None = Field(default=None)
    is_archived: bool = Field(default=False)
    created_at: datetime = Field(default_factory=utcnow)


class ClassSession(SQLModel, table=True):
    """Legacy (Phase 3-6): one concrete lesson on a date. Kept for old data; no longer created or used."""

    __tablename__ = "class_sessions"
    __table_args__ = (UniqueConstraint("class_id", "session_date", name="uq_class_sessions_class_date"),)

    id: int | None = Field(default=None, primary_key=True)
    class_id: int | None = Field(default=None, foreign_key="classes.id")
    teacher_id: int = Field(foreign_key="teachers.id", index=True)
    room_id: int | None = Field(default=None, foreign_key="rooms.id")
    session_date: date = Field(index=True)
    start_time: time
    end_time: time
    status: str = Field(default=SessionStatus.normal.value, max_length=16)
    title: str | None = Field(default=None, max_length=128)  # for one-off sessions
    note: str | None = Field(default=None)
    created_at: datetime = Field(default_factory=utcnow)


# ======================= Phase 4: money =======================
class TeacherPayAdjustment(SQLModel, table=True):
    """Manual bonus (+) / deduction (-) on a teacher's monthly pay. Never deleted: voided with who/when."""

    __tablename__ = "teacher_pay_adjustments"
    __table_args__ = (Index("ix_teacher_pay_adjustments_period", "year", "month"),)

    id: int | None = Field(default=None, primary_key=True)
    teacher_id: int = Field(foreign_key="teachers.id", index=True)
    year: int
    month: int
    amount: Decimal = Field(sa_column=Column(Numeric(10, 2), nullable=False))
    reason: str
    created_by: int = Field(foreign_key="staff_users.id")
    created_at: datetime = Field(default_factory=utcnow)
    voided_at: datetime | None = Field(default=None)
    voided_by: int | None = Field(default=None, foreign_key="staff_users.id")
    void_reason: str | None = Field(default=None)


class PaymentMethod(str, Enum):
    cash = "cash"
    transfer = "transfer"
    other = "other"


class Payment(SQLModel, table=True):
    """Money received for a package (full or an installment) or for a per-visit charge.
    Never deleted: voided with who/when/why."""

    __tablename__ = "payments"

    id: int | None = Field(default=None, primary_key=True)
    # a payment is for a course package OR for a per-visit charge (one check-in's fee)
    enrollment_id: int | None = Field(default=None, foreign_key="enrollments.id", index=True)
    attendance_id: int | None = Field(default=None, foreign_key="attendance.id", index=True)
    amount: Decimal = Field(sa_column=Column(Numeric(10, 2), nullable=False))
    paid_at: datetime = Field(index=True)
    method: str | None = Field(default=None, max_length=16)  # PaymentMethod
    note: str | None = Field(default=None)
    received_by: int = Field(foreign_key="staff_users.id")
    created_at: datetime = Field(default_factory=utcnow)
    voided_at: datetime | None = Field(default=None)
    voided_by: int | None = Field(default=None, foreign_key="staff_users.id")
    void_reason: str | None = Field(default=None)


class AppSetting(SQLModel, table=True):
    """Small key/value settings changed from the UI (e.g. theme colour)."""

    __tablename__ = "app_settings"

    key: str = Field(primary_key=True, max_length=64)
    value: str
    updated_at: datetime = Field(default_factory=utcnow)


# ======================= Phase 13: clean up =======================
class CoursePurge(SQLModel, table=True):
    """A finished course deleted from the Clean up page: what went, and where the backup and the Excel copy are.
    The course's check-ins, payments and quota rows are gone; `PurgedTotal` keeps their money per day."""

    __tablename__ = "course_purges"

    id: int | None = Field(default=None, primary_key=True)
    course_id: int  # the deleted course's id (no foreign key: the course is gone)
    course_name: str
    students: int = 0
    enrollments: int = 0
    checkins: int = 0
    payments: int = 0
    cash: Decimal = Field(default=Decimal(0), sa_column=Column(Numeric(12, 2), nullable=False))  # received - refunded
    earned: Decimal = Field(default=Decimal(0), sa_column=Column(Numeric(12, 2), nullable=False))
    first_date: date | None = Field(default=None)
    last_date: date | None = Field(default=None)
    backup_file: str | None = Field(default=None)
    excel_file: str | None = Field(default=None)
    purged_by: int = Field(foreign_key="staff_users.id")
    purged_at: datetime = Field(default_factory=utcnow)


class PurgedTotal(SQLModel, table=True):
    """Money of deleted courses, per day, so the reports of past months still add up.
    One row per (day, course label, teacher, field); field is a report figure: payments, fees, refunds, earned,
    teacher_pay, hours, or bc_earned (earned, labelled as in "Revenue by course"; count = check-ins)."""

    __tablename__ = "purged_totals"

    id: int | None = Field(default=None, primary_key=True)
    purge_id: int = Field(foreign_key="course_purges.id", index=True)
    day: date = Field(index=True)
    course_name: str | None = Field(default=None)
    teacher_id: int | None = Field(default=None)  # no foreign key: kept even if the teacher is deleted later
    teacher_name: str | None = Field(default=None)
    field: str = Field(max_length=16)
    amount: Decimal = Field(default=Decimal(0), sa_column=Column(Numeric(14, 4), nullable=False))
    count: int = 0
