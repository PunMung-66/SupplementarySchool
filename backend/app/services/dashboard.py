import calendar
from datetime import date, datetime, timedelta

from ..errors import NotFound
from ..models import AttendanceStatus
from ..repositories.attendance import AttendanceRepository
from ..repositories.students import StudentRepository
from ..timeutil import local_date
from ..schemas import DayDetailOut, DaySummary, MonthSummaryOut, StudentMonthOut
from .attendance import AttendanceService, count_by_status
from .students import StudentService
from .search import matches


def month_range(year: int, month: int) -> tuple[date, date]:
    start = date(year, month, 1)
    return start, start + timedelta(days=calendar.monthrange(year, month)[1])


class DashboardService:
    def __init__(self, attendance: AttendanceRepository, students: StudentRepository,
                 attendance_svc: AttendanceService, student_svc: StudentService):
        self.attendance = attendance
        self.students = students
        self.attendance_svc = attendance_svc
        self.student_svc = student_svc

    def month(self, year: int, month: int, now: datetime) -> MonthSummaryOut:
        today = local_date(now)
        start, end = month_range(year, month)
        by_day: dict[date, list] = {}
        for r in self.attendance.in_range(start, end):
            by_day.setdefault(r.attend_date, []).append(r)
        days = [
            DaySummary(date=start + timedelta(days=i), **count_by_status(by_day.get(start + timedelta(days=i), []), today))
            for i in range((end - start).days)
        ]
        return MonthSummaryOut(year=year, month=month, days=days, total_present=sum(d.present for d in days))

    def day(self, day: date, now: datetime, q: str | None = None) -> DayDetailOut:
        recs = self.attendance.in_range(day, day + timedelta(days=1))
        out = [r for r in self.attendance_svc.records_out(recs, now)
               if matches(q, r.student_nickname, r.student_code, r.course_name, r.note)]
        return DayDetailOut(date=day, **count_by_status(recs, local_date(now)), records=out)

    def student_month(self, student_id: int, year: int, month: int, now: datetime) -> StudentMonthOut:
        student = self.students.get(student_id)
        if student is None:
            raise NotFound("ไม่พบนักเรียน")
        start, end = month_range(year, month)
        recs = self.attendance.in_range(start, end, student_id)
        present = [r for r in recs if r.status == AttendanceStatus.present.value]
        return StudentMonthOut(
            student=self.student_svc.to_out(student), year=year, month=month,
            days_present=len({r.attend_date for r in present}),
            total_hours=float(sum((r.billable_hours or 0 for r in present), 0)),
            records=self.attendance_svc.records_out(recs, now),
        )
