"""Teachers, rooms and the weekly timetable.

Since Phase 7 the timetable is information only: which teacher teaches which course, in which
room, on which weekday and time. Quota, money and teacher pay come from check-ins, never from
the timetable. (Old per-date class_sessions rows are kept in the database but no longer used.)

Overlaps (same teacher or same room at the same time on the same weekday) are shown as warnings.
"""

from collections import defaultdict
from datetime import datetime, time

from sqlmodel import select

from ..errors import Conflict, Invalid, NotFound
from ..models import Attendance, ClassSession, Course, Enrollment, Room, SchoolClass, StaffUser, Teacher, TeacherPayAdjustment
from ..repositories.courses import CourseRepository
from ..repositories.enrollments import EnrollmentRepository
from ..repositories.schedule import ClassRepository, RoomRepository, TeacherRepository
from ..schemas import ClassIn, ClassOut, ClassUpdate, RemoveOut, RoomIn, TeacherIn, TeacherUpdate
from ..timeutil import local_date
from .removal import remove_or_archive

WEEKDAYS_TH = ["จันทร์", "อังคาร", "พุธ", "พฤหัสบดี", "ศุกร์", "เสาร์", "อาทิตย์"]


def _check_times(start: time, end: time) -> None:
    if end <= start:
        raise Invalid("เวลาเลิกต้องหลังเวลาเริ่ม")


def overlaps(a: SchoolClass, b: SchoolClass) -> bool:
    return a.weekday == b.weekday and a.start_time < b.end_time and b.start_time < a.end_time


class ResourceService:
    """Teachers and rooms."""

    def __init__(self, teachers: TeacherRepository, rooms: RoomRepository):
        self.teachers = teachers
        self.rooms = rooms

    def list_teachers(self, active_only: bool = False) -> list[Teacher]:
        return self.teachers.list(active_only)

    def get_teacher(self, teacher_id: int) -> Teacher:
        t = self.teachers.get(teacher_id)
        if t is None or t.is_archived:
            raise NotFound("ไม่พบครู")
        return t

    def create_teacher(self, data: TeacherIn, now: datetime) -> Teacher:
        return self.teachers.save(Teacher(**data.model_dump(), created_at=now))

    def update_teacher(self, teacher_id: int, data: TeacherUpdate) -> Teacher:
        t = self.get_teacher(teacher_id)
        for k, v in data.model_dump(exclude_unset=True).items():
            if v is None and k != "phone":
                continue
            setattr(t, k, v)
        return self.teachers.save(t)

    def remove_teacher(self, teacher_id: int) -> RemoveOut:
        t = self.get_teacher(teacher_id)
        r = self.teachers
        refs = (r.count(Attendance.teacher_id, t.id) + r.count(SchoolClass.teacher_id, t.id)
                + r.count(ClassSession.teacher_id, t.id) + r.count(TeacherPayAdjustment.teacher_id, t.id)
                + r.count(StaffUser.teacher_id, t.id))
        if refs == 0:  # nothing important points here; a course's "usual teacher" is just cleared
            for c in r.session.exec(select(Course).where(Course.teacher_id == t.id)).all():
                c.teacher_id = None
        return remove_or_archive(r, t, refs, "ครู")

    def list_rooms(self) -> list[Room]:
        return self.rooms.list()

    def get_room(self, room_id: int) -> Room:
        r = self.rooms.get(room_id)
        if r is None or r.is_archived:
            raise NotFound("ไม่พบห้อง")
        return r

    def create_room(self, data: RoomIn) -> Room:
        if self.rooms.by_name(data.name.strip()):
            raise Conflict("มีห้องชื่อนี้แล้ว")
        return self.rooms.save(Room(name=data.name.strip(), capacity=data.capacity))

    def update_room(self, room_id: int, data: RoomIn) -> Room:
        r = self.get_room(room_id)
        other = self.rooms.by_name(data.name.strip())
        if other and other.id != r.id:
            raise Conflict("มีห้องชื่อนี้แล้ว")
        r.name, r.capacity = data.name.strip(), data.capacity
        return self.rooms.save(r)

    def remove_room(self, room_id: int) -> RemoveOut:
        room = self.get_room(room_id)
        refs = self.rooms.count(SchoolClass.room_id, room.id) + self.rooms.count(ClassSession.room_id, room.id)
        if refs:  # free the unique name so a new room can use it
            room.name = f"{room.name} (ลบ #{room.id})"[:64]
        return remove_or_archive(self.rooms, room, refs, "ห้อง")

    def seed_demo_teachers(self, now: datetime) -> list[Teacher]:
        """Optional demo data (not part of migrations)."""
        out = []
        for name in ("หมวย", "Ben", "OTWO", "โอม"):
            t = self.teachers.by_name(name) or self.teachers.save(
                Teacher(name=name, pay_type="hour", pay_rate=0, created_at=now))
            out.append(t)
        return out


