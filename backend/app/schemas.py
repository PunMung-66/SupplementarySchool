from datetime import date, datetime, time
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, field_validator, model_validator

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
    teacher_id: int | None = None


class LoginOut(BaseModel):
    access_token: str
    user: UserOut


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=6)
    display_name: str = Field(min_length=1)
    role: Literal["admin", "staff", "teacher"] = "staff"
    teacher_id: int | None = None  # required when role = teacher


class UserUpdate(BaseModel):
    display_name: str | None = None
    password: str | None = Field(default=None, min_length=6)
    role: Literal["admin", "staff", "teacher"] | None = None
    is_active: bool | None = None
    teacher_id: int | None = None


# ---------- students ----------
class StudentBase(BaseModel):
    nickname: str = Field(min_length=1, max_length=64)
    first_name: str = Field(default="", max_length=128)  # optional: the nickname is enough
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
    packages: list["EnrollmentCreate"] = []  # optional: courses chosen while creating the student


class StudentUpdate(BaseModel):
    nickname: str | None = Field(default=None, min_length=1, max_length=64)
    first_name: str | None = Field(default=None, max_length=128)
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
    """Either the card's QR token, or a student picked by id / typed student code (check-in without a card).
    The visit is always recorded. Optional: enrollment_id (which course to deduct), no_package (pay-per-visit),
    teacher_id. Without them: no usable package -> pay-per-visit, one -> that one, several -> course not
    chosen yet (pick it on the result card or later on the dashboard)."""
    qr_token: str | None = None
    student_id: int | None = None
    student_code: str | None = None
    enrollment_id: int | None = None
    no_package: bool = False
    teacher_id: int | None = None

    @model_validator(mode="after")
    def one_of(self) -> "ScanIn":
        given = [v for v in (self.qr_token, self.student_id, self.student_code) if v not in (None, "")]
        if len(given) != 1:
            raise ValueError("ระบุบัตร หรือ นักเรียน อย่างใดอย่างหนึ่ง")
        return self


class TeacherPartIn(BaseModel):
    """One teacher's part of a check-in ("Multiple teachers"). Naive times = Bangkok local time."""
    teacher_id: int
    start_at: datetime
    end_at: datetime


class TeacherPartOut(BaseModel):
    teacher_id: int
    teacher_name: str | None = None
    start_at: UTCDateTime
    end_at: UTCDateTime
    hours: float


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
    pay_per_visit: bool = False
    unassigned: bool = False  # present, no package and not pay-per-visit: course still to choose
    makeup_for_id: int | None
    session_id: int | None = None
    teacher_id: int | None = None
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
    teacher_name: str | None = None
    deduct_hours: Hours | None = None  # leave / absence in an hour-based no-make-up course: hours taken
    no_makeup: bool = False  # the course of this record has no make-up classes
    teachers: list[TeacherPartOut] = []  # "Multiple teachers": who taught which part (empty = teacher_id taught all)
    overflow_hours: Hours | None = None  # hours beyond the course's remaining quota, charged per visit (fee)
    fee_paid: float | None = None  # per-visit charge: paid so far
    fee_state: Literal["paid", "partial", "unpaid"] | None = None


class MonthRecordsOut(BaseModel):
    """Dashboard: one page of a month's check-ins, and the money side of those check-ins."""
    items: list["AttendanceOut"]
    total: int
    page: int
    page_size: int
    money: list["CheckinRow"] = []


class StudentPageOut(BaseModel):
    items: list["StudentOut"]
    total: int
    page: int
    page_size: int


class ScanOut(BaseModel):
    action: Literal["check_in", "check_out", "duplicate", "already_checked_out"]
    message: str
    student: StudentOut
    attendance: AttendanceOut
    quota: "EnrollmentOut | None" = None
    warnings: list[str] = []
    options: list["EnrollmentOut"] = []  # the student's usable packages, for the course picker on the result card


class ManualAttendanceIn(BaseModel):
    student_id: int
    attend_date: date
    status: Literal["present", "leave", "absent"] = "present"
    check_in_at: datetime | None = None  # naive = Bangkok local time
    check_out_at: datetime | None = None
    billable_hours: Decimal | None = Field(default=None, ge=0, le=24)
    note: str | None = None
    enrollment_id: int | None = None  # None = pick automatically (one usable package) or leave unassigned
    no_package: bool = False  # True = pay-per-visit, don't link a package
    fee: Decimal | None = Field(default=None, ge=0)
    makeup_for_id: int | None = None
    deduct_hours: Decimal | None = Field(default=None, gt=0, le=24)  # leave: default = from its start-end time
    teacher_id: int | None = None  # None = the course's usual teacher (or the one used last time)
    teachers: list[TeacherPartIn] | None = None  # "Multiple teachers": each teacher's part (replaces teacher_id)


