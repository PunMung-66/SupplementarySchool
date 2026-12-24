"""Money reports: cash received, earned revenue, teacher pay and profit.

Cash for a range of Bangkok dates:
- payment = payments (full or installments) not voided, dated by the Bangkok date of paid_at
- fee     = money received for per-visit charges (payments linked to a check-in), dated by paid_at
- refund  = quota_ledger rows with reason 'refund' and an amount, dated by created_at (negative)

Earned (value of classes actually taken), by attend_date:
- package units used x unit price (price / quota_total), net of corrections
- plus per-visit charges (pay-per-visit fees and hours beyond a course), by attend_date, paid or not
Profit = earned - teacher pay of the same days; profit per hour = profit / hours taught.

Teacher pay (Phase 7: from check-ins, not from the timetable), counting only days up to today:
- one line per present check-in that has a teacher; the rule is `pay_for_checkin` (one place):
  'hour' teachers get billable hours x rate, 'session' teachers get the rate per check-in.
  So a group of 5 students for 2 hours pays 10 hours (counted per student, like the paper notebook).
- a check-in without a check-out yet has no hours: listed, paid 0 until fixed
- "Multiple teachers": one line per teacher of the check-in, with the hours of that teacher's part(s)
  (`teacher_shares` / `pay_for_checkin`: a per-session teacher still gets one whole session). The earned value of
  the check-in is split between its teachers by time; time no teacher covers is the school's.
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
    CheckinReportOut, CheckinRow, CourseRevenueOut, CourseRevenueRow, MissingFeeOut, MoneySummaryOut, PayAdjustmentIn, PayAdjustmentOut, PayLine, PayReportOut, RevenueGroup,
    RevenueLine, RevenueOut, TeacherPayOut, VoidIn,
)
from ..timeutil import local_date
from .money import fifo, summarize, unit_price
from .search import matches
from .payments import PaymentService
from .quota import QuotaService, day_start
from ..models import Teacher
from ..timeutil import to_local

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


def pay_for_checkin(teacher: Teacher, hours: Decimal | None) -> Decimal | None:
    """THE teacher pay rule for one student's check-in. None = can't be paid yet (no hours known)."""
    rate = Decimal(teacher.pay_rate)
    if teacher.pay_type == PayType.session.value:
        return rate
    if hours is None:
        return None
    return Decimal(hours) * rate


def part_hours(parts) -> Decimal:
    """Hours of one teacher's part(s) of a check-in, rounded like check-ins (nearest 0.5 h)."""
    from .attendance import round_half_hours
    return round_half_hours(sum((p.end_at - p.start_at for p in parts), timedelta(0)))