class ScheduleService:
    def __init__(self, classes: ClassRepository, teachers: TeacherRepository, rooms: RoomRepository,
                 courses: CourseRepository, enrollments: EnrollmentRepository):
        self.classes = classes
        self.teachers = teachers
        self.rooms = rooms
        self.courses = courses
        self.enrollments = enrollments

    def _check_refs(self, teacher_id: int | None, room_id: int | None, course_id: int | None = None) -> None:
        if teacher_id is not None and ((t := self.teachers.get(teacher_id)) is None or t.is_archived):
            raise NotFound("ไม่พบครู")
        if room_id is not None and ((r := self.rooms.get(room_id)) is None or r.is_archived):
            raise NotFound("ไม่พบห้อง")
        if course_id is not None and ((c := self.courses.get(course_id)) is None or c.is_archived):
            raise NotFound("ไม่พบคอร์ส")

    def get_class(self, class_id: int) -> SchoolClass:
        c = self.classes.get(class_id)
        if c is None or c.is_archived:
            raise NotFound("ไม่พบคลาส")
        return c

    def list_classes(self, teacher_id: int | None = None) -> list[ClassOut]:
        return self.describe_classes(self.classes.list(teacher_id))

    def describe_classes(self, items: list[SchoolClass]) -> list[ClassOut]:
        courses = self.courses.by_ids({c.course_id for c in items})
        teachers = self.teachers.by_ids({c.teacher_id for c in items})
        rooms = self.rooms.by_ids({c.room_id for c in items if c.room_id})
        pool = self.classes.list()  # overlaps are checked against every timetable slot
        by_day: dict[int, list[SchoolClass]] = defaultdict(list)
        for c in pool:
            by_day[c.weekday].append(c)
        all_courses = self.courses.by_ids({c.course_id for c in pool})
        all_teachers = self.teachers.by_ids({c.teacher_id for c in pool})
        all_rooms = self.rooms.by_ids({c.room_id for c in pool if c.room_id})

        def label(c: SchoolClass) -> str:
            return c.name or all_courses[c.course_id].name

        out = []
        for c in items:
            o = ClassOut.model_validate(c)
            o.course_name = courses[c.course_id].name
            o.teacher_name = teachers[c.teacher_id].name
            o.room_name = rooms[c.room_id].name if c.room_id else None
            o.label = c.name or o.course_name
            for other in by_day[c.weekday]:
                if other.id == c.id or not overlaps(c, other):
                    continue
                when = f"{other.start_time:%H:%M}-{other.end_time:%H:%M}"
                if other.teacher_id == c.teacher_id:
                    o.conflicts.append(f"ครู{all_teachers[c.teacher_id].name}มีสอน “{label(other)}” {when} ซ้อนกัน")
                if c.room_id is not None and other.room_id == c.room_id:
                    o.conflicts.append(f"{all_rooms[c.room_id].name} ถูกใช้โดย “{label(other)}” {when}")
            out.append(o)
        return out

    def create_class(self, data: ClassIn, now: datetime) -> SchoolClass:
        self._check_refs(data.teacher_id, data.room_id, data.course_id)
        _check_times(data.start_time, data.end_time)
        values = data.model_dump()
        values["start_date"] = values["start_date"] or local_date(now)
        if values["end_date"] and values["end_date"] < values["start_date"]:
            raise Invalid("วันสิ้นสุดต้องไม่ก่อนวันเริ่ม")
        return self.classes.save(SchoolClass(**values, created_at=now))

    def update_class(self, class_id: int, data: ClassUpdate) -> SchoolClass:
        c = self.get_class(class_id)
        values = data.model_dump(exclude_unset=True)
        self._check_refs(values.get("teacher_id"), values.get("room_id"))
        for k, v in values.items():
            if v is None and k not in ("room_id", "end_date", "name"):
                continue
            setattr(c, k, v)
        _check_times(c.start_time, c.end_time)
        if c.end_date and c.end_date < c.start_date:
            raise Invalid("วันสิ้นสุดต้องไม่ก่อนวันเริ่ม")
        return self.classes.save(c)

    def remove_class(self, class_id: int) -> RemoveOut:
        c = self.get_class(class_id)
        refs = self.classes.count(Enrollment.class_id, c.id) + self.classes.count(ClassSession.class_id, c.id)
        return remove_or_archive(self.classes, c, refs, "คลาส")