class AttendanceEditIn(BaseModel):
    reason: str = ""  # optional
    status: Literal["present", "leave", "absent"] | None = None
    check_in_at: datetime | None = None
    check_out_at: datetime | None = None
    billable_hours: Decimal | None = Field(default=None, ge=0, le=24)
    note: str | None = None
    enrollment_id: int | None = None
    pay_per_visit: bool | None = None  # True: pay-per-visit (clears the package); False with no package: unassigned
    fee: Decimal | None = Field(default=None, ge=0)
    makeup_for_id: int | None = None
    deduct_hours: Decimal | None = Field(default=None, gt=0, le=24)
    teacher_id: int | None = None
    teachers: list[TeacherPartIn] | None = None  # set the teacher parts ([] = back to one teacher, teacher_id)
    attend_date: date | None = None  # move to another day: times (and teacher parts) move with it unless given

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, v: str) -> str:
        return v.strip()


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
    quota_unit: Literal["session", "hour"] = "hour"
    quota_amount: Decimal = Field(gt=0, le=10000)
    valid_days: int | None = Field(default=None, gt=0, le=3650)
    absent_deducts: bool = False
    no_makeup: bool = False  # ไม่ชดเชย; fixed once the course is created
    is_active: bool = True
    teacher_id: int | None = None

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
    no_makeup: bool | None = None  # changing it re-books the leaves / absences of every student still taking the course
    is_active: bool | None = None
    teacher_id: int | None = None


class TypeChangeMonth(BaseModel):
    month: str  # YYYY-MM
    before: Money
    after: Money
    diff: Money


class TypeChangeStudent(BaseModel):
    enrollment_id: int
    student_id: int
    student_code: str
    nickname: str
    quota_unit: str
    records: int
    units_before: float  # sessions / hours the leaves and absences took
    units_after: float
    revenue_before: Money
    revenue_after: Money
    diff: Money


class MissingLeaveTime(BaseModel):
    attendance_id: int
    student_id: int
    nickname: str
    attend_date: date
    status: str


class CourseTypePreviewOut(BaseModel):
    course_id: int
    no_makeup: bool
    students: int
    records: int
    months: list[TypeChangeMonth]
    by_student: list[TypeChangeStudent]
    total_before: Money
    total_after: Money
    total_diff: Money
    missing_times: list[MissingLeaveTime]


class CourseTypeChangeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    no_makeup: bool
    students: int
    records: int
    earned_change: Money
    changed_by_name: str | None = None
    changed_at: datetime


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
    no_makeup: bool = False
    is_active: bool
    teacher_id: int | None = None
    teacher_name: str | None = None


class EnrollmentCreate(BaseModel):
    course_id: int
    price: Decimal | None = Field(default=None, ge=0)  # agreed price; default: course price
    paid_now: Decimal | None = Field(default=None, ge=0)  # paid at sale; default: full price, 0 = nothing yet
    payment_method: Literal["cash", "transfer", "other"] | None = None
    quota_total: Decimal | None = Field(default=None, gt=0)  # default: course quota
    purchased_at: datetime | None = None  # naive = Bangkok; default now
    note: str | None = None
    class_id: int | None = None


class EnrollmentUpdate(BaseModel):
    note: str | None = None
    price: Decimal | None = Field(default=None, ge=0)  # agreed price (not below what was paid)
    expires_on: date | None = None  # last day it can be used (Bangkok); send null to remove the expiry
    teacher_id: int | None = None  # this student's teacher for the course; null = the course's usual teacher


class EnrollmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    student_id: int
    course_id: int
    quota_total: Money
    price: Money
    purchased_at: UTCDateTime
    expires_at: UTCDateTime | None
    note: str | None
    class_id: int | None = None
    teacher_id: int | None = None
    teacher_name: str | None = None  # this package's teacher, else the course's
    no_makeup: bool = False
    is_archived: bool = False
    ended_at: UTCDateTime | None = None
    # computed
    class_label: str | None = None
    course_name: str = ""
    subject: str | None = None
    quota_unit: str = "session"
    remaining: float = 0
    used: float = 0
    status: Literal["active", "low", "used_up", "expired", "ended"] = "active"
    student_code: str | None = None
    student_nickname: str | None = None
    # payment (computed from payments / refunds / usage)
    unit_price: float = 0
    paid_total: float = 0
    refunded: float = 0
    outstanding: float = 0
    pay_status: Literal["paid", "partial", "unpaid"] = "paid"
    paid_units: float = 0  # units covered by money received
    uncovered_units: float = 0  # used but not paid for yet
    uncovered_value: float = 0


