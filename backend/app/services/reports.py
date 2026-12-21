"""Money reports: cash received, earned revenue, teacher pay and profit.

Cash for a range of Bangkok dates:
- payment = payments (full or installments) not voided, dated by the Bangkok date of paid_at
- fee     = attendance.fee of visits without a package, dated by attend_date
- refund  = quota_ledger rows with reason 'refund' and an amount, dated by created_at (negative)

Earned (value of classes actually taken), by attend_date:
- package units used x unit price (price / quota_total), net of corrections
- plus pay-per-visit fees
Profit = earned - teacher pay of the same days; profit per hour = profit / hours taught.

Teacher pay, counting only days up to today:
- every scheduled session that is not cancelled and where at least one student was present,
  paid to the session's teacher (so a substitute gets it); sessions nobody attended are listed, not paid
- every present attendance with a teacher but no session (private lesson), hours = billable_hours
- pay_type 'session': rate per line; 'hour': hours x rate
- plus manual adjustments (bonus / deduction) that are not voided; in the revenue report only for whole months in range
"""

import calendar
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from ..errors import Invalid, NotFound
from ..models import PayType, TeacherPayAdjustment
from ..repositories.payments import PaymentRepository
from ..repositories.reports import ReportRepository
from ..repositories.schedule import TeacherRepository
from ..schemas import (
    MissingFeeOut, MoneySummaryOut, PayAdjustmentIn, PayAdjustmentOut, PayLine, PayReportOut, RevenueGroup,
    RevenueLine, RevenueOut, TeacherPayOut, VoidIn,
)
from ..timeutil import local_date
from .money import unit_price
from .payments import PaymentService
from .quota import QuotaService, day_start
from .schedule import ScheduleService

CENT = Decimal("0.01")
ZERO = Decimal(0)
MAX_DAYS = 400
NO_TEACHER = "ไม่ระบุครู"
NO_COURSE = "รายครั้ง (ไม่ระบุคอร์ส)"
ADJ_COURSE = "ปรับค่าสอน (โบนัส/หัก)"


def money(v: Decimal | int | float) -> float:
    return float(Decimal(str(v)).quantize(CENT, ROUND_HALF_UP))


def month_bounds(year: int, month: int) -> tuple[date, date]:
    return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])


def hours_between(start, end) -> Decimal:
    minutes = (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute)
    return (Decimal(minutes) / 60).quantize(CENT, ROUND_HALF_UP)


class _Acc:
    """Decimal accumulator behind a RevenueGroup."""

    def __init__(self) -> None:
        self.v = defaultdict(lambda: ZERO)
        self.count = 0

    def to_group(self, key: str) -> RevenueGroup:
        v = self.v
        net = v["payments"] + v["fees"] + v["refunds"]
        profit = v["earned"] - v["teacher_pay"]
        return RevenueGroup(
            key=key, payments=money(v["payments"]), fees=money(v["fees"]), refunds=money(v["refunds"]), net=money(net),
            count=self.count, earned=money(v["earned"]), teacher_pay=money(v["teacher_pay"]), hours=money(v["hours"]),
            profit=money(profit), profit_per_hour=money(profit / v["hours"]) if v["hours"] > 0 else None,
        )


