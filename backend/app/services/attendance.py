"""Attendance business rules: QR scan, manual check-in, audited edits."""

from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from fastapi import HTTPException
from sqlmodel import Session, col, select

from ..config import settings
from ..models import (
    Attendance,
    AttendanceEdit,
    AttendanceMethod,
    AttendanceStatus,
    Student,
    StudentCard,
    StudentStatus,
)
from ..schemas import AttendanceEditIn, AttendanceOut, ManualAttendanceIn
from ..timeutil import iso_utc, local_date, to_utc


def round_half_hours(delta: timedelta) -> Decimal:
    """Duration rounded to the nearest 0.5 hour (half-up), e.g. 1h44m -> 1.5, 1h45m -> 2.0."""
    seconds = max(Decimal(int(delta.total_seconds())), Decimal(0))
    halves = (seconds / Decimal(1800)).quantize(Decimal(1), rounding=ROUND_HALF_UP)
    return (halves / 2).quantize(Decimal("0.01"))


def is_forgot_checkout(rec: Attendance, today: date) -> bool:
    return (
        rec.status == AttendanceStatus.present.value
        and rec.check_in_at is not None
        and rec.check_out_at is None
        and rec.attend_date < today
    )


def edited_ids(session: Session, ids: list[int]) -> set[int]:
    if not ids:
        return set()
    return set(
        session.exec(
            select(AttendanceEdit.attendance_id)
            .where(col(AttendanceEdit.attendance_id).in_(ids))
            .distinct()
        ).all()
    )


def to_out(
    rec: Attendance, today: date, student: Student | None = None, edited: bool = False
) -> AttendanceOut:
    out = AttendanceOut.model_validate(rec)
    out.forgot_checkout = is_forgot_checkout(rec, today)
    out.edited = edited
    if student:
        out.student_code = student.student_code
        out.student_nickname = student.nickname
        out.student_name = f"{student.first_name} {student.last_name or ''}".strip()
    return out


def records_out(session: Session, records: list[Attendance], today: date) -> list[AttendanceOut]:
    student_ids = {r.student_id for r in records}
    students = (
        {s.id: s for s in session.exec(select(Student).where(col(Student.id).in_(student_ids))).all()}
        if student_ids
        else {}
    )
    edited = edited_ids(session, [r.id for r in records])
    return [to_out(r, today, students.get(r.student_id), r.id in edited) for r in records]


def find_forgotten_checkouts(session: Session, today: date) -> list[Attendance]:
    """'Auto close' rule: records from previous days that were checked in but never
    checked out are left open (we don't guess the time) and flagged as
    'ลืมสแกนออก' so staff can fix them via an audited edit."""
    return list(
        session.exec(
            select(Attendance)
            .where(
                Attendance.status == AttendanceStatus.present.value,
                col(Attendance.check_in_at).is_not(None),
                col(Attendance.check_out_at).is_(None),
                Attendance.attend_date < today,
            )
            .order_by(Attendance.attend_date, Attendance.id)
        ).all()
    )


def _day_record(session: Session, student_id: int, day: date) -> Attendance | None:
    return session.exec(
        select(Attendance)
        .where(Attendance.student_id == student_id, Attendance.attend_date == day)
        .order_by(col(Attendance.id).desc())
    ).first()


def _log(session: Session, rec: Attendance, field: str, old, new, reason: str, user_id: int, now: datetime):
    session.add(
        AttendanceEdit(
            attendance_id=rec.id,
            field=field,
            old_value=_fmt(old),
            new_value=_fmt(new),
            reason=reason,
            edited_by=user_id,
            edited_at=now,
        )
    )


def _fmt(v) -> str | None:
    if v is None:
        return None
    if isinstance(v, datetime):
        return iso_utc(v)
    if isinstance(v, Decimal):
        return format(v.normalize(), "f")
    return str(v)


# ---------------- scan ----------------
def scan(session: Session, qr_token: str, user_id: int, now: datetime) -> tuple[str, str, Student, Attendance]:
    card = session.exec(select(StudentCard).where(StudentCard.qr_token == qr_token.strip())).first()
    if card is None:
        raise HTTPException(404, "ไม่พบบัตรนี้ในระบบ")
    if card.revoked_at is not None:
        raise HTTPException(410, "บัตรนี้ถูกยกเลิกแล้ว กรุณาใช้บัตรใบใหม่")
    student = session.get(Student, card.student_id)
    if student is None or student.status != StudentStatus.active.value:
        raise HTTPException(403, "นักเรียนคนนี้ไม่ได้อยู่ในสถานะใช้งาน")

    today = local_date(now)
    window = timedelta(seconds=settings.duplicate_scan_seconds)
    rec = _day_record(session, student.id, today)

    if rec is None:
        rec = Attendance(
            student_id=student.id,
            attend_date=today,
            status=AttendanceStatus.present.value,
            method=AttendanceMethod.qr.value,
            check_in_at=now,
            created_by=user_id,
            created_at=now,
        )
        session.add(rec)
        session.commit()
        session.refresh(rec)
        return "check_in", f"เช็คอินแล้ว สวัสดี {student.nickname}", student, rec

    if rec.status != AttendanceStatus.present.value or rec.check_in_at is None:
        # was marked leave/absent but the student showed up: convert to present
        reason = "สแกนบัตรเข้าเรียน (เดิมบันทึกเป็นลา/ขาด)"
        _log(session, rec, "status", rec.status, AttendanceStatus.present.value, reason, user_id, now)
        _log(session, rec, "check_in_at", rec.check_in_at, now, reason, user_id, now)
        rec.status = AttendanceStatus.present.value
        rec.check_in_at = now
        session.add(rec)
        session.commit()
        session.refresh(rec)
        return "check_in", f"เช็คอินแล้ว สวัสดี {student.nickname}", student, rec

    last_scan = rec.check_out_at or rec.check_in_at
    if now - last_scan < window:
        return "duplicate", "สแกนซ้ำ ระบบบันทึกไว้แล้ว", student, rec

    if rec.check_out_at is not None:
        return "already_checked_out", f"{student.nickname} สแกนออกไปแล้ววันนี้", student, rec

    rec.check_out_at = now
    rec.billable_hours = round_half_hours(now - rec.check_in_at)
    session.add(rec)
    session.commit()
    session.refresh(rec)
    return "check_out", f"เช็คเอาท์แล้ว บ๊ายบาย {student.nickname}", student, rec


