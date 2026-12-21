from datetime import date

from fastapi import APIRouter, HTTPException

from ..deps import NowDep, ResourceServiceDep, ScheduleServiceDep, StaffDep, TimetableUserDep
from ..schemas import (
    ClassIn, ClassOut, ClassUpdate, GenerateIn, GenerateOut, RoomIn, RoomOut, SessionIn, SessionOut,
    SessionRosterOut, SessionUpdate, TeacherIn, TeacherOut, TeacherUpdate,
)

from ..services.search import search

router = APIRouter(prefix="/api", tags=["schedule"])


# ---------- teachers / rooms ----------
@router.get("/teachers", response_model=list[TeacherOut])
def list_teachers(_: StaffDep, svc: ResourceServiceDep, active_only: bool = False, q: str | None = None):
    return search(svc.list_teachers(active_only), q, "name", "phone")


@router.post("/teachers", response_model=TeacherOut, status_code=201)
def create_teacher(data: TeacherIn, _: StaffDep, svc: ResourceServiceDep, now: NowDep):
    return svc.create_teacher(data, now)


@router.patch("/teachers/{teacher_id}", response_model=TeacherOut)
def update_teacher(teacher_id: int, data: TeacherUpdate, _: StaffDep, svc: ResourceServiceDep):
    return svc.update_teacher(teacher_id, data)


@router.get("/rooms", response_model=list[RoomOut])
def list_rooms(_: StaffDep, svc: ResourceServiceDep, q: str | None = None):
    return search(svc.list_rooms(), q, "name")


@router.post("/rooms", response_model=RoomOut, status_code=201)
def create_room(data: RoomIn, _: StaffDep, svc: ResourceServiceDep):
    return svc.create_room(data)


@router.patch("/rooms/{room_id}", response_model=RoomOut)
def update_room(room_id: int, data: RoomIn, _: StaffDep, svc: ResourceServiceDep):
    return svc.update_room(room_id, data)


# ---------- recurring classes ----------
@router.get("/classes", response_model=list[ClassOut])
def list_classes(_: StaffDep, svc: ScheduleServiceDep, q: str | None = None):
    return search(svc.list_classes(), q, "name", "label", "course_name", "teacher_name", "room_name")


@router.post("/classes", response_model=ClassOut, status_code=201)
def create_class(data: ClassIn, _: StaffDep, svc: ScheduleServiceDep, now: NowDep):
    return svc.describe_classes([svc.create_class(data, now)])[0]


@router.patch("/classes/{class_id}", response_model=ClassOut)
def update_class(class_id: int, data: ClassUpdate, _: StaffDep, svc: ScheduleServiceDep):
    """Changes apply to sessions generated from now on; existing sessions are edited one by one."""
    return svc.describe_classes([svc.update_class(class_id, data)])[0]


# ---------- sessions ----------
@router.post("/schedule/generate", response_model=GenerateOut)
def generate(data: GenerateIn, _: StaffDep, svc: ScheduleServiceDep):
    return GenerateOut(created=svc.generate(data.start, data.end))


@router.get("/schedule/sessions", response_model=list[SessionOut])
def list_sessions(start: date, end: date, user: TimetableUserDep, svc: ScheduleServiceDep,
                  teacher_id: int | None = None, room_id: int | None = None, student_id: int | None = None):
    """Sessions in [start, end] (missing ones are generated first). Teachers only see their own."""
    if user.role == "teacher":
        if user.teacher_id is None:
            raise HTTPException(403, "บัญชีนี้ยังไม่ได้ผูกกับรายชื่อครู")
        teacher_id, room_id, student_id = user.teacher_id, None, None
    svc.generate(start, end)
    return svc.list_sessions(start, end, teacher_id, room_id, student_id)


@router.post("/schedule/sessions", response_model=SessionOut, status_code=201)
def create_session(data: SessionIn, _: StaffDep, svc: ScheduleServiceDep):
    """One-off or make-up session."""
    return svc.describe_session(svc.create_session(data))


@router.patch("/schedule/sessions/{session_id}", response_model=SessionOut)
def update_session(session_id: int, data: SessionUpdate, _: StaffDep, svc: ScheduleServiceDep):
    """Cancel / change teacher, room or time of one session."""
    return svc.describe_session(svc.update_session(session_id, data))


@router.get("/schedule/sessions/{session_id}/roster", response_model=SessionRosterOut)
def roster(session_id: int, _: StaffDep, svc: ScheduleServiceDep, now: NowDep):
    """Who is expected in this session vs who has scanned."""
    return svc.roster(session_id, now)


@router.get("/schedule/day", response_model=list[SessionRosterOut])
def day_rosters(day: date, _: StaffDep, svc: ScheduleServiceDep, now: NowDep):
    return svc.day_rosters(day, now)