def teacher_shares(rec, parts) -> list[tuple[int | None, Decimal]]:
    """How a check-in's earned value is split between teachers: (teacher_id or None = school, fraction)."""
    if not parts:
        return [(rec.teacher_id, Decimal(1))]
    secs: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for p in parts:
        secs[p.teacher_id] += Decimal(int((p.end_at - p.start_at).total_seconds()))
    # out of the hours billed (as rounded on the check-in); parts covering more than that share all of it
    if rec.billable_hours is not None:
        total = Decimal(rec.billable_hours) * 3600
    elif rec.check_in_at and rec.check_out_at:
        total = Decimal(int((rec.check_out_at - rec.check_in_at).total_seconds()))
    else:
        total = ZERO
    total = max(total, sum(secs.values(), ZERO))
    out = [(tid, s / total) for tid, s in secs.items()] if total > 0 else [(parts[0].teacher_id, Decimal(1))]
    rest = Decimal(1) - sum((f for _, f in out), ZERO)
    if rest > 0:
        out.append((None, rest))
    return out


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
    def __init__(self, reports: ReportRepository, teachers: TeacherRepository,
                 payments: PaymentRepository | None = None, quota: QuotaService | None = None):
        self.reports = reports
        self.teachers = teachers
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
        for p, enr, st, course, _ in self.reports.payments_between(t_from, t_to):
            d, tname = local_date(p.paid_at), None  # a course is not tied to a teacher
            lines.append(RevenueLine(date=d, kind="payment", amount=money(p.amount), student_id=st.id, student_code=st.student_code,
                                     nickname=st.nickname, course_name=course.name, teacher_name=tname, ref_id=p.id, note=p.note))
            add(d, course.name, tname, "payments", Decimal(p.amount), True)
        for p, rec, st in self.reports.visit_payments_between(t_from, t_to):
            d, tname = local_date(p.paid_at), teachers.get(rec.teacher_id)
            lines.append(RevenueLine(date=d, kind="fee", amount=money(p.amount), student_id=st.id,
                                     student_code=st.student_code, nickname=st.nickname, course_name=None,
                                     teacher_name=tname, ref_id=p.id, note=p.note or rec.note))
            add(d, None, tname, "fees", Decimal(p.amount), True)
        fee_rows = self.reports.visit_fees(start, end)
        earned = self.reports.earned_rows(start, end)
        parts = self.reports.teacher_parts({r.id for r, *_ in fee_rows} | {r.id for r, *_ in earned})

        def add_split(rec, course: str | None, amount: Decimal) -> None:
            shares = teacher_shares(rec, parts.get(rec.id, []))
            left = amount
            for i, (tid, frac) in enumerate(shares):
                part = left if i == len(shares) - 1 else amount * frac
                left -= part
                add(rec.attend_date, course, teachers.get(tid), "earned", part)

        for rec, st, _course in fee_rows:
            add_split(rec, None, Decimal(rec.fee))  # earned the day of the visit
        for row, enr, st, course, _ in self.reports.refunds(t_from, t_to):
            d, tname = local_date(row.created_at), None
            lines.append(RevenueLine(date=d, kind="refund", amount=-money(row.amount), student_id=st.id,
                                     student_code=st.student_code, nickname=st.nickname, course_name=course.name,
                                     teacher_name=tname, ref_id=row.id, note=row.note))
            add(d, course.name, tname, "refunds", -Decimal(row.amount), True)
        lines.sort(key=lambda x: (x.date, x.kind, x.ref_id))

        # earned: units used x unit price
        for rec, enr, course, st, units in earned:
            add_split(rec, course.name, units * unit_price(enr.price, enr.quota_total))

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

    # ---------- simple tables ----------
    def _check_range(self, start: date, end: date) -> None:
        if end < start or (end - start).days > MAX_DAYS:
            raise Invalid("ช่วงวันที่ไม่ถูกต้อง")

    def _coverage_states(self, enrollment_ids: set[int]) -> dict[int, str]:
        """attendance_id -> paid / partial / unpaid, by FIFO over each package's whole history."""
        if not self.payments or not enrollment_ids:
            return {}
        paid = self.payments.paid_totals(enrollment_ids)
        refunded = self.payments.refunded_totals(enrollment_ids)
        used = self.payments.used_units(enrollment_ids)
        enrs = self.quota.enrollments.by_ids(enrollment_ids) if self.quota else {}
        out: dict[int, str] = {}
        for eid, enr in enrs.items():
            ps = summarize(enr.price, enr.quota_total, paid.get(eid, ZERO), refunded.get(eid, ZERO), used.get(eid, ZERO))
            for row in fifo(self.payments.usage(eid), ps.paid_units, ps.unit_price):
                out[row["attendance_id"]] = row["state"]
        return out

    def checkins(self, start: date, end: date, q: str | None = None, student: str | None = None) -> CheckinReportOut:
        """One row per check-in that earned money in the range (package use or pay-per-visit fee)."""
        self._check_range(start, end)
        teachers = self.reports.teacher_names()
        earned = self.reports.earned_rows(start, end)
        states = self._coverage_states({enr.id for _, enr, _, _, _ in earned})
        rows: list[CheckinRow] = []
        names: dict[int, str] = {}
        for rec, enr, course, st, units in earned:
            names[st.id] = f"{st.first_name} {st.last_name or ''}"
            rows.append(CheckinRow(
                attendance_id=rec.id, date=rec.attend_date, student_id=st.id, student_code=st.student_code,
                nickname=st.nickname, course_name=course.name, kind="package",
                teacher_name=teachers.get(rec.teacher_id),
                hours=float(rec.billable_hours) if rec.billable_hours is not None else None,
                units=float(units), unit=course.quota_unit, amount=money(units * unit_price(enr.price, enr.quota_total)),
                pay_state=states.get(rec.id, "paid"),
            ))
        visits = self.reports.visit_fees(start, end)
        vpaid = self.payments.visit_paid_totals({r.id for r, _, _ in visits}) if self.payments else {}
        for rec, st, course_name in visits:
            names[st.id] = f"{st.first_name} {st.last_name or ''}"
            got, fee = vpaid.get(rec.id, ZERO), Decimal(rec.fee)
            rows.append(CheckinRow(
                attendance_id=rec.id, date=rec.attend_date, student_id=st.id, student_code=st.student_code,
                nickname=st.nickname, course_name=f"{course_name} (เกินคอร์ส)" if course_name else NO_COURSE, kind="visit",
                teacher_name=teachers.get(rec.teacher_id),
                hours=float(rec.overflow_hours if rec.overflow_hours is not None else rec.billable_hours)
                if (rec.overflow_hours is not None or rec.billable_hours is not None) else None,
                units=0, unit=None, amount=money(fee),
                pay_state="paid" if got >= fee else ("partial" if got > 0 else "unpaid"),
            ))
        rows = [r for r in rows if matches(q, r.nickname, r.student_code, r.course_name, r.teacher_name)
                and matches(student, r.nickname, r.student_code, names.get(r.student_id))]
        rows.sort(key=lambda r: (r.date, r.nickname, r.attendance_id))
        return CheckinReportOut(
            start=start, end=end, rows=rows, total=money(sum((Decimal(str(r.amount)) for r in rows), ZERO)),
            unpaid_total=money(sum((Decimal(str(r.amount)) for r in rows if r.pay_state != "paid"), ZERO)),
        )

    def by_course(self, start: date, end: date, now: datetime, q: str | None = None) -> CourseRevenueOut:
        """One row per course: who came, value of classes taken, teacher pay for them, and what is left."""
        self._check_range(start, end)
        acc: dict[str, dict] = defaultdict(lambda: {"students": set(), "checkins": 0, "hours": ZERO,
                                                    "earned": ZERO, "pay": ZERO})
        for r in self.checkins(start, end).rows:
            a = acc[r.course_name]
            a["students"].add(r.student_id)
            a["checkins"] += 1
            a["earned"] += Decimal(str(r.amount))
        for _, ln in self._pay_lines(start, min(end, local_date(now))):
            if ln.paid:
                a = acc[ln.course_name or NO_COURSE]
                a["hours"] += Decimal(str(ln.hours))
                a["pay"] += Decimal(str(ln.amount))
        y, m = start.year, start.month
        while (y, m) <= (end.year, end.month):  # bonuses / deductions: whole months only
            first, last = month_bounds(y, m)
            if start <= first and last <= end:
                for adj in self.reports.adjustments(y, m):
                    if adj.voided_at is None:
                        acc[ADJ_COURSE]["pay"] += Decimal(adj.amount)
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)

        def row(name: str, a: dict) -> CourseRevenueRow:
            return CourseRevenueRow(course=name, students=len(a["students"]), checkins=a["checkins"],
                                    hours=money(a["hours"]), earned=money(a["earned"]), teacher_pay=money(a["pay"]),
                                    net=money(a["earned"] - a["pay"]))
        rows = sorted((row(k, a) for k, a in acc.items() if matches(q, k)), key=lambda r: (-r.earned, r.course))
        total = {"students": set().union(*(acc[r.course]["students"] for r in rows)) if rows else set(),
                 "checkins": sum(r.checkins for r in rows),
                 "hours": sum((Decimal(str(r.hours)) for r in rows), ZERO),
                 "earned": sum((Decimal(str(r.earned)) for r in rows), ZERO),
                 "pay": sum((Decimal(str(r.teacher_pay)) for r in rows), ZERO)}
        return CourseRevenueOut(start=start, end=end, rows=rows, total=row("รวม", total))

    # ---------- teacher pay ----------
    def _pay_lines(self, first: date, until: date) -> list[tuple[int, PayLine]]:
        """One line per present check-in with a teacher, priced by `pay_for_checkin`."""
        if until < first:
            return []
        teachers = {t.id: t for t in self.teachers.list(archived=True)}
        out: list[tuple[int, PayLine]] = []
        rows = self.reports.taught_checkins(first, until)
        all_parts = self.reports.teacher_parts({rec.id for rec, *_ in rows})
        for rec, st, course_name in rows:
            parts = all_parts.get(rec.id, [])
            if parts:  # several teachers: one line each, the hours of that teacher's part(s)
                by_teacher: dict[int, list] = defaultdict(list)
                for p in parts:
                    by_teacher[p.teacher_id].append(p)
                pieces = [(tid, ps[0].start_at, ps[-1].end_at, part_hours(ps)) for tid, ps in by_teacher.items()]
            else:
                hours = Decimal(rec.billable_hours) if rec.billable_hours is not None else None
                pieces = [(rec.teacher_id, rec.check_in_at, rec.check_out_at, hours)]
            for tid, t_in, t_out, hours in pieces:
                amount = pay_for_checkin(teachers[tid], hours)
                note = rec.note if amount is not None else "ยังไม่สแกนออก - ยังคิดค่าสอนไม่ได้"
                if parts:
                    note = "สอนร่วมกับครูคนอื่น (หลายครู)" + (f" · {rec.note}" if rec.note else "")
                out.append((tid, PayLine(
                    date=rec.attend_date, attendance_id=rec.id, student_id=st.id, student_code=st.student_code,
                    nickname=st.nickname, course_name=course_name or NO_COURSE,
                    check_in=f"{to_local(t_in):%H:%M}" if t_in else None,
                    check_out=f"{to_local(t_out):%H:%M}" if t_out else None,
                    hours=float(hours or 0), amount=money(amount or 0), paid=amount is not None, note=note,
                )))
        return out

    def teacher_pay(self, year: int, month: int, now: datetime) -> PayReportOut:
        first, last = month_bounds(year, month)
        until = min(last, local_date(now))
        teachers = {t.id: t for t in self.teachers.list(archived=True)}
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
            ls = sorted(lines.get(tid, []), key=lambda x: (x.date, x.check_in or "", x.attendance_id))
            paid_ls = [x for x in ls if x.paid]
            adjs = adj_by_teacher.get(tid, [])
            if not t.is_active and not ls and not adjs:
                continue
            base = sum((Decimal(str(x.amount)) for x in ls), ZERO)
            adj_total = sum((Decimal(str(a.amount)) for a in adjs if a.voided_at is None), ZERO)
            out.append(TeacherPayOut(
                teacher_id=tid, name=t.name, pay_type=t.pay_type, pay_rate=money(t.pay_rate),
                checkins=len(paid_ls), hours=float(sum((Decimal(str(x.hours)) for x in paid_ls), ZERO)),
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
