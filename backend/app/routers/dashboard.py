import calendar
from datetime import date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from ..auth import SessionDep, StaffDep
from ..clock import get_now
from ..models import AttendanceStatus, Student
from ..schemas import DayDetailOut, DaySummary, MonthSummaryOut, StudentMonthOut
from ..services import attendance as svc
from ..services.students import student_out
from ..timeutil import local_date

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])
NowDep = Annotated[datetime, Depends(get_now)]
Year = Annotated[int, Query(ge=2000, le=2100)]
Month = Annotated[int, Query(ge=1, le=12)]


def _month_range(year: int, month: int) -> tuple[date, date]:
    start = date(year, month, 1)
    return start, start + timedelta(days=calendar.monthrange(year, month)[1])


@router.get("/month", response_model=MonthSummaryOut)
def month_summary(_: StaffDep, session: SessionDep, now: NowDep, year: Year, month: Month):
    today = local_date(now)
    start, end = _month_range(year, month)
    by_day: dict[date, list] = {}
    for r in svc.month_records(session, start, end):
        by_day.setdefault(r.attend_date, []).append(r)
    days = []
    d = start
    while d < end:
        c = svc.count_by_status(by_day.get(d, []), today)
        days.append(DaySummary(date=d, **c))
        d += timedelta(days=1)
    return MonthSummaryOut(year=year, month=month, days=days, total_present=sum(x.present for x in days))


def _day(session, day: date, today: date) -> DayDetailOut:
    recs = svc.month_records(session, day, day + timedelta(days=1))
    return DayDetailOut(date=day, **svc.count_by_status(recs, today), records=svc.records_out(session, recs, today))


@router.get("/day", response_model=DayDetailOut)
def day_detail(_: StaffDep, session: SessionDep, now: NowDep, day: date):
    return _day(session, day, local_date(now))


@router.get("/today", response_model=DayDetailOut)
def today_summary(_: StaffDep, session: SessionDep, now: NowDep):
    today = local_date(now)
    return _day(session, today, today)


@router.get("/student/{student_id}", response_model=StudentMonthOut)
def student_month(student_id: int, _: StaffDep, session: SessionDep, now: NowDep, year: Year, month: Month):
    student = session.get(Student, student_id)
    if student is None:
        raise HTTPException(404, "ไม่พบนักเรียน")
    start, end = _month_range(year, month)
    recs = svc.month_records(session, start, end, student_id)
    present = [r for r in recs if r.status == AttendanceStatus.present.value]
    total = sum((float(r.billable_hours or 0) for r in present), 0.0)
    return StudentMonthOut(
        student=student_out(session, student), year=year, month=month,
        days_present=len({r.attend_date for r in present}), total_hours=total,
        records=svc.records_out(session, recs, local_date(now)),
    )
