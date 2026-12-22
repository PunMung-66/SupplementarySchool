from datetime import date

from fastapi import APIRouter

from ..deps import AttendanceServiceDep, NowDep, StaffDep, StudentServiceDep
from ..schemas import AttendanceEditIn, AttendanceEditOut, AttendanceOut, ManualAttendanceIn, ScanIn, ScanOut
from ..timeutil import local_date

router = APIRouter(prefix="/api", tags=["attendance"])


@router.post("/scan", response_model=ScanOut)
def scan(data: ScanIn, user: StaffDep, svc: AttendanceServiceDep, students: StudentServiceDep, now: NowDep):
    """Check in / out; the visit is always recorded. The result lists the student's usable packages so staff
    can pick / change the course (PATCH /attendance/{id}) now or later."""
    action, message, student, rec, options = svc.scan(
        data.qr_token, user.id, now, data.student_id, data.student_code, data.enrollment_id, data.no_package,
        data.teacher_id)
    quota, warnings = svc.quota_info(rec, now)
    return ScanOut(action=action, message=message, student=students.to_out(student),
                   attendance=svc.to_out(rec, now, student), quota=quota, warnings=warnings,
                   options=svc.quota.describe(options, now))


@router.post("/attendance", response_model=AttendanceOut, status_code=201)
def manual(data: ManualAttendanceIn, user: StaffDep, svc: AttendanceServiceDep, now: NowDep):
    return svc.to_out(svc.manual_checkin(data, user.id, now), now)


@router.get("/attendance", response_model=list[AttendanceOut])
def list_by_date(day: date, _: StaffDep, svc: AttendanceServiceDep, now: NowDep):
    return svc.records_out(svc.by_date(day), now)


@router.get("/attendance/unassigned", response_model=list[AttendanceOut])
def unassigned(_: StaffDep, svc: AttendanceServiceDep, now: NowDep):
    """Check-ins whose course is not chosen yet (no package and not pay-per-visit), newest first."""
    return svc.records_out(svc.unassigned(), now)


@router.get("/attendance/forgotten-checkouts", response_model=list[AttendanceOut])
def forgotten(_: StaffDep, svc: AttendanceServiceDep, now: NowDep):
    return svc.records_out(svc.forgotten_checkouts(local_date(now)), now)


@router.get("/attendance/{attendance_id:int}", response_model=AttendanceOut)
def get_one(attendance_id: int, _: StaffDep, svc: AttendanceServiceDep, now: NowDep):
    return svc.to_out(svc.get(attendance_id), now)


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