class ReportService:
    def __init__(self, reports: ReportRepository, teachers: TeacherRepository, schedule: ScheduleService,
                 payments: PaymentRepository | None = None, quota: QuotaService | None = None):
        self.reports = reports
        self.teachers = teachers
        self.schedule = schedule
        self.payments = payments
        self.quota = quota

    # ---------- revenue / profit ----------
    def revenue(self, start: date, end: date, now: datetime) -> RevenueOut:
        if end < start or (end - start).days > MAX_DAYS:
            raise Invalid("ช่วงวันที่ไม่ถูกต้อง")
        t_from, t_to = day_start(start), day_start(end + timedelta(days=1))
        teachers = self.reports.teacher_names()
        lines: list[RevenueLine] = []
        by_day: dict[str, _Acc] = defaultdict(_Acc)
        by_course: dict[str, _Acc] = defaultdict(_Acc)
        by_teacher: dict[str, _Acc] = defaultdict(_Acc)

        def add(day: date, course: str | None, teacher: str | None, field: str, amount: Decimal, count: bool = False):
            for acc in (by_day[day.isoformat()], by_course[course or NO_COURSE], by_teacher[teacher or NO_TEACHER]):
                acc.v[field] += amount
                acc.count += 1 if count else 0

        # cash
        for p, enr, st, course, teacher_id in self.reports.payments_between(t_from, t_to):
            d, tname = local_date(p.paid_at), teachers.get(teacher_id)
            lines.append(RevenueLine(date=d, kind="payment", amount=money(p.amount), student_id=st.id, student_code=st.student_code,
                                     nickname=st.nickname, course_name=course.name, teacher_name=tname, ref_id=p.id, note=p.note))
            add(d, course.name, tname, "payments", Decimal(p.amount), True)
        for rec, st, course_name in self.reports.visit_fees(start, end):
            tname = teachers.get(rec.teacher_id)
            lines.append(RevenueLine(date=rec.attend_date, kind="fee", amount=money(rec.fee), student_id=st.id,
                                     student_code=st.student_code, nickname=st.nickname, course_name=course_name,
                                     teacher_name=tname, ref_id=rec.id, note=rec.note))
            add(rec.attend_date, course_name, tname, "fees", Decimal(rec.fee), True)
            add(rec.attend_date, course_name, tname, "earned", Decimal(rec.fee))  # a paid visit is earned the same day
        for row, enr, st, course, teacher_id in self.reports.refunds(t_from, t_to):
            d, tname = local_date(row.created_at), teachers.get(teacher_id)
            lines.append(RevenueLine(date=d, kind="refund", amount=-money(row.amount), student_id=st.id,
                                     student_code=st.student_code, nickname=st.nickname, course_name=course.name,
                                     teacher_name=tname, ref_id=row.id, note=row.note))
            add(d, course.name, tname, "refunds", -Decimal(row.amount), True)
        lines.sort(key=lambda x: (x.date, x.kind, x.ref_id))

        # earned: units used x unit price
        for rec, enr, course, st, class_teacher, units in self.reports.earned_rows(start, end):
            value = units * unit_price(enr.price, enr.quota_total)
            add(rec.attend_date, course.name, teachers.get(rec.teacher_id or class_teacher), "earned", value)

        # teacher pay + hours taught for the same days (up to today)
        until = min(end, local_date(now))
        for tid, ln in self._pay_lines(start, until):
            if ln.paid:
                add(ln.date, ln.course_name, teachers.get(tid), "teacher_pay", Decimal(str(ln.amount)))
                add(ln.date, ln.course_name, teachers.get(tid), "hours", Decimal(str(ln.hours)))
        # bonuses / deductions belong to a whole month: counted when the range covers that month
        y, m = start.year, start.month
        while (y, m) <= (end.year, end.month):
            first, last = month_bounds(y, m)
            if start <= first and last <= end:
                for a in self.reports.adjustments(y, m):
                    if a.voided_at is None:
                        add(first, ADJ_COURSE, teachers.get(a.teacher_id), "teacher_pay", Decimal(a.amount))
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)

        total = _Acc()
        for acc in by_day.values():
            for k, v in acc.v.items():
                total.v[k] += v
            total.count += acc.count
        t = total.to_group("รวม")
        days = [by_day[(start + timedelta(days=i)).isoformat()].to_group((start + timedelta(days=i)).isoformat())
                for i in range((end - start).days + 1)]
        debtors = PaymentService(self.payments, self.quota).outstanding(now) if self.payments and self.quota else []
        return RevenueOut(
            start=start, end=end, payments=t.payments, fees=t.fees, refunds=t.refunds, net=t.net, earned=t.earned,
            teacher_pay=t.teacher_pay, hours=t.hours, profit=t.profit, profit_per_hour=t.profit_per_hour,
            outstanding=money(sum((Decimal(str(d.outstanding)) for d in debtors), ZERO)),
            by_day=days,
            by_course=sorted((a.to_group(k) for k, a in by_course.items()), key=lambda g: (-g.earned, -g.net)),
            by_teacher=sorted((a.to_group(k) for k, a in by_teacher.items()), key=lambda g: (-g.earned, -g.net)),
            lines=lines, debtors=debtors,
        )

    # ---------- teacher pay ----------
    def _pay_lines(self, first: date, until: date) -> list[tuple[int, PayLine]]:
        if until < first:
            return []
        self.schedule.generate(first, until)  # make sure recurring sessions exist
        sessions = self.reports.taught_sessions(first, until)
        present = self.reports.present_per_session({s.id for s, _, _ in sessions})
        teachers = {t.id: t for t in self.teachers.list()}

        def amount_for(teacher_id: int, hours: Decimal) -> float:
            t = teachers[teacher_id]
            rate = Decimal(t.pay_rate)
            return money(rate if t.pay_type == PayType.session.value else hours * rate)

        out: list[tuple[int, PayLine]] = []
        for s, cls, course_name in sessions:
            hours = hours_between(s.start_time, s.end_time)
            came = present.get(s.id, 0)
            out.append((s.teacher_id, PayLine(
                date=s.session_date, kind="session", label=s.title or (cls.name if cls and cls.name else course_name) or "คาบพิเศษ",
                course_name=course_name, start_time=f"{s.start_time:%H:%M}", end_time=f"{s.end_time:%H:%M}",
                students_present=came, hours=float(hours), paid=came > 0,
                amount=amount_for(s.teacher_id, hours) if came > 0 else 0.0,  # nobody came -> not paid
                session_id=s.id, note=s.note if came > 0 else "ไม่มีนักเรียน - ไม่คิดค่าสอน",
            )))
        for rec, st, course_name in self.reports.private_lessons(first, until):
            hours = Decimal(rec.billable_hours or 0)
            out.append((rec.teacher_id, PayLine(
                date=rec.attend_date, kind="private", label=f"สอนเดี่ยว: {st.nickname}", course_name=course_name,
                students_present=1, hours=float(hours), amount=amount_for(rec.teacher_id, hours),
                attendance_id=rec.id, note=rec.note,
            )))
        return out

    def teacher_pay(self, year: int, month: int, now: datetime) -> PayReportOut:
        first, last = month_bounds(year, month)
        until = min(last, local_date(now))
        teachers = {t.id: t for t in self.teachers.list()}
        lines: dict[int, list[PayLine]] = defaultdict(list)
        for tid, ln in self._pay_lines(first, until):
            lines[tid].append(ln)

        adjustments = self.reports.adjustments(year, month)
        names = self.reports.user_names({a.created_by for a in adjustments} | {a.voided_by for a in adjustments if a.voided_by})
        adj_by_teacher: dict[int, list[PayAdjustmentOut]] = defaultdict(list)
        for a in adjustments:
            adj_by_teacher[a.teacher_id].append(self._adj_out(a, names))

        out = []
        for tid, t in teachers.items():
            ls = sorted(lines.get(tid, []), key=lambda x: (x.date, x.start_time or ""))
            paid_ls = [x for x in ls if x.paid]
            adjs = adj_by_teacher.get(tid, [])
            if not t.is_active and not ls and not adjs:
                continue
            base = sum((Decimal(str(x.amount)) for x in ls), ZERO)
            adj_total = sum((Decimal(str(a.amount)) for a in adjs if a.voided_at is None), ZERO)
            out.append(TeacherPayOut(
                teacher_id=tid, name=t.name, pay_type=t.pay_type, pay_rate=money(t.pay_rate),
                sessions=len(paid_ls), hours=float(sum((Decimal(str(x.hours)) for x in paid_ls), ZERO)),
                base=money(base), adjustments_total=money(adj_total), total=money(base + adj_total),
                lines=ls, adjustments=adjs,
            ))
        out.sort(key=lambda x: (-x.total, x.name))
        return PayReportOut(year=year, month=month, until=until, teachers=out,
                            total=money(sum((Decimal(str(x.total)) for x in out), ZERO)))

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
        rev = self.revenue(first, last, now)
        pay = self.teacher_pay(year, month, now)  # includes this month's adjustments
        return MoneySummaryOut(year=year, month=month, payments=rev.payments, fees=rev.fees, refunds=rev.refunds,
                               net=rev.net, earned=rev.earned, teacher_pay=pay.total,
                               profit=money(Decimal(str(rev.earned)) - Decimal(str(pay.total))), outstanding=rev.outstanding)

    def missing_fees(self) -> list[MissingFeeOut]:
        return [
            MissingFeeOut(attendance_id=r.id, attend_date=r.attend_date, student_id=st.id, student_code=st.student_code,
                          nickname=st.nickname, check_in_at=r.check_in_at,
                          billable_hours=float(r.billable_hours) if r.billable_hours is not None else None)
            for r, st in self.reports.missing_fees()
        ]
