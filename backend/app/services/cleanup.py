"""Clean up (Phase 13): delete finished courses for real, with everything they booked.

A course can be deleted only when every student's course (package) of it is finished and fully paid:
- finished = ended (End course), used up, or expired; and no check-in of it still waiting for a check-out
- fully paid = nothing outstanding on the package and no unpaid per-visit charge (hours beyond the course)
A course with no students at all can be deleted too.

Deleting a course removes the course, its packages, their check-ins (with teacher parts and edit history),
quota rows, payments and refunds, and its timetable slots. Students are kept.

Before anything is deleted:
1. the database is backed up (data/backups/cleanup-<time>.db, the folder km-backup uses)
2. an Excel copy of everything that goes is written next to it (cleanup-<time>.xlsx; also downloadable first)
3. the money reports are worked out with and without the course (`ReportService.facts`), and the difference is
   kept per day / course / teacher in purged_totals, so past months' totals stay the same.
Everything happens in one transaction: if any step fails nothing is deleted.
"""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from pathlib import Path

from openpyxl import Workbook
from sqlalchemy import delete, func, update
from sqlmodel import col, select

from ..config import settings
from ..errors import Invalid
from ..models import (
    Attendance, AttendanceEdit, AttendanceStatus, AttendanceTeacher, ClassSession, Course, CoursePurge, CourseTypeChange,
    Enrollment, LedgerReason, Payment, PurgedTotal, QuotaLedger, SchoolClass, StaffUser, Student,
)
from ..schemas import CleanupCourseOut, CleanupRow, CoursePurgeOut, PurgeIn, PurgeOut
from ..timeutil import local_date, thai_date, to_local
from .excel import _sheet
from .payments import PaymentService
from .quota import QuotaService
from .reports import ReportService

ZERO = Decimal(0)
UNIT_TH = {"hour": "ชม.", "session": "ครั้ง"}
DONE_TH = {"ended": "End course แล้ว", "used_up": "เรียนครบแล้ว", "expired": "หมดอายุแล้ว"}


def confirm_text(names: list[str]) -> str:
    """What the admin must type to delete: the course name, or "ลบ N คอร์ส" for several."""
    return names[0] if len(names) == 1 else f"ลบ {len(names)} คอร์ส"


