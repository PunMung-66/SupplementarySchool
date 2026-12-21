"""Money reports: revenue (cash basis) and monthly teacher pay.

Revenue for a range of Bangkok dates:
- sale   = enrollments.price_paid, dated by the Bangkok date of purchased_at
- fee    = attendance.fee of visits without a package, dated by attend_date
- refund = quota_ledger rows with reason 'refund' and an amount, dated by created_at (negative)

Teacher pay for a month, counting only days up to today:
- every scheduled session that is not cancelled, paid to the session's teacher (so a substitute gets it)
- every present attendance with a teacher but no session (private lesson), hours = billable_hours
- pay_type 'session': rate per line; 'hour': hours x rate
- plus manual adjustments (bonus / deduction) that are not voided
"""

import calendar
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from ..errors import Invalid, NotFound
from ..models import PayType, TeacherPayAdjustment
from ..repositories.reports import ReportRepository
from ..repositories.schedule import TeacherRepository
from ..schemas import (
    MissingFeeOut, MoneySummaryOut, PayAdjustmentIn, PayAdjustmentOut, PayLine, PayReportOut, RevenueGroup,
    RevenueLine, RevenueOut, TeacherPayOut, VoidIn,
)
from ..timeutil import local_date
from .quota import day_start
from .schedule import ScheduleService

CENT = Decimal("0.01")
MAX_DAYS = 400
NO_TEACHER = "ไม่ระบุครู"
NO_COURSE = "รายครั้ง (ไม่ระบุคอร์ส)"


def money(v: Decimal | int | float) -> float:
    return float(Decimal(v).quantize(CENT, ROUND_HALF_UP))


def month_bounds(year: int, month: int) -> tuple[date, date]:
    return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])


def hours_between(start, end) -> Decimal:
    minutes = (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute)
    return (Decimal(minutes) / 60).quantize(CENT, ROUND_HALF_UP)


