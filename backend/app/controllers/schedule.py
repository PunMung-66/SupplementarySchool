from fastapi import APIRouter, HTTPException

from ..deps import NowDep, ResourceServiceDep, ScheduleServiceDep, StaffDep, TimetableUserDep
from ..schemas import ClassIn, ClassOut, ClassUpdate, RemoveOut, RoomIn, RoomOut, TeacherIn, TeacherOut, TeacherUpdate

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


@router.delete("/teachers/{teacher_id}", response_model=RemoveOut)
def remove_teacher(teacher_id: int, _: StaffDep, svc: ResourceServiceDep):
    """Delete for real when unused, otherwise archive (hidden, history kept)."""
    return svc.remove_teacher(teacher_id)


@router.get("/rooms", response_model=list[RoomOut])
def list_rooms(_: StaffDep, svc: ResourceServiceDep, q: str | None = None):
    return search(svc.list_rooms(), q, "name")


@router.post("/rooms", response_model=RoomOut, status_code=201)
def create_room(data: RoomIn, _: StaffDep, svc: ResourceServiceDep):
    return svc.create_room(data)


@router.patch("/rooms/{room_id}", response_model=RoomOut)
def update_room(room_id: int, data: RoomIn, _: StaffDep, svc: ResourceServiceDep):
    return svc.update_room(room_id, data)


@router.delete("/rooms/{room_id}", response_model=RemoveOut)
def remove_room(room_id: int, _: StaffDep, svc: ResourceServiceDep):
    return svc.remove_room(room_id)


# ---------- weekly timetable ----------
@router.get("/classes", response_model=list[ClassOut])
def list_classes(_: StaffDep, svc: ScheduleServiceDep, q: str | None = None):
    return search(svc.list_classes(), q, "name", "label", "course_name", "teacher_name", "room_name")


@router.post("/classes", response_model=ClassOut, status_code=201)
def create_class(data: ClassIn, _: StaffDep, svc: ScheduleServiceDep, now: NowDep):
    return svc.describe_classes([svc.create_class(data, now)])[0]


@router.patch("/classes/{class_id}", response_model=ClassOut)
def update_class(class_id: int, data: ClassUpdate, _: StaffDep, svc: ScheduleServiceDep):
    return svc.describe_classes([svc.update_class(class_id, data)])[0]


@router.delete("/classes/{class_id}", response_model=RemoveOut)
def remove_class(class_id: int, _: StaffDep, svc: ScheduleServiceDep):
    return svc.remove_class(class_id)


@router.get("/timetable", response_model=list[ClassOut])
def timetable(user: TimetableUserDep, svc: ScheduleServiceDep, teacher_id: int | None = None):
    """Weekly timetable (information only). Teachers only see their own classes."""
    if user.role == "teacher":
        if user.teacher_id is None:
            raise HTTPException(403, "บัญชีนี้ยังไม่ได้ผูกกับรายชื่อครู")
        teacher_id = user.teacher_id
    return svc.list_classes(teacher_id)