class QuotaAdjustIn(BaseModel):
    delta: Decimal = Field(description="positive adds quota, negative removes")
    kind: Literal["adjust", "refund"] = "adjust"
    note: str = ""  # optional
    amount: Decimal | None = Field(default=None, gt=0, description="money returned (refund only)")

    @model_validator(mode="after")
    def check(self) -> "QuotaAdjustIn":
        if self.amount is not None and self.kind != "refund":
            raise ValueError("ระบุจำนวนเงินได้เฉพาะการคืนเงิน")
        if self.delta == 0 and self.amount is None:
            raise ValueError("จำนวนต้องไม่เป็น 0")
        return self

    @field_validator("note")
    @classmethod
    def strip_note(cls, v: str) -> str:
        return v.strip()


class LedgerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    enrollment_id: int
    delta: Money
    reason: str
    attendance_id: int | None
    amount: Money | None = None
    note: str | None
    created_by: int
    created_by_name: str | None = None
    created_at: UTCDateTime
    attend_date: date | None = None
    balance: float = 0




# ---------- phase 3: schedule ----------
HHMM = Annotated[time, PlainSerializer(lambda t: t.strftime("%H:%M"), return_type=str)]


class TeacherIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    phone: str | None = None
    pay_type: Literal["hour", "session"] = "hour"
    pay_rate: Decimal = Field(default=Decimal(0), ge=0)
    is_active: bool = True


class TeacherUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    phone: str | None = None
    pay_type: Literal["hour", "session"] | None = None
    pay_rate: Decimal | None = Field(default=None, ge=0)
    is_active: bool | None = None


class TeacherOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    phone: str | None
    pay_type: str
    pay_rate: Money
    is_active: bool


class RoomIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    capacity: int | None = Field(default=None, gt=0)


class RoomOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    capacity: int | None


class ClassIn(BaseModel):
    name: str | None = None
    course_id: int
    teacher_id: int
    room_id: int | None = None
    weekday: int = Field(ge=0, le=6, description="0=Monday .. 6=Sunday")
    start_time: time
    end_time: time
    start_date: date | None = None  # default: today
    end_date: date | None = None


class ClassUpdate(BaseModel):
    name: str | None = None
    teacher_id: int | None = None
    room_id: int | None = None
    weekday: int | None = Field(default=None, ge=0, le=6)
    start_time: time | None = None
    end_time: time | None = None
    start_date: date | None = None
    end_date: date | None = None


class ClassOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str | None
    course_id: int
    teacher_id: int
    room_id: int | None
    weekday: int
    start_time: HHMM
    end_time: HHMM
    start_date: date
    end_date: date | None
    label: str = ""
    course_name: str = ""
    teacher_name: str = ""
    room_name: str | None = None
    student_count: int = 0
    conflicts: list[str] = []  # overlapping teacher / room on the same weekday


# ---------- phase 4: money reports ----------
class RevenueLine(BaseModel):
    date: date
    kind: Literal["payment", "fee", "refund"]
    amount: float  # refunds are negative
    student_id: int
    student_code: str = ""
    nickname: str = ""
    course_name: str | None = None
    teacher_name: str | None = None
    ref_id: int  # enrollment / attendance / ledger id
    note: str | None = None


class RevenueGroup(BaseModel):
    key: str
    # cash received
    payments: float = 0
    fees: float = 0
    refunds: float = 0  # negative
    net: float = 0
    count: int = 0
    # earned = value of classes taken (package units x unit price + pay-per-visit fees)
    earned: float = 0
    teacher_pay: float = 0
    hours: float = 0  # hours taught (paid sessions)
    profit: float = 0  # earned - teacher pay
    profit_per_hour: float | None = None


class RevenueOut(BaseModel):
    start: date
    end: date  # inclusive
    payments: float
    fees: float
    refunds: float
    net: float
    earned: float
    teacher_pay: float
    hours: float
    profit: float
    profit_per_hour: float | None
    outstanding: float  # all packages, now
    by_day: list[RevenueGroup]
    by_course: list[RevenueGroup]
    by_teacher: list[RevenueGroup]
    lines: list[RevenueLine]
    debtors: list["OutstandingOut"] = []


class PayLine(BaseModel):
    """One present check-in with a teacher = one line of teacher pay."""
    date: date
    attendance_id: int
    student_id: int
    student_code: str
    nickname: str
    course_name: str | None = None
    check_in: str | None = None  # HH:mm Bangkok
    check_out: str | None = None
    hours: float
    amount: float
    note: str | None = None
    paid: bool = True  # False: not checked out yet, hours unknown