class ReportService:
    def __init__(self, reports: ReportRepository, teachers: TeacherRepository, schedule: ScheduleService):
        self.reports = reports
        self.teachers = teachers
        self.schedule = schedule

    # ---------- revenue ----------
    def revenue(self, start: date, end: date) -> RevenueOut:
        if end < start or (end - start).days > MAX_DAYS:
            raise Invalid("ช่วงวันที่ไม่ถูกต้อง")
        t_from, t_to = day_start(start), day_start(end + timedelta(days=1))
        teachers = self.reports.teacher_names()
        lines: list[RevenueLine] = []
        for enr, st, course, teacher_id in self.reports.sales(t_from, t_to):
            lines.append(RevenueLine(
                date=local_date(enr.purchased_at), kind="sale", amount=money(enr.price_paid), student_id=st.id,
                student_code=st.student_code, nickname=st.nickname, course_name=course.name,
                teacher_name=teachers.get(teacher_id), ref_id=enr.id, note=enr.note,
            ))
        for rec, st, course_name in self.reports.visit_fees(start, end):
            lines.append(RevenueLine(
                date=rec.attend_date, kind="fee", amount=money(rec.fee), student_id=st.id,
                student_code=st.student_code, nickname=st.nickname, course_name=course_name,
                teacher_name=teachers.get(rec.teacher_id), ref_id=rec.id, note=rec.note,
            ))
        for row, enr, st, course, teacher_id in self.reports.refunds(t_from, t_to):
            lines.append(RevenueLine(
                date=local_date(row.created_at), kind="refund", amount=-money(row.amount), student_id=st.id,
                student_code=st.student_code, nickname=st.nickname, course_name=course.name,
                teacher_name=teachers.get(teacher_id), ref_id=row.id, note=row.note,
            ))
        lines.sort(key=lambda x: (x.date, x.kind, x.ref_id))

        def group(key_of) -> list[RevenueGroup]:
            acc: dict[str, RevenueGroup] = {}
            for ln in lines:
                g = acc.setdefault(key_of(ln), RevenueGroup(key=key_of(ln)))
                field = {"sale": "sales", "fee": "fees", "refund": "refunds"}[ln.kind]
                setattr(g, field, money(Decimal(str(getattr(g, field))) + Decimal(str(ln.amount))))
                g.count += 1
            for g in acc.values():
                g.net = money(Decimal(str(g.sales)) + Decimal(str(g.fees)) + Decimal(str(g.refunds)))
            return list(acc.values())

        by_day = {g.key: g for g in group(lambda ln: ln.date.isoformat())}
        days = [by_day.get((start + timedelta(days=i)).isoformat(), RevenueGroup(key=(start + timedelta(days=i)).isoformat()))
                for i in range((end - start).days + 1)]
        total = {k: money(sum((Decimal(str(ln.amount)) for ln in lines if ln.kind == k), Decimal(0)))
                 for k in ("sale", "fee", "refund")}
        return RevenueOut(
            start=start, end=end, sales=total["sale"], fees=total["fee"], refunds=total["refund"],
            net=money(Decimal(str(total["sale"])) + Decimal(str(total["fee"])) + Decimal(str(total["refund"]))),
            by_day=days,
            by_course=sorted(group(lambda ln: ln.course_name or NO_COURSE), key=lambda g: -g.net),
            by_teacher=sorted(group(lambda ln: ln.teacher_name or NO_TEACHER), key=lambda g: -g.net),
            lines=lines,
        )

    # ---------- teacher pay ----------
    def teacher_pay(self, year: int, month: int, now: datetime) -> PayReportOut:
        first, last = month_bounds(year, month)
        until = min(last, local_date(now))
        if until >= first:
            self.schedule.generate(first, until)  # make sure recurring sessions exist
        sessions = self.reports.taught_sessions(first, until) if until >= first else []
        present = self.reports.present_per_session({s.id for s, _, _ in sessions})
        teachers = {t.id: t for t in self.teachers.list()}
        lines: dict[int, list[PayLine]] = defaultdict(list)

        def amount_for(teacher_id: int, hours: Decimal) -> float:
            t = teachers[teacher_id]
            rate = Decimal(t.pay_rate)
            return money(rate if t.pay_type == PayType.session.value else hours * rate)

        for s, cls, course_name in sessions:
            hours = hours_between(s.start_time, s.end_time)
            lines[s.teacher_id].append(PayLine(
                date=s.session_date, kind="session", label=s.title or (cls.name if cls and cls.name else course_name) or "คาบพิเศษ",
                start_time=f"{s.start_time:%H:%M}", end_time=f"{s.end_time:%H:%M}",
                students_present=present.get(s.id, 0), hours=float(hours), amount=amount_for(s.teacher_id, hours),
                session_id=s.id, note=s.note,
            ))
        if until >= first:
            for rec, st in self.reports.private_lessons(first, until):
                hours = Decimal(rec.billable_hours or 0)
                lines[rec.teacher_id].append(PayLine(
                    date=rec.attend_date, kind="private", label=f"สอนเดี่ยว: {st.nickname}", students_present=1,
                    hours=float(hours), amount=amount_for(rec.teacher_id, hours), attendance_id=rec.id, note=rec.note,
                ))

        adjustments = self.reports.adjustments(year, month)
        names = self.reports.user_names({a.created_by for a in adjustments} | {a.voided_by for a in adjustments if a.voided_by})
        adj_by_teacher: dict[int, list[PayAdjustmentOut]] = defaultdict(list)
        for a in adjustments:
            adj_by_teacher[a.teacher_id].append(self._adj_out(a, names))

        out = []
        for tid, t in teachers.items():
            ls = sorted(lines.get(tid, []), key=lambda x: (x.date, x.start_time or ""))
            adjs = adj_by_teacher.get(tid, [])
            if not t.is_active and not ls and not adjs:
                continue
            base = sum((Decimal(str(x.amount)) for x in ls), Decimal(0))
            adj_total = sum((Decimal(str(a.amount)) for a in adjs if a.voided_at is None), Decimal(0))
            out.append(TeacherPayOut(
                teacher_id=tid, name=t.name, pay_type=t.pay_type, pay_rate=money(t.pay_rate),
                sessions=len(ls), hours=float(sum((Decimal(str(x.hours)) for x in ls), Decimal(0))),
                base=money(base), adjustments_total=money(adj_total), total=money(base + adj_total),
                lines=ls, adjustments=adjs,
            ))
        out.sort(key=lambda x: (-x.total, x.name))
        return PayReportOut(year=year, month=month, until=until, teachers=out,
                            total=money(sum((Decimal(str(x.total)) for x in out), Decimal(0))))

    @staticmethod
    def _adj_out(a: TeacherPayAdjustment, names: dict[int, str]) -> PayAdjustmentOut:
        o = PayAdjustmentOut.model_validate(a)
        o.created_by_name = names.get(a.created_by)
        o.voided_by_name = names.get(a.voided_by) if a.voided_by else None
        return o

    def add_adjustment(self, data: PayAdjustmentIn, user_id: int, now: datetime) -> PayAdjustmentOut:
        if self.teachers.get(data.teacher_id) is None:
            raise NotFound("ไม่พบครู")
        a = self.reports.save(TeacherPayAdjustment(
            teacher_id=data.teacher_id, year=data.year, month=data.month, amount=data.amount.quantize(CENT),
            reason=data.reason, created_by=user_id, created_at=now,
        ))
        return self._adj_out(a, self.reports.user_names({user_id}))

    def void_adjustment(self, adjustment_id: int, data: VoidIn, user_id: int, now: datetime) -> PayAdjustmentOut:
        a = self.reports.get(adjustment_id)
        if a is None:
            raise NotFound("ไม่พบรายการ")
        if a.voided_at is not None:
            raise Invalid("รายการนี้ถูกยกเลิกไปแล้ว")
        a.voided_at, a.voided_by, a.void_reason = now, user_id, data.reason
        a = self.reports.save(a)
        return self._adj_out(a, self.reports.user_names({a.created_by, user_id}))

    # ---------- dashboard ----------
    def summary(self, year: int, month: int, now: datetime) -> MoneySummaryOut:
        first, last = month_bounds(year, month)
        rev = self.revenue(first, last)
        pay = self.teacher_pay(year, month, now)
        return MoneySummaryOut(year=year, month=month, sales=rev.sales, fees=rev.fees, refunds=rev.refunds,
                               net=rev.net, teacher_pay=pay.total)

    def missing_fees(self) -> list[MissingFeeOut]:
        return [
            MissingFeeOut(attendance_id=r.id, attend_date=r.attend_date, student_id=st.id, student_code=st.student_code,
                          nickname=st.nickname, check_in_at=r.check_in_at,
                          billable_hours=float(r.billable_hours) if r.billable_hours is not None else None)
            for r, st in self.reports.missing_fees()
        ]