# ---------------- manual ----------------
def _validate_times(status: str, check_in: datetime | None, check_out: datetime | None):
    if status == AttendanceStatus.present.value and check_in is None:
        raise HTTPException(422, "สถานะ 'มาเรียน' ต้องมีเวลาเข้า")
    if check_out is not None and check_in is None:
        raise HTTPException(422, "มีเวลาออกแต่ไม่มีเวลาเข้า")
    if check_in and check_out and check_out < check_in:
        raise HTTPException(422, "เวลาออกต้องไม่ก่อนเวลาเข้า")


def manual_checkin(session: Session, data: ManualAttendanceIn, user_id: int, now: datetime) -> Attendance:
    student = session.get(Student, data.student_id)
    if student is None:
        raise HTTPException(404, "ไม่พบนักเรียน")
    if _day_record(session, student.id, data.attend_date) is not None:
        raise HTTPException(409, "มีบันทึกของนักเรียนคนนี้ในวันนั้นแล้ว กรุณาแก้ไขรายการเดิม")
    if data.attend_date > local_date(now):
        raise HTTPException(422, "ไม่สามารถบันทึกล่วงหน้าได้")

    check_in = to_utc(data.check_in_at) if data.check_in_at else None
    check_out = to_utc(data.check_out_at) if data.check_out_at else None
    if data.status != AttendanceStatus.present.value:
        check_in = check_out = None
    _validate_times(data.status, check_in, check_out)

    hours = data.billable_hours
    if hours is None and check_in and check_out:
        hours = round_half_hours(check_out - check_in)
    rec = Attendance(
        student_id=student.id,
        attend_date=data.attend_date,
        status=data.status,
        method=AttendanceMethod.manual.value,
        check_in_at=check_in,
        check_out_at=check_out,
        billable_hours=hours if data.status == AttendanceStatus.present.value else None,
        note=data.note,
        created_by=user_id,
        created_at=now,
    )
    session.add(rec)
    session.commit()
    session.refresh(rec)
    return rec


# ---------------- edit ----------------
EDITABLE = ("status", "check_in_at", "check_out_at", "billable_hours", "note")


def edit_attendance(
    session: Session, rec: Attendance, data: AttendanceEditIn, user_id: int, now: datetime
) -> Attendance:
    provided = data.model_fields_set - {"reason"}
    new = {f: getattr(rec, f) for f in EDITABLE}
    for f in provided:
        v = getattr(data, f)
        if f in ("check_in_at", "check_out_at") and v is not None:
            v = to_utc(v)
        if f == "billable_hours" and v is not None:
            v = Decimal(v).quantize(Decimal("0.01"))
        if f == "note" and isinstance(v, str):
            v = v.strip() or None
        new[f] = v

    if new["status"] != AttendanceStatus.present.value and "status" in provided:
        # leave/absent carry no times or hours
        new["check_in_at"] = new["check_out_at"] = new["billable_hours"] = None
    times_changed = (
        new["check_in_at"] != rec.check_in_at or new["check_out_at"] != rec.check_out_at
    )
    if (
        times_changed
        and "billable_hours" not in provided
        and new["check_in_at"]
        and new["check_out_at"]
    ):
        new["billable_hours"] = round_half_hours(new["check_out_at"] - new["check_in_at"])
    _validate_times(new["status"], new["check_in_at"], new["check_out_at"])

    changed = [f for f in EDITABLE if _fmt(new[f]) != _fmt(getattr(rec, f))]
    if not changed:
        raise HTTPException(422, "ไม่มีข้อมูลที่เปลี่ยนแปลง")
    for f in changed:
        _log(session, rec, f, getattr(rec, f), new[f], data.reason, user_id, now)
        setattr(rec, f, new[f])
    session.add(rec)
    session.commit()
    session.refresh(rec)
    return rec


def count_by_status(records: list[Attendance], today: date) -> dict[str, int]:
    out = {"present": 0, "leave": 0, "absent": 0, "forgot_checkout": 0}
    for r in records:
        if r.status in out:
            out[r.status] += 1
        if is_forgot_checkout(r, today):
            out["forgot_checkout"] += 1
    return out


def month_records(session: Session, start: date, end: date, student_id: int | None = None) -> list[Attendance]:
    stmt = select(Attendance).where(Attendance.attend_date >= start, Attendance.attend_date < end)
    if student_id is not None:
        stmt = stmt.where(Attendance.student_id == student_id)
    return list(session.exec(stmt.order_by(Attendance.attend_date, Attendance.check_in_at, Attendance.id)).all())


