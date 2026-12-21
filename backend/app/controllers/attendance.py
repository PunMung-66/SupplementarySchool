from datetime import date

from fastapi import APIRouter

from ..deps import AttendanceServiceDep, NowDep, StaffDep, StudentServiceDep
from ..schemas import AttendanceEditIn, AttendanceEditOut, AttendanceOut, ManualAttendanceIn, ScanIn, ScanOut, SessionMarkIn
from ..timeutil import local_date

router = APIRouter(prefix="/api", tags=["attendance"])


@router.post("/schedule/sessions/{session_id}/mark", response_model=AttendanceOut, status_code=201)
def mark_session(session_id: int, data: SessionMarkIn, user: StaffDep, svc: AttendanceServiceDep, now: NowDep):
    """Mark a student absent / on leave for a session (from the roster)."""
    rec = svc.mark_for_session(session_id, data.student_id, data.status, data.note, user.id, now)
    return svc.to_out(rec, now)


@router.post("/scan", response_model=ScanOut)
def scan(data: ScanIn, user: StaffDep, svc: AttendanceServiceDep, students: StudentServiceDep, now: NowDep):
    action, message, student, rec = svc.scan(data.qr_token, user.id, now, data.student_id, data.student_code)
    quota, warnings = svc.quota_info(rec, now)
    return ScanOut(action=action, message=message, student=students.to_out(student),
                   attendance=svc.to_out(rec, now, student), quota=quota, warnings=warnings)


@router.post("/attendance", response_model=AttendanceOut, status_code=201)
def manual(data: ManualAttendanceIn, user: StaffDep, svc: AttendanceServiceDep, now: NowDep):
    return svc.to_out(svc.manual_checkin(data, user.id, now), now)


@router.get("/attendance", response_model=list[AttendanceOut])
def list_by_date(day: date, _: StaffDep, svc: AttendanceServiceDep, now: NowDep):
    return svc.records_out(svc.by_date(day), now)


@router.get("/attendance/forgotten-checkouts", response_model=list[AttendanceOut])
def forgotten(_: StaffDep, svc: AttendanceServiceDep, now: NowDep):
    return svc.records_out(svc.forgotten_checkouts(local_date(now)), now)


@router.patch("/attendance/{attendance_id}", response_model=AttendanceOut)
def edit(attendance_id: int, data: AttendanceEditIn, user: StaffDep, svc: AttendanceServiceDep, now: NowDep):
    return svc.to_out(svc.edit(attendance_id, data, user.id, now), now, edited=True)


@router.delete("/attendance/{attendance_id}", status_code=204)
def delete(attendance_id: int, user: StaffDep, svc: AttendanceServiceDep, now: NowDep):
    """Delete a check-in record (admin + staff). Quota it used is returned."""
    svc.delete(attendance_id, user.id, now)


@router.get("/attendance/{attendance_id}/edits", response_model=list[AttendanceEditOut])
def edit_history(attendance_id: int, _: StaffDep, svc: AttendanceServiceDep):
    return svc.edit_history(attendance_id)


@router.get("/students/{student_id}/makeup-candidates", response_model=list[AttendanceOut])
def makeup_candidates(student_id: int, _: StaffDep, svc: AttendanceServiceDep, now: NowDep):
    """Leave records of this student that have no make-up class yet."""
    return svc.records_out(svc.makeup_candidates(student_id), now)
