from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from ..deps import DashboardServiceDep, NowDep, StaffDep
from ..schemas import DayDetailOut, MonthSummaryOut, StudentMonthOut
from ..timeutil import local_date

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])
Year = Annotated[int, Query(ge=2000, le=2100)]
Month = Annotated[int, Query(ge=1, le=12)]


@router.get("/month", response_model=MonthSummaryOut)
def month_summary(year: Year, month: Month, _: StaffDep, svc: DashboardServiceDep, now: NowDep):
    return svc.month(year, month, now)


@router.get("/day", response_model=DayDetailOut)
def day_detail(day: date, _: StaffDep, svc: DashboardServiceDep, now: NowDep, q: str | None = None):
    """Counts for the day, and its records (filtered by `q`: name, code, course, note)."""
    return svc.day(day, now, q)


@router.get("/today", response_model=DayDetailOut)
def today_summary(_: StaffDep, svc: DashboardServiceDep, now: NowDep):
    return svc.day(local_date(now), now)


@router.get("/student/{student_id}", response_model=StudentMonthOut)
def student_month(student_id: int, year: Year, month: Month, _: StaffDep, svc: DashboardServiceDep, now: NowDep):
    return svc.student_month(student_id, year, month, now)
