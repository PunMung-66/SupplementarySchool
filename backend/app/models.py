from datetime import date, datetime
from decimal import Decimal
from enum import Enum

from sqlalchemy import Column, Index, Numeric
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
    teacher_id: int | None = Field(default=None)  # FK to teachers in a later phase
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
    # later phases (no FK tables yet)
    session_id: int | None = Field(default=None)
    teacher_id: int | None = Field(default=None)
    enrollment_id: int | None = Field(default=None)
    makeup_for_id: int | None = Field(default=None)
    note: str | None = Field(default=None)
    created_by: int = Field(foreign_key="staff_users.id")
    created_at: datetime = Field(default_factory=utcnow)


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
