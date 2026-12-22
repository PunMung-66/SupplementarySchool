"""Money reports: admin (owner) only. Staff only see the 'fees not entered yet' to-do list."""

from datetime import date
from urllib.parse import quote

from fastapi import APIRouter, Response

from ..config import settings
from ..deps import AdminDep, NowDep, ReportServiceDep, StaffDep
from ..schemas import (
    CheckinReportOut, CourseRevenueOut, MissingFeeOut, MoneySummaryOut, PayAdjustmentIn, PayAdjustmentOut, PayReportOut, RevenueOut, VoidIn,
)
from ..services.excel import checkins_xlsx, course_xlsx, pay_xlsx, revenue_xlsx

router = APIRouter(prefix="/api", tags=["reports"])
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _xlsx(data: bytes, filename: str) -> Response:
    return Response(data, media_type=XLSX,
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"})


@router.get("/reports/by-course", response_model=CourseRevenueOut)
def by_course(start: date, end: date, _: AdminDep, svc: ReportServiceDep, now: NowDep, q: str | None = None):
    """Revenue by course: value of classes taken minus teacher pay."""
    return svc.by_course(start, end, now, q)


@router.get("/reports/by-course.xlsx")
def by_course_excel(start: date, end: date, _: AdminDep, svc: ReportServiceDep, now: NowDep, q: str | None = None):
    return _xlsx(course_xlsx(svc.by_course(start, end, now, q), settings.school_name), f"revenue_by_course_{start}_{end}.xlsx")


@router.get("/reports/checkins", response_model=CheckinReportOut)
def checkins(start: date, end: date, _: AdminDep, svc: ReportServiceDep, q: str | None = None, student: str | None = None):
    """Each check-in that earned money: student, course, teacher, amount, payment status."""
    return svc.checkins(start, end, q, student)


@router.get("/reports/checkins.xlsx")
def checkins_excel(start: date, end: date, _: AdminDep, svc: ReportServiceDep, q: str | None = None, student: str | None = None):
    return _xlsx(checkins_xlsx(svc.checkins(start, end, q, student), settings.school_name), f"checkin_revenue_{start}_{end}.xlsx")


@router.get("/reports/revenue", response_model=RevenueOut)
def revenue(start: date, end: date, _: AdminDep, svc: ReportServiceDep, now: NowDep):
    """Cash, earned revenue, teacher pay and profit for Bangkok dates start..end (inclusive)."""
    return svc.revenue(start, end, now)


@router.get("/reports/revenue.xlsx")
def revenue_excel(start: date, end: date, _: AdminDep, svc: ReportServiceDep, now: NowDep):
    return _xlsx(revenue_xlsx(svc.revenue(start, end, now), settings.school_name), f"รายได้_{start}_{end}.xlsx")


@router.get("/reports/teacher-pay", response_model=PayReportOut)
def teacher_pay(year: int, month: int, _: AdminDep, svc: ReportServiceDep, now: NowDep):
    return svc.teacher_pay(year, month, now)


@router.get("/reports/teacher-pay.xlsx")
def teacher_pay_excel(year: int, month: int, _: AdminDep, svc: ReportServiceDep, now: NowDep):
    return _xlsx(pay_xlsx(svc.teacher_pay(year, month, now), settings.school_name), f"ค่าสอน_{year}-{month:02d}.xlsx")


@router.post("/reports/teacher-pay/adjustments", response_model=PayAdjustmentOut, status_code=201)
def add_adjustment(data: PayAdjustmentIn, user: AdminDep, svc: ReportServiceDep, now: NowDep):
    return svc.add_adjustment(data, user.id, now)


@router.post("/reports/teacher-pay/adjustments/{adjustment_id}/void", response_model=PayAdjustmentOut)
def void_adjustment(adjustment_id: int, data: VoidIn, user: AdminDep, svc: ReportServiceDep, now: NowDep):
    """Adjustments are never deleted; voiding keeps who/when/why."""
    return svc.void_adjustment(adjustment_id, data, user.id, now)


@router.get("/reports/summary", response_model=MoneySummaryOut)
def summary(year: int, month: int, _: AdminDep, svc: ReportServiceDep, now: NowDep):
    return svc.summary(year, month, now)


@router.get("/attendance/missing-fees", response_model=list[MissingFeeOut])
def missing_fees(_: StaffDep, svc: ReportServiceDep):
    """Visits marked present with no package and no fee: staff should enter the fee."""
    return svc.missing_fees()
