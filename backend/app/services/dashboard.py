import calendar
from datetime import date, datetime, timedelta

from ..errors import NotFound
from ..models import AttendanceStatus
from ..repositories.attendance import AttendanceRepository
from ..repositories.students import StudentRepository
from ..timeutil import local_date
from ..schemas import CourseBoardRow, DayDetailOut, DaySummary, MonthRecordsOut, MonthSummaryOut, StudentMonthOut
from .attendance import AttendanceService, count_by_status
from .quota import QuotaService
from .students import StudentService
from .search import matches


def month_range(year: int, month: int) -> tuple[date, date]:
    start = date(year, month, 1)
    return start, start + timedelta(days=calendar.monthrange(year, month)[1])


class DashboardService:
    def __init__(self, attendance: AttendanceRepository, students: StudentRepository,
                 attendance_svc: AttendanceService, student_svc: StudentService, quota: QuotaService | None = None):
        self.attendance = attendance
        self.students = students
        self.attendance_svc = attendance_svc
        self.student_svc = student_svc
        self.quota = quota or attendance_svc.quota

    def _course_of(self, recs) -> dict[int, int]:
        """enrollment_id -> course_id for these records."""
        enrs = self.quota.enrollments.by_ids({r.enrollment_id for r in recs if r.enrollment_id})
        return {eid: e.course_id for eid, e in enrs.items()}

    def _filter_course(self, recs, course_id: int | None):
        """course_id None = all; 0 = pay-per-visit; -1 = course not chosen yet (unassigned)."""
        if course_id is None:
            return recs
        if course_id == 0:
            return [r for r in recs if r.enrollment_id is None and r.pay_per_visit]
        if course_id == -1:
            return [r for r in recs if r.enrollment_id is None and not r.pay_per_visit and r.status == "present"]
        cmap = self._course_of(recs)
        return [r for r in recs if r.enrollment_id and cmap.get(r.enrollment_id) == course_id]

    def courses(self, day: date, now: datetime) -> list[CourseBoardRow]:
        """Each course at a glance: students with a usable package, check-ins today and this month,
        packages running low / used up / expired / not fully paid (active students only)."""
        first = day.replace(day=1)
        _, end = month_range(day.year, day.month)
        month_recs = [r for r in self.attendance.in_range(first, end) if r.status == AttendanceStatus.present.value]
        cmap = self._course_of(month_recs)
        courses = {c.id: c for c in self.quota.courses.list()}
        rows: dict[int, CourseBoardRow] = {
            cid: CourseBoardRow(course_id=cid, course_name=c.name, teacher_name=None)
            for cid, c in courses.items() if c.is_active}
        visit = CourseBoardRow(course_id=None, course_name="รายครั้ง (ไม่มีแพ็กเกจ)")
        active = {s.id for s in self.students.search(None, "active", limit=100000)}
        for p in self.quota.describe(self.quota.enrollments.all(), now):
            if p.student_id not in active:
                continue
            row = rows.get(p.course_id)
            if row is None:
                continue
            if p.status in ("active", "low"):
                row.active_students += 1
            if p.status == "low":
                row.low += 1
            elif p.status in ("used_up", "expired"):
                row.used_up_or_expired += 1
            if p.pay_status != "paid":
                row.unpaid += 1
        for r in month_recs:
            row = rows.get(cmap.get(r.enrollment_id)) if r.enrollment_id else visit
            if row is None:
                continue
            row.checkins_month += 1
            row.hours_month += float(r.billable_hours or 0)
            if r.attend_date == day:
                row.checkins_today += 1
        out = sorted(rows.values(), key=lambda x: (-x.checkins_month, x.course_name))
        if visit.checkins_month:
            out.append(visit)
        return out

    def month(self, year: int, month: int, now: datetime, course_id: int | None = None) -> MonthSummaryOut:
        today = local_date(now)
        start, end = month_range(year, month)
        by_day: dict[date, list] = {}
        for r in self._filter_course(self.attendance.in_range(start, end), course_id):
            by_day.setdefault(r.attend_date, []).append(r)
        days = [
            DaySummary(date=start + timedelta(days=i), **count_by_status(by_day.get(start + timedelta(days=i), []), today))
            for i in range((end - start).days)
        ]
        return MonthSummaryOut(year=year, month=month, days=days, total_present=sum(d.present for d in days))

    def day(self, day: date, now: datetime, q: str | None = None, course_id: int | None = None) -> DayDetailOut:
        recs = self._filter_course(self.attendance.in_range(day, day + timedelta(days=1)), course_id)
        out = [r for r in self.attendance_svc.records_out(recs, now)
               if matches(q, r.student_nickname, r.student_code, r.course_name, r.teacher_name, r.note)]
        return DayDetailOut(date=day, **count_by_status(recs, local_date(now)), records=out)

    def month_records(self, year: int, month: int, now: datetime, q: str | None = None, course_id: int | None = None,
                      student_id: int | None = None, day: date | None = None, page: int = 1,
                      page_size: int = 20) -> MonthRecordsOut:
        """Every check-in of a month (newest first), filtered, one page at a time."""
        start, end = (day, day + timedelta(days=1)) if day else month_range(year, month)
        recs = self._filter_course(self.attendance.in_range(start, end, student_id), course_id)
        out = [r for r in self.attendance_svc.records_out(recs, now)
               if matches(q, r.student_nickname, r.student_code, r.student_name, r.course_name, r.teacher_name, r.note)]
        out.sort(key=lambda r: (r.attend_date, r.check_in_at or r.created_at), reverse=True)
        page, page_size = max(page, 1), min(max(page_size, 1), 100)
        return MonthRecordsOut(items=out[(page - 1) * page_size: page * page_size], total=len(out), page=page, page_size=page_size)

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
