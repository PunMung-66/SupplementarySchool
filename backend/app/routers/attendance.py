from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import select

from ..auth import SessionDep, StaffDep
from ..clock import get_now
from ..models import Attendance, AttendanceEdit, StaffUser, Student
from ..schemas import AttendanceEditIn, AttendanceEditOut, AttendanceOut, ManualAttendanceIn, ScanIn, ScanOut
from ..services import attendance as svc
from ..services.students import student_out
from ..timeutil import local_date

router = APIRouter(prefix="/api", tags=["attendance"])
NowDep = Annotated[datetime, Depends(get_now)]


@router.post("/scan", response_model=ScanOut)
def scan(data: ScanIn, user: StaffDep, session: SessionDep, now: NowDep):
    action, message, student, rec = svc.scan(session, data.qr_token, user.id, now)
    return ScanOut(
        action=action, message=message, student=student_out(session, student),
        attendance=svc.to_out(rec, local_date(now), student),
    )


@router.post("/attendance", response_model=AttendanceOut, status_code=201)
def manual(data: ManualAttendanceIn, user: StaffDep, session: SessionDep, now: NowDep):
    rec = svc.manual_checkin(session, data, user.id, now)
    return svc.to_out(rec, local_date(now), session.get(Student, rec.student_id))


@router.get("/attendance", response_model=list[AttendanceOut])
def list_by_date(_: StaffDep, session: SessionDep, now: NowDep, day: date):
    recs = session.exec(select(Attendance).where(Attendance.attend_date == day).order_by(Attendance.check_in_at)).all()
    return svc.records_out(session, list(recs), local_date(now))


@router.get("/attendance/forgotten-checkouts", response_model=list[AttendanceOut])
def forgotten(_: StaffDep, session: SessionDep, now: NowDep):
    today = local_date(now)
    return svc.records_out(session, svc.find_forgotten_checkouts(session, today), today)


def _get(session, attendance_id: int) -> Attendance:
    rec = session.get(Attendance, attendance_id)
    if rec is None:
        raise HTTPException(404, "ไม่พบรายการ")
    return rec


@router.patch("/attendance/{attendance_id}", response_model=AttendanceOut)
def edit(attendance_id: int, data: AttendanceEditIn, user: StaffDep, session: SessionDep, now: NowDep):
    rec = svc.edit_attendance(session, _get(session, attendance_id), data, user.id, now)
    return svc.to_out(rec, local_date(now), session.get(Student, rec.student_id), edited=True)


@router.get("/attendance/{attendance_id}/edits", response_model=list[AttendanceEditOut])
def edit_history(attendance_id: int, _: StaffDep, session: SessionDep):
    _get(session, attendance_id)
    rows = session.exec(
        select(AttendanceEdit, StaffUser.display_name)
        .join(StaffUser, StaffUser.id == AttendanceEdit.edited_by)
        .where(AttendanceEdit.attendance_id == attendance_id)
        .order_by(AttendanceEdit.edited_at, AttendanceEdit.id)
    ).all()
    out = []
    for edit_row, name in rows:
        o = AttendanceEditOut.model_validate(edit_row)
        o.edited_by_name = name
        out.append(o)
    return out
