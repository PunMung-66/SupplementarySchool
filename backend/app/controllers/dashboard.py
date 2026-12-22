from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from ..deps import DashboardServiceDep, NowDep, ReportServiceDep, StaffDep
from ..schemas import CheckinRow, CourseBoardRow, DayDetailOut, MonthRecordsOut, MonthSummaryOut, StudentMonthOut
from ..timeutil import local_date

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])
Year = Annotated[int, Query(ge=2000, le=2100)]
Month = Annotated[int, Query(ge=1, le=12)]


@router.get("/month", response_model=MonthSummaryOut)
def month_summary(year: Year, month: Month, _: StaffDep, svc: DashboardServiceDep, now: NowDep,
                  course_id: int | None = None):
    """course_id filters to one course (0 = pay-per-visit)."""
    return svc.month(year, month, now, course_id)


@router.get("/day", response_model=DayDetailOut)
def day_detail(day: date, _: StaffDep, svc: DashboardServiceDep, now: NowDep, q: str | None = None,
               course_id: int | None = None):
    """Counts for the day, and its records (filtered by `q`: name, code, course, teacher, note;
    course_id: 0 = pay-per-visit, -1 = course not chosen yet)."""
    return svc.day(day, now, q, course_id)


@router.get("/records", response_model=MonthRecordsOut)
def month_records(year: int, month: int, _: StaffDep, svc: DashboardServiceDep, rep: ReportServiceDep, now: NowDep,
                  q: str | None = None, course_id: int | None = None, student_id: int | None = None,
                  day: date | None = None, page: int = 1, page_size: int = 20):
    """All check-ins of a month (or of one `day` in it), newest first, 20 a page, with used / amount / paid."""
    out = svc.month_records(year, month, now, q, course_id, student_id, day, page, page_size)
    if out.items:
        days = [r.attend_date for r in out.items]
        start, end = min(days), max(days)
        ids = {r.id for r in out.items}
        out.money = [m for m in rep.checkins(start, end).rows if m.attendance_id in ids]
    return out


@router.get("/day-revenue", response_model=list[CheckinRow])
def day_revenue(day: date, _: StaffDep, svc: ReportServiceDep):
    """Money side of a day's check-ins (used, amount, paid or not), shown in the Dashboard's day table."""
    return svc.checkins(day, day).rows


@router.get("/courses", response_model=list[CourseBoardRow])
def course_board(_: StaffDep, svc: DashboardServiceDep, now: NowDep, day: date | None = None):
    """Each course at a glance for the dashboard."""
    return svc.courses(day or local_date(now), now)


@router.get("/today", response_model=DayDetailOut)
def today_summary(_: StaffDep, svc: DashboardServiceDep, now: NowDep):
    return svc.day(local_date(now), now)


@router.get("/student/{student_id}", response_model=StudentMonthOut)
def student_month(student_id: int, year: Year, month: Month, _: StaffDep, svc: DashboardServiceDep, now: NowDep):
    return svc.student_month(student_id, year, month, now)