class PayAdjustmentIn(BaseModel):
    teacher_id: int
    year: int = Field(ge=2000, le=2100)
    month: int = Field(ge=1, le=12)
    amount: Decimal = Field(description="+ bonus / - deduction")
    reason: str

    @field_validator("amount")
    @classmethod
    def non_zero(cls, v: Decimal) -> Decimal:
        if v == 0:
            raise ValueError("จำนวนเงินต้องไม่เป็น 0")
        return v

    @field_validator("reason")
    @classmethod
    def reason_required(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("ต้องระบุเหตุผล")
        return v


class VoidIn(BaseModel):
    reason: str = ""  # optional

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, v: str) -> str:
        return v.strip()


class PayAdjustmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    teacher_id: int
    year: int
    month: int
    amount: Money
    reason: str
    created_by: int
    created_by_name: str | None = None
    created_at: UTCDateTime
    voided_at: UTCDateTime | None
    voided_by_name: str | None = None
    void_reason: str | None


class TeacherPayOut(BaseModel):
    teacher_id: int
    name: str
    pay_type: str
    pay_rate: float
    checkins: int  # paid check-in lines
    hours: float
    base: float
    adjustments_total: float
    total: float
    lines: list[PayLine]
    adjustments: list[PayAdjustmentOut]


class PayReportOut(BaseModel):
    year: int
    month: int
    until: date  # sessions after this date (not taught yet) are left out
    teachers: list[TeacherPayOut]
    total: float


class MissingFeeOut(BaseModel):
    attendance_id: int
    attend_date: date
    student_id: int
    student_code: str
    nickname: str
    check_in_at: UTCDateTime | None
    billable_hours: float | None


class MoneySummaryOut(BaseModel):
    year: int
    month: int
    payments: float
    fees: float
    refunds: float
    net: float
    earned: float
    teacher_pay: float
    profit: float
    outstanding: float




# ---------- payments / installments ----------
class PaymentIn(BaseModel):
    amount: Decimal = Field(gt=0)
    paid_at: datetime | None = None  # naive = Bangkok; default now
    method: Literal["cash", "transfer", "other"] | None = None
    note: str | None = None


class PaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    enrollment_id: int | None = None
    attendance_id: int | None = None  # a per-visit charge
    amount: Money
    paid_at: UTCDateTime
    method: str | None
    note: str | None
    received_by: int
    received_by_name: str | None = None
    created_at: UTCDateTime
    voided_at: UTCDateTime | None
    voided_by_name: str | None = None
    void_reason: str | None


class UsageCoverage(BaseModel):
    attendance_id: int
    attend_date: date
    units: float
    cumulative: float
    value: float
    covered_units: float
    state: Literal["paid", "partial", "unpaid"]


class CoverageOut(BaseModel):
    enrollment: EnrollmentOut
    payments: list[PaymentOut]
    usage: list[UsageCoverage]
    prepaid_units: float  # paid for but not used yet


class VisitChargeOut(BaseModel):
    """A per-visit charge: a pay-per-visit check-in, or the hours of a course check-in beyond the course."""
    attendance_id: int
    student_id: int
    date: date
    course_name: str | None = None  # set for overflow of a course check-in
    hours: float | None = None
    overflow_hours: float | None = None
    fee: float
    paid: float
    outstanding: float
    state: Literal["paid", "partial", "unpaid"]
    last_paid_at: datetime | None = None


class VisitPaidIn(BaseModel):
    paid: bool
    method: Literal["cash", "transfer", "other"] | None = None


class VisitPaymentsOut(BaseModel):
    charge: VisitChargeOut
    payments: list["PaymentOut"]


class EndCourseOut(BaseModel):
    """What ending a student's course now means for money (preview, and the result once ended)."""
    enrollment_id: int
    course_name: str
    price: float
    quota_total: float = 0
    paid: float  # received, minus refunds already given
    used_units: float
    unit: str
    unit_price: float
    used_value: float  # what was used, at the course's price per session / hour
    remaining: float  # units that will be taken off
    refund: float  # paid - used, when positive: give back to the customer
    owed: float  # used - paid, when positive: still to collect (stays in Payments)
    ended: bool = False


class EnrollmentPageOut(BaseModel):
    items: list["EnrollmentOut"]
    total: int
    page: int
    page_size: int


