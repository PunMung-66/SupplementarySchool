from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, field_validator

from .timeutil import iso_utc

UTCDateTime = Annotated[datetime, PlainSerializer(iso_utc, return_type=str)]
Hours = Annotated[Decimal, PlainSerializer(lambda d: float(d), return_type=float)]


def _strip_or_none(v):
    if isinstance(v, str):
        v = v.strip()
        return v or None
    return v


# ---------- auth / users ----------
class LoginIn(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str
    display_name: str
    role: str
    is_active: bool


class LoginOut(BaseModel):
    access_token: str
    user: UserOut


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=6)
    display_name: str = Field(min_length=1)
    role: Literal["admin", "staff", "teacher"] = "staff"


class UserUpdate(BaseModel):
    display_name: str | None = None
    password: str | None = Field(default=None, min_length=6)
    role: Literal["admin", "staff", "teacher"] | None = None
    is_active: bool | None = None


# ---------- students ----------
class StudentBase(BaseModel):
    nickname: str = Field(min_length=1, max_length=64)
    first_name: str = Field(min_length=1, max_length=128)
    last_name: str | None = None
    grade: str | None = None
    school: str | None = None
    parent_name: str | None = None
    parent_phone: str | None = None
    status: Literal["active", "inactive"] = "active"
    note: str | None = None

    _strip = field_validator(
        "last_name", "grade", "school", "parent_name", "parent_phone", "note",
        mode="before",
    )(_strip_or_none)


class StudentCreate(StudentBase):
    pass


class StudentUpdate(BaseModel):
    nickname: str | None = Field(default=None, min_length=1, max_length=64)
    first_name: str | None = Field(default=None, min_length=1, max_length=128)
    last_name: str | None = None
    grade: str | None = None
    school: str | None = None
    parent_name: str | None = None
    parent_phone: str | None = None
    status: Literal["active", "inactive"] | None = None
    note: str | None = None


class CardOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    student_id: int
    qr_token: str
    issued_at: UTCDateTime
    revoked_at: UTCDateTime | None
    issued_by: int


class StudentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    student_code: str
    nickname: str
    first_name: str
    last_name: str | None
    grade: str | None
    school: str | None
    parent_name: str | None
    parent_phone: str | None
    status: str
    note: str | None
    has_photo: bool = False
    photo_url: str | None = None
    active_card: CardOut | None = None
    created_at: UTCDateTime
    updated_at: UTCDateTime


# ---------- attendance ----------
class ScanIn(BaseModel):
    qr_token: str = Field(min_length=1)


class AttendanceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    student_id: int
    attend_date: date
    status: str
    method: str
    check_in_at: UTCDateTime | None
    check_out_at: UTCDateTime | None
    billable_hours: Hours | None
    fee: Hours | None
    note: str | None
    enrollment_id: int | None
    makeup_for_id: int | None
    created_by: int
    created_at: UTCDateTime
    # computed
    forgot_checkout: bool = False
    course_name: str | None = None
    quota_unit: str | None = None
    quota_remaining: float | None = None
    quota_status: str | None = None
    edited: bool = False
    student_code: str | None = None
    student_nickname: str | None = None
    student_name: str | None = None


class ScanOut(BaseModel):
    action: Literal["check_in", "check_out", "duplicate", "already_checked_out"]
    message: str
    student: StudentOut
    attendance: AttendanceOut
    quota: "EnrollmentOut | None" = None
    warnings: list[str] = []


class ManualAttendanceIn(BaseModel):
    student_id: int
    attend_date: date
    status: Literal["present", "leave", "absent"] = "present"
    check_in_at: datetime | None = None  # naive = Bangkok local time
    check_out_at: datetime | None = None
    billable_hours: Decimal | None = Field(default=None, ge=0, le=24)
    note: str | None = None
    enrollment_id: int | None = None  # None = pick automatically
    no_package: bool = False  # True = pay-per-visit, don't link a package
    fee: Decimal | None = Field(default=None, ge=0)
    makeup_for_id: int | None = None