class CleanupService:
    def __init__(self, quota: QuotaService, payments: PaymentService, reports: ReportService):
        self.quota = quota
        self.payments = payments
        self.reports = reports
        self.session = quota.enrollments.session

    # ---------- what each course has, and what still holds it ----------
    def _data(self, course_ids: set[int] | None = None):
        q = select(Course)
        if course_ids is not None:
            q = q.where(col(Course.id).in_(course_ids))
        courses = {c.id: c for c in self.session.exec(q).all()}
        enrs: dict[int, list[Enrollment]] = defaultdict(list)
        if courses:
            for e in self.session.exec(select(Enrollment).where(col(Enrollment.course_id).in_(set(courses)))
                                       .order_by(Enrollment.id)).all():
                enrs[e.course_id].append(e)
        return courses, enrs

    def _records(self, enrollment_ids: set[int]) -> list[Attendance]:
        if not enrollment_ids:
            return []
        return list(self.session.exec(select(Attendance).where(col(Attendance.enrollment_id).in_(enrollment_ids))
                                      .order_by(Attendance.attend_date, Attendance.id)).all())

    def _payments(self, enrollment_ids: set[int], attendance_ids: set[int]) -> list[Payment]:
        conds = []
        if enrollment_ids:
            conds.append(col(Payment.enrollment_id).in_(enrollment_ids))
        if attendance_ids:
            conds.append(col(Payment.attendance_id).in_(attendance_ids))
        if not conds:
            return []
        from sqlalchemy import or_
        return list(self.session.exec(select(Payment).where(or_(*conds)).order_by(Payment.paid_at, Payment.id)).all())

    def _ledger(self, enrollment_ids: set[int], attendance_ids: set[int]) -> list[QuotaLedger]:
        conds = []
        if enrollment_ids:
            conds.append(col(QuotaLedger.enrollment_id).in_(enrollment_ids))
        if attendance_ids:
            conds.append(col(QuotaLedger.attendance_id).in_(attendance_ids))
        if not conds:
            return []
        from sqlalchemy import or_
        return list(self.session.exec(select(QuotaLedger).where(or_(*conds)).order_by(QuotaLedger.id)).all())

    def status(self, now: datetime, course_ids: set[int] | None = None) -> list[CleanupCourseOut]:
        courses, enrs = self._data(course_ids)
        all_enrs = [e for es in enrs.values() for e in es]
        described = {o.id: o for o in self.quota.describe(all_enrs, now)} if all_enrs else {}
        out = []
        for cid, course in courses.items():
            es = enrs.get(cid, [])
            eids = {e.id for e in es}
            recs = self._records(eids)
            aids = {r.id for r in recs}
            pays = self._payments(eids, aids)
            ledger = self._ledger(eids, aids)
            fees = [r for r in recs if r.status == AttendanceStatus.present.value and r.fee is not None and r.fee > 0]
            visit_owed: dict[int, float] = defaultdict(float)
            for v in self.payments.visit_charges(rows=fees) if fees else []:
                if v.outstanding > 0:
                    rec = next(r for r in recs if r.id == v.attendance_id)
                    visit_owed[rec.enrollment_id] += v.outstanding
            open_of: dict[int, Attendance] = {}
            for r in recs:
                if r.status == AttendanceStatus.present.value and r.check_in_at and r.check_out_at is None:
                    open_of.setdefault(r.enrollment_id, r)

            rows: list[CleanupRow] = []
            students = self.quota.students.by_ids({e.student_id for e in es})
            for e in es:
                o, st = described[e.id], students.get(e.student_id)
                owed = round(max(o.outstanding, o.uncovered_value) + visit_owed.get(e.id, 0), 2)
                unit = UNIT_TH.get(o.quota_unit, "")
                if e.id in open_of:
                    state, reason = "open", f"ยังไม่ได้สแกนออก (เช็คอินวันที่ {thai_date(open_of[e.id].attend_date)})"
                elif o.status in ("active", "low"):
                    state, reason = "studying", f"ยังเรียนอยู่ (เหลือ {o.remaining:g} {unit})"
                elif owed > 0:
                    state = "owing"
                    reason = f"ยังจ่ายไม่ครบ ค้าง {owed:,.2f} บาท"
                    if visit_owed.get(e.id):
                        reason += " (รวมค่าเรียนเกินคอร์ส)"
                else:
                    state, reason = "done", f"{DONE_TH.get(o.status, 'จบแล้ว')} · จ่ายครบ"
                rows.append(CleanupRow(enrollment_id=e.id, student_id=e.student_id,
                                       student_code=st.student_code if st else None,
                                       nickname=st.nickname if st else None,
                                       status=o.status, state=state, reason=reason, owed=owed))
            blockers = []
            # a check-in of this course that also took from another course (moved between courses and not net zero)
            foreign: dict[tuple[int, int], Decimal] = defaultdict(lambda: ZERO)
            for row in ledger:
                if row.enrollment_id not in eids and row.attendance_id is not None:
                    foreign[(row.enrollment_id, row.attendance_id)] += Decimal(row.delta)
            if any(v != 0 for v in foreign.values()):
                blockers.append("มีเช็คชื่อของคอร์สนี้ที่ยังตัดคอร์สอื่นอยู่ด้วย (แก้เช็คชื่อนั้นให้ถูกคอร์สก่อน)")
            by_student: dict[int, list[CleanupRow]] = defaultdict(list)
            for r in rows:
                by_student[r.student_id].append(r)
            done_students = sum(1 for rs in by_student.values() if all(r.state == "done" for r in rs))
            received = sum((Decimal(p.amount) for p in pays if p.voided_at is None), ZERO)
            refunded = sum((Decimal(r.amount) for r in ledger
                            if r.reason == LedgerReason.refund.value and r.amount is not None and r.enrollment_id in eids), ZERO)
            dates = [r.attend_date for r in recs] + [local_date(p.paid_at) for p in pays]
            classes = self.session.exec(select(func.count()).select_from(SchoolClass)
                                        .where(SchoolClass.course_id == cid)).one()
            out.append(CleanupCourseOut(
                course_id=cid, name=course.name, is_archived=course.is_archived, students=len(by_student),
                done_students=done_students, blocking_students=len(by_student) - done_students, enrollments=len(es),
                checkins=len(recs), payments=sum(1 for p in pays if p.voided_at is None),
                cash=float(round(received - refunded, 2)), classes=int(classes or 0),
                first_date=min(dates) if dates else None, last_date=max(dates) if dates else None,
                purgeable=not blockers and all(r.state == "done" for r in rows), blockers=blockers,
                rows=sorted(rows, key=lambda r: (r.state == "done", r.nickname or "")),
            ))
        return sorted(out, key=lambda c: (not c.purgeable, c.blocking_students, c.name))

    # ---------- Excel copy of what will be deleted ----------
    def export(self, course_ids: set[int], now: datetime) -> bytes:
        courses, enrs = self._data(course_ids)
        if not courses:
            raise Invalid("ไม่พบคอร์สที่เลือก")
        teachers = self.reports.reports.teacher_names()
        info = {c.course_id: c for c in self.status(now, set(courses))}
        wb = Workbook()
        ws = wb.active
        ws.title = "คอร์ส"
        _sheet(ws, f"{settings.school_name} · ข้อมูลคอร์สที่จะลบ (Clean up) · {thai_date(now)}",
               ["คอร์ส", "นักเรียน", "แพ็กเกจ", "เช็คชื่อ", "รายการจ่ายเงิน", "เงินรับสุทธิ (บาท)", "ตั้งแต่", "ถึง"],
               [[c.name, i.students, i.enrollments, i.checkins, i.payments, i.cash, thai_date(i.first_date),
                 thai_date(i.last_date)] for cid, c in courses.items() if (i := info[cid])], {5})
        pkg, att, pay, led = [], [], [], []
        for cid, course in courses.items():
            es = enrs.get(cid, [])
            eids = {e.id for e in es}
            students = self.quota.students.by_ids({e.student_id for e in es})
            described = {o.id: o for o in self.quota.describe(es, now)} if es else {}
            enr_of = {e.id: e for e in es}

            def who(student_id: int) -> list:
                st = students.get(student_id) or self.session.get(Student, student_id)
                return [st.student_code if st else "", st.nickname if st else ""]

            for e in es:
                o = described[e.id]
                pkg.append([course.name, *who(e.student_id), thai_date(e.purchased_at), float(e.price),
                            float(e.quota_total), o.used, o.remaining, o.paid_total, o.refunded, o.status,
                            thai_date(e.ended_at), e.note or ""])
            recs = self._records(eids)
            parts = self.reports.reports.teacher_parts({r.id for r in recs})
            for r in recs:
                ps = parts.get(r.id, [])
                tnames = ", ".join(f"{teachers.get(p.teacher_id, '')} {to_local(p.start_at):%H:%M}-{to_local(p.end_at):%H:%M}"
                                   for p in ps) if ps else teachers.get(r.teacher_id, "")
                att.append([course.name, thai_date(r.attend_date), *who(r.student_id), r.status,
                            f"{to_local(r.check_in_at):%H:%M}" if r.check_in_at else "",
                            f"{to_local(r.check_out_at):%H:%M}" if r.check_out_at else "",
                            float(r.billable_hours) if r.billable_hours is not None else "", tnames,
                            float(r.fee) if r.fee is not None else "", r.note or ""])
            aids = {r.id for r in recs}
            for p in self._payments(eids, aids):
                sid = enr_of[p.enrollment_id].student_id if p.enrollment_id in enr_of else \
                    next((r.student_id for r in recs if r.id == p.attendance_id), 0)
                pay.append([course.name, thai_date(p.paid_at), *who(sid),
                            "ค่าคอร์ส" if p.enrollment_id else "ค่าเรียนเกินคอร์ส", float(p.amount), p.method or "",
                            p.note or "", "ยกเลิกแล้ว" if p.voided_at else ""])
            for row in self._ledger(eids, aids):
                sid = enr_of[row.enrollment_id].student_id if row.enrollment_id in enr_of else 0
                led.append([course.name, thai_date(row.created_at), *(who(sid) if sid else ["", ""]), float(row.delta),
                            row.reason, float(row.amount) if row.amount is not None else "", row.note or ""])
        _sheet(wb.create_sheet("แพ็กเกจ"), "แพ็กเกจของนักเรียน",
               ["คอร์ส", "รหัส", "ชื่อเล่น", "วันที่ซื้อ", "ราคา", "จำนวน", "ใช้ไป", "เหลือ", "จ่ายแล้ว", "คืนเงิน", "สถานะ",
                "End course", "หมายเหตุ"], pkg, {4, 8, 9})
        _sheet(wb.create_sheet("เช็คชื่อ"), "เช็คชื่อ",
               ["คอร์ส", "วันที่", "รหัส", "ชื่อเล่น", "สถานะ", "เข้า", "ออก", "ชั่วโมง", "ครู", "ค่าเรียนรายครั้ง", "หมายเหตุ"],
               att, {9})
        _sheet(wb.create_sheet("การจ่ายเงิน"), "การจ่ายเงิน",
               ["คอร์ส", "วันที่", "รหัส", "ชื่อเล่น", "ประเภท", "จำนวนเงิน", "วิธีจ่าย", "หมายเหตุ", "ยกเลิก"], pay, {5})
        _sheet(wb.create_sheet("โควตา"), "การตัด/คืนโควตา",
               ["คอร์ส", "วันที่", "รหัส", "ชื่อเล่น", "จำนวน", "เหตุผล", "เงินคืน", "หมายเหตุ"], led, {6})
        buf = BytesIO()
        wb.save(buf)
        return buf.getvalue()

    # ---------- delete ----------
    def _backup(self, stamp: str) -> str | None:
        """Online copy of the SQLite file into data/backups. None when the database is not a SQLite file."""
        url = self.session.get_bind().url
        if url.get_backend_name() != "sqlite" or not url.database or url.database == ":memory:":
            return None
        folder = Path(settings.data_dir) / "backups"
        name = f"cleanup-{stamp}.db"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            src, dst = sqlite3.connect(url.database), sqlite3.connect(folder / name)
            try:
                src.backup(dst)
            finally:
                dst.close()
                src.close()
        except Exception as e:  # noqa: BLE001
            raise Invalid(f"สำรองฐานข้อมูลไม่ได้ จึงยังไม่ได้ลบอะไร ({e})") from e
        return name

    def _totals(self, start: date, end: date, now: datetime) -> dict[tuple, list]:
        acc: dict[tuple, list] = defaultdict(lambda: [ZERO, 0])
        for day, course, tid, field, amount, count in self.reports.facts(start, end, now)[1]:
            a = acc[(day, course, tid, field)]
            a[0] += amount
            a[1] += count
        return acc

    def _delete(self, course: Course, eids: set[int], aids: set[int]) -> None:
        s = self.session
        if aids:
            s.execute(delete(QuotaLedger).where(col(QuotaLedger.attendance_id).in_(aids)))
            s.execute(delete(Payment).where(col(Payment.attendance_id).in_(aids)))
            s.execute(delete(AttendanceTeacher).where(col(AttendanceTeacher.attendance_id).in_(aids)))
            s.execute(delete(AttendanceEdit).where(col(AttendanceEdit.attendance_id).in_(aids)))
            s.execute(update(Attendance).where(col(Attendance.makeup_for_id).in_(aids)).values(makeup_for_id=None))
            s.execute(delete(Attendance).where(col(Attendance.id).in_(aids)))
        if eids:
            s.execute(delete(QuotaLedger).where(col(QuotaLedger.enrollment_id).in_(eids)))
            s.execute(delete(Payment).where(col(Payment.enrollment_id).in_(eids)))
            s.execute(delete(Enrollment).where(col(Enrollment.id).in_(eids)))
        class_ids = set(s.exec(select(SchoolClass.id).where(SchoolClass.course_id == course.id)).all())
        if class_ids:
            s.execute(update(ClassSession).where(col(ClassSession.class_id).in_(class_ids)).values(class_id=None))
            s.execute(update(Enrollment).where(col(Enrollment.class_id).in_(class_ids)).values(class_id=None))
            s.execute(delete(SchoolClass).where(col(SchoolClass.id).in_(class_ids)))
        s.execute(delete(CourseTypeChange).where(CourseTypeChange.course_id == course.id))
        s.execute(delete(Course).where(Course.id == course.id))
        s.expire_all()

    def purge(self, data: PurgeIn, user_id: int, now: datetime) -> PurgeOut:
        ids = list(dict.fromkeys(data.course_ids))
        info = {c.course_id: c for c in self.status(now, set(ids))}
        missing = [i for i in ids if i not in info]
        if missing:
            raise Invalid("ไม่พบคอร์สที่เลือกบางคอร์ส กรุณาโหลดหน้าใหม่")
        stuck = [info[i].name for i in ids if not info[i].purgeable]
        if stuck:
            raise Invalid(f"ยังลบไม่ได้: {', '.join(stuck)} (ยังมีนักเรียนที่ยังเรียนไม่จบหรือยังจ่ายไม่ครบ)")
        if data.confirm.strip() != confirm_text([info[i].name for i in ids]):
            raise Invalid("ข้อความยืนยันไม่ตรง")

        stamp = f"{to_local(now):%Y%m%d-%H%M%S}"
        backup = self._backup(stamp)
        excel_name = None
        xlsx = self.export(set(ids), now)
        folder = Path(settings.data_dir) / "backups"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            excel_name = f"cleanup-{stamp}.xlsx"
            (folder / excel_name).write_bytes(xlsx)
        except OSError as e:
            raise Invalid(f"บันทึกไฟล์ Excel สำรองไม่ได้ จึงยังไม่ได้ลบอะไร ({e})") from e

        courses, enrs = self._data(set(ids))
        today = local_date(now)
        firsts = [info[i].first_date for i in ids if info[i].first_date]
        refunds_first = [local_date(r.created_at) for i in ids
                         for r in self._ledger({e.id for e in enrs.get(i, [])}, set()) if r.amount is not None]
        start = min(firsts + refunds_first + [today])
        before = self._totals(start, today, now)
        purges: list[CoursePurge] = []
        try:
            for cid in ids:
                c, i = courses[cid], info[cid]
                eids = {e.id for e in enrs.get(cid, [])}
                aids = {r.id for r in self._records(eids)}
                self._delete(c, eids, aids)
                after = self._totals(start, today, now)
                p = CoursePurge(course_id=cid, course_name=i.name, students=i.students, enrollments=i.enrollments,
                                checkins=i.checkins, payments=i.payments, cash=Decimal(str(i.cash)), earned=ZERO,
                                first_date=i.first_date, last_date=i.last_date, backup_file=backup,
                                excel_file=excel_name, purged_by=user_id, purged_at=now)
                self.session.add(p)
                self.session.flush()
                teachers = self.reports.reports.teacher_names()
                earned = ZERO
                for key in set(before) | set(after):
                    amount = before.get(key, [ZERO, 0])[0] - after.get(key, [ZERO, 0])[0]
                    count = before.get(key, [ZERO, 0])[1] - after.get(key, [ZERO, 0])[1]
                    if amount == 0 and count == 0:
                        continue
                    day, course, tid, field = key
                    if field == "earned":
                        earned += amount
                    self.session.add(PurgedTotal(purge_id=p.id, day=day, course_name=course, teacher_id=tid,
                                                 teacher_name=teachers.get(tid), field=field, amount=amount, count=count))
                p.earned = earned.quantize(Decimal("0.01"))
                self.session.add(p)
                self.session.flush()
                purges.append(p)
                before = after
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise
        names = self._names({user_id})
        outs = [self._out(p, names) for p in purges]
        return PurgeOut(purges=outs, backup_file=backup, excel_file=excel_name,
                        message=f"ลบ {len(outs)} คอร์สแล้ว · สำรองไว้ที่ backups/{backup or '-'} และ {excel_name}")

    # ---------- history ----------
    def _names(self, ids: set[int]) -> dict[int, str]:
        if not ids:
            return {}
        return {u.id: u.display_name for u in self.session.exec(select(StaffUser).where(col(StaffUser.id).in_(ids))).all()}

    @staticmethod
    def _out(p: CoursePurge, names: dict[int, str]) -> CoursePurgeOut:
        o = CoursePurgeOut.model_validate(p)
        o.purged_by_name = names.get(p.purged_by)
        return o

    def history(self) -> list[CoursePurgeOut]:
        ps = list(self.session.exec(select(CoursePurge).order_by(col(CoursePurge.purged_at).desc(),
                                                                 col(CoursePurge.id).desc())).all())
        names = self._names({p.purged_by for p in ps})
        return [self._out(p, names) for p in ps]