class PaymentBoardRow(BaseModel):
    """Payments page: one student and the money side of their courses."""
    student_id: int
    student_code: str
    nickname: str
    full_name: str
    student_status: str
    price: float  # all courses
    paid: float
    outstanding: float
    uncovered_value: float  # classes taken but not paid
    last_paid_at: datetime | None = None
    state: Literal["paid", "partial", "unpaid"]
    studied_today_unpaid: bool = False  # came today on a course / visit that is not paid for
    packages: list["EnrollmentOut"]
    visits: list[VisitChargeOut] = []


class OutstandingOut(BaseModel):
    student_id: int
    student_code: str
    nickname: str
    outstanding: float  # still to pay on packages
    uncovered_value: float  # value of classes already taken but not paid
    packages: list[EnrollmentOut]
    visits: list[VisitChargeOut] = []  # unpaid per-visit charges (included in outstanding)



# ---------- reports: simple tables ----------
class CourseRevenueRow(BaseModel):
    course: str
    students: int = 0  # distinct students who checked in
    checkins: int = 0
    hours: float = 0  # hours taught (paid check-in lines)
    earned: float = 0  # value of classes taken
    teacher_pay: float = 0
    net: float = 0  # earned - teacher pay


class CourseRevenueOut(BaseModel):
    start: date
    end: date
    rows: list[CourseRevenueRow]
    total: CourseRevenueRow


class CheckinRow(BaseModel):
    attendance_id: int
    date: date
    student_id: int
    student_code: str
    nickname: str
    course_name: str
    kind: Literal["package", "visit"]
    teacher_name: str | None
    hours: float | None  # billable hours of the visit
    units: float  # package units used (1 session or N hours); 0 for pay-per-visit
    unit: Literal["session", "hour"] | None
    amount: float  # earned: units x unit price, or the visit fee
    pay_state: Literal["paid", "partial", "unpaid"]


class CheckinReportOut(BaseModel):
    start: date
    end: date
    rows: list[CheckinRow]
    total: float
    unpaid_total: float



class ThemeOut(BaseModel):
    primary: str
    mode: Literal["light", "dark"]
    logo_url: str | None = None  # None = no logo uploaded (show the school name)
    school_name: str = ""


class SchoolSettingsOut(BaseModel):
    visit_rate: float  # pay-per-visit price per hour (default fee = rate x hours)


class SchoolSettingsIn(BaseModel):
    visit_rate: Decimal = Field(ge=0, le=100000)


class RemoveOut(BaseModel):
    deleted: bool  # really deleted
    archived: bool  # kept for history, hidden from lists
    message: str


class CourseBoardRow(BaseModel):
    """Dashboard: one course at a glance."""
    course_id: int | None  # None = pay-per-visit
    course_name: str
    teacher_name: str | None = None
    active_students: int = 0  # students with a usable package of this course
    checkins_today: int = 0
    checkins_month: int = 0
    hours_month: float = 0
    low: int = 0  # packages with <= 2 left
    used_up_or_expired: int = 0
    unpaid: int = 0  # packages not fully paid


class ThemeIn(BaseModel):
    primary: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    mode: Literal["light", "dark"] = "light"


ScanOut.model_rebuild()
StudentCreate.model_rebuild()
RevenueOut.model_rebuild()


# ======================= Phase 13: clean up =======================
class CleanupRow(BaseModel):
    """One student's course (package) in the Clean up page: finished and fully paid, or what still holds it."""
    enrollment_id: int
    student_id: int
    student_code: str | None = None
    nickname: str | None = None
    status: str  # package status: active / low / used_up / expired / ended
    state: Literal["done", "studying", "owing", "open"]
    reason: str
    owed: float = 0


class CleanupCourseOut(BaseModel):
    course_id: int
    name: str
    is_archived: bool = False
    students: int = 0
    done_students: int = 0
    blocking_students: int = 0
    enrollments: int = 0
    checkins: int = 0
    payments: int = 0
    cash: float = 0  # received - refunded
    classes: int = 0  # timetable slots deleted with it
    first_date: date | None = None
    last_date: date | None = None
    purgeable: bool = False
    blockers: list[str] = []  # course-wide reasons
    rows: list[CleanupRow] = []


class PurgeIn(BaseModel):
    course_ids: list[int] = Field(min_length=1, max_length=200)
    confirm: str  # the course name, or "ลบ N คอร์ส" for several


class CoursePurgeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    course_id: int
    course_name: str
    students: int
    enrollments: int
    checkins: int
    payments: int
    cash: Money
    earned: Money
    first_date: date | None
    last_date: date | None
    backup_file: str | None
    excel_file: str | None
    purged_by: int
    purged_by_name: str | None = None
    purged_at: UTCDateTime


class PurgeOut(BaseModel):
    purges: list[CoursePurgeOut]
    backup_file: str | None
    excel_file: str | None
    message: str
