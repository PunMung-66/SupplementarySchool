from datetime import date

from fastapi import APIRouter

from ..deps import AttendanceServiceDep, NowDep, StaffDep, StudentServiceDep
from ..schemas import AttendanceEditIn, AttendanceEditOut, AttendanceOut, ManualAttendanceIn, ScanIn, ScanOut
from ..timeutil import local_date

router = APIRouter(prefix="/api", tags=["attendance"])


@router.post("/scan", response_model=ScanOut)
def scan(data: ScanIn, user: StaffDep, svc: AttendanceServiceDep, students: StudentServiceDep, now: NowDep):
    action, message, student, rec = svc.scan(data.qr_token, user.id, now)
    return ScanOut(action=action, message=message, student=students.to_out(student),
                   attendance=svc.to_out(rec, local_date(now), student))


@router.post("/attendance", response_model=AttendanceOut, status_code=201)
def manual(data: ManualAttendanceIn, user: StaffDep, svc: AttendanceServiceDep, now: NowDep):
    return svc.to_out(svc.manual_checkin(data, user.id, now), local_date(now))


@router.get("/attendance", response_model=list[AttendanceOut])
def list_by_date(day: date, _: StaffDep, svc: AttendanceServiceDep, now: NowDep):
    return svc.records_out(svc.by_date(day), local_date(now))


@router.get("/attendance/forgotten-checkouts", response_model=list[AttendanceOut])
def forgotten(_: StaffDep, svc: AttendanceServiceDep, now: NowDep):
    today = local_date(now)
    return svc.records_out(svc.forgotten_checkouts(today), today)


@router.patch("/attendance/{attendance_id}", response_model=AttendanceOut)
def edit(attendance_id: int, data: AttendanceEditIn, user: StaffDep, svc: AttendanceServiceDep, now: NowDep):
    return svc.to_out(svc.edit(attendance_id, data, user.id, now), local_date(now), edited=True)


@router.get("/attendance/{attendance_id}/edits", response_model=list[AttendanceEditOut])
def edit_history(attendance_id: int, _: StaffDep, svc: AttendanceServiceDep):
    return svc.edit_history(attendance_id)