class AttendanceEditIn(BaseModel):
    reason: str
    status: Literal["present", "leave", "absent"] | None = None
    check_in_at: datetime | None = None
    check_out_at: datetime | None = None
    billable_hours: Decimal | None = Field(default=None, ge=0, le=24)
    note: str | None = None
    enrollment_id: int | None = None
    fee: Decimal | None = Field(default=None, ge=0)
    makeup_for_id: int | None = None

    @field_validator("reason")
    @classmethod
    def reason_required(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("ต้องระบุเหตุผลในการแก้ไข")
        return v


class AttendanceEditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    attendance_id: int
    field: str
    old_value: str | None
    new_value: str | None
    reason: str
    edited_by: int
    edited_by_name: str | None = None
    edited_at: UTCDateTime


# ---------- dashboard ----------
class DaySummary(BaseModel):
    date: date
    present: int
    leave: int
    absent: int
    forgot_checkout: int


class MonthSummaryOut(BaseModel):
    year: int
    month: int
    days: list[DaySummary]
    total_present: int


class DayDetailOut(BaseModel):
    date: date
    present: int
    leave: int
    absent: int
    forgot_checkout: int
    records: list[AttendanceOut]


class StudentMonthOut(BaseModel):
    student: StudentOut
    year: int
    month: int
    days_present: int
    total_hours: float
    records: list[AttendanceOut]


# ---------- phase 2: courses / packages / quota ----------
Money = Annotated[Decimal, PlainSerializer(lambda d: float(d), return_type=float)]


class CourseIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    subject: str | None = None
    level: str | None = None
    price: Decimal = Field(ge=0)
    quota_unit: Literal["session", "hour"]
    quota_amount: Decimal = Field(gt=0, le=10000)
    valid_days: int | None = Field(default=None, gt=0, le=3650)
    absent_deducts: bool = False
    is_active: bool = True

    _strip = field_validator("subject", "level", mode="before")(_strip_or_none)


class CourseUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    subject: str | None = None
    level: str | None = None
    price: Decimal | None = Field(default=None, ge=0)
    quota_unit: Literal["session", "hour"] | None = None
    quota_amount: Decimal | None = Field(default=None, gt=0, le=10000)
    valid_days: int | None = Field(default=None, gt=0, le=3650)
    absent_deducts: bool | None = None
    is_active: bool | None = None


class CourseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    subject: str | None
    level: str | None
    price: Money
    quota_unit: str
    quota_amount: Money
    valid_days: int | None
    absent_deducts: bool
    is_active: bool


class EnrollmentCreate(BaseModel):
    course_id: int
    price_paid: Decimal | None = Field(default=None, ge=0)  # default: course price
    quota_total: Decimal | None = Field(default=None, gt=0)  # default: course quota
    purchased_at: datetime | None = None  # naive = Bangkok; default now
    note: str | None = None


class EnrollmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    student_id: int
    course_id: int
    quota_total: Money
    price_paid: Money
    purchased_at: UTCDateTime
    expires_at: UTCDateTime | None
    note: str | None
    # computed
    course_name: str = ""
    subject: str | None = None
    quota_unit: str = "session"
    remaining: float = 0
    used: float = 0
    status: Literal["active", "low", "used_up", "expired"] = "active"
    student_code: str | None = None
    student_nickname: str | None = None


class QuotaAdjustIn(BaseModel):
    delta: Decimal = Field(description="positive adds quota, negative removes")
    kind: Literal["adjust", "refund"] = "adjust"
    note: str

    @field_validator("delta")
    @classmethod
    def non_zero(cls, v: Decimal) -> Decimal:
        if v == 0:
            raise ValueError("จำนวนต้องไม่เป็น 0")
        return v

    @field_validator("note")
    @classmethod
    def note_required(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("ต้องระบุเหตุผล")
        return v


class LedgerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    enrollment_id: int
    delta: Money
    reason: str
    attendance_id: int | None
    note: str | None
    created_by: int
    created_by_name: str | None = None
    created_at: UTCDateTime
    attend_date: date | None = None
    balance: float = 0


ScanOut.model_rebuild()
