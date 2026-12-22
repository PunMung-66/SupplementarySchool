"""Switching a course between make-up allowed and no make-up (ไม่ชดเชย) after it was created.

Every student still taking the course (not ended with End course, not removed) follows, and the leaves /
absences on their course are booked again: a no-make-up course takes quota for them (their hours, or 1 session),
a make-up course gives it back. Earned revenue (units used x unit price) changes with it, also for past months.

`preview` makes the change inside the request's transaction, reads the money reports, and rolls back,
so what it shows is exactly what saving will do.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal

from sqlmodel import select

from ..errors import NotFound
from ..models import Attendance, Course, CourseTypeChange, Enrollment, QuotaUnit, StaffUser
from ..schemas import CourseTypeChangeOut, CourseTypePreviewOut, MissingLeaveTime, TypeChangeMonth, TypeChangeStudent
from .money import r2, unit_price
from .quota import QuotaService
from .reports import ReportService, month_bounds

ZERO = Decimal(0)


class CourseTypeService:
    def __init__(self, quota: QuotaService, reports: ReportService):
        self.quota = quota
        self.reports = reports
        self.session = quota.enrollments.session

    def _course(self, course_id: int) -> Course:
        c = self.quota.courses.get(course_id)
        if c is None or c.is_archived:
            raise NotFound("ไม่พบคอร์ส")
        return c

    def _earned(self, months: set[str], now: datetime) -> dict[str, Decimal]:
        out = {}
        for m in months:
            start, end = month_bounds(int(m[:4]), int(m[5:]))
            out[m] = Decimal(str(self.reports.revenue(start, end, now).earned))
        return out

    def _summarize(self, course: Course, no_makeup: bool, changes, now: datetime) -> CourseTypePreviewOut:
        students = self.quota.students.by_ids({e.student_id for e, *_ in changes})
        per: dict[int, dict] = {}
        missing: list[MissingLeaveTime] = []
        months: set[str] = set()
        for enr, rec, before, after in changes:
            p = per.setdefault(enr.id, {"enr": enr, "records": 0, "before": ZERO, "after": ZERO})
            if rec is None:
                continue
            p["records"] += 1
            p["before"] += before
            p["after"] += after
            months.add(f"{rec.attend_date:%Y-%m}")
            if no_makeup and course.quota_unit == QuotaUnit.hour.value and not rec.deduct_hours:
                st = students.get(enr.student_id)
                missing.append(MissingLeaveTime(attendance_id=rec.id, student_id=enr.student_id,
                                                nickname=st.nickname if st else "", attend_date=rec.attend_date, status=rec.status))
        rows = []
        for p in per.values():
            enr: Enrollment = p["enr"]
            up = unit_price(Decimal(enr.price), Decimal(enr.quota_total))
            st = students.get(enr.student_id)
            rb, ra = p["before"] * up, p["after"] * up
            rows.append(TypeChangeStudent(
                enrollment_id=enr.id, student_id=enr.student_id, student_code=st.student_code if st else "",
                nickname=st.nickname if st else "", quota_unit=course.quota_unit, records=p["records"],
                units_before=float(p["before"]), units_after=float(p["after"]),
                revenue_before=r2(rb), revenue_after=r2(ra), diff=r2(ra - rb)))
        rows.sort(key=lambda r: (-abs(r.diff), r.nickname))
        return CourseTypePreviewOut(
            course_id=course.id, no_makeup=no_makeup, students=len(per), records=sum(p["records"] for p in per.values()),
            months=[], by_student=rows, total_before=0, total_after=0, total_diff=0,
            missing_times=sorted(missing, key=lambda m: (m.attend_date, m.nickname)),
        ), months

    def preview(self, course_id: int, no_makeup: bool, user_id: int, now: datetime) -> CourseTypePreviewOut:
        course = self._course(course_id)
        try:
            changes = self.quota.switch_no_makeup(course, no_makeup, user_id, now)
            out, months = self._summarize(course, no_makeup, changes, now)
            after = self._earned(months, now)
        finally:
            self.session.rollback()
        before = self._earned(months, now)
        out.months = [TypeChangeMonth(month=m, before=r2(before[m]), after=r2(after[m]), diff=r2(after[m] - before[m]))
                      for m in sorted(months)]
        out.total_before = r2(sum(before.values(), ZERO))
        out.total_after = r2(sum(after.values(), ZERO))
        out.total_diff = r2(sum(after.values(), ZERO) - sum(before.values(), ZERO))
        return out

    def apply(self, course: Course, no_makeup: bool, user_id: int, now: datetime) -> None:
        """Switch and log it; the caller commits (with the rest of the course edit)."""
        changes = self.quota.switch_no_makeup(course, no_makeup, user_id, now)
        out, _ = self._summarize(course, no_makeup, changes, now)
        course.no_makeup = no_makeup
        self.session.add(CourseTypeChange(
            course_id=course.id, no_makeup=no_makeup, students=out.students, records=out.records,
            earned_change=sum((Decimal(str(r.diff)) for r in out.by_student), ZERO),
            changed_by=user_id, changed_at=now))

    def history(self, course_id: int) -> list[CourseTypeChangeOut]:
        self._course(course_id)
        rows = self.session.exec(
            select(CourseTypeChange, StaffUser.display_name).join(StaffUser, StaffUser.id == CourseTypeChange.changed_by)
            .where(CourseTypeChange.course_id == course_id).order_by(CourseTypeChange.changed_at.desc())  # type: ignore[union-attr]
        ).all()
        out = []
        for row, name in rows:
            o = CourseTypeChangeOut.model_validate(row)
            o.changed_by_name = name
            out.append(o)
        return out
