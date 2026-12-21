"""Teachers, rooms, recurring classes and concrete class sessions.

- A class repeats weekly (weekday 0=Monday) between start_date and end_date.
- `generate(start, end)` creates the missing sessions for that range; it is idempotent
  (unique class_id+session_date). Editing a class later does not touch sessions already
  generated: change those per session (teacher, room, time) or cancel them.
- Overlaps (same teacher or same room at the same time) are reported as warnings, not blocked.
"""

from collections import defaultdict
from datetime import date, datetime, time, timedelta

from ..errors import Conflict, Invalid, NotFound
from ..models import Attendance, AttendanceStatus, ClassSession, Room, SchoolClass, SessionStatus, Teacher
from ..repositories.attendance import AttendanceRepository
from ..repositories.courses import CourseRepository
from ..repositories.enrollments import EnrollmentRepository
from ..repositories.schedule import ClassRepository, RoomRepository, SessionRepository, TeacherRepository
from ..repositories.students import StudentRepository
from ..schemas import (
    ClassIn, ClassOut, ClassUpdate, ExpectedStudent, RoomIn, SessionIn, SessionOut, SessionRosterOut,
    SessionUpdate, TeacherIn, TeacherUpdate,
)
from ..timeutil import local_tz, to_local
from .quota import valid_on

MAX_GENERATE_DAYS = 400
WEEKDAYS_TH = ["จันทร์", "อังคาร", "พุธ", "พฤหัสบดี", "ศุกร์", "เสาร์", "อาทิตย์"]


def _check_times(start: time, end: time) -> None:
    if end <= start:
        raise Invalid("เวลาเลิกต้องหลังเวลาเริ่ม")


def overlaps(a: ClassSession, b: ClassSession) -> bool:
    return a.session_date == b.session_date and a.start_time < b.end_time and b.start_time < a.end_time


class ResourceService:
    """Teachers and rooms."""

    def __init__(self, teachers: TeacherRepository, rooms: RoomRepository):
        self.teachers = teachers
        self.rooms = rooms

    def list_teachers(self, active_only: bool = False) -> list[Teacher]:
        return self.teachers.list(active_only)

    def get_teacher(self, teacher_id: int) -> Teacher:
        t = self.teachers.get(teacher_id)
        if t is None:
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

    def list_rooms(self) -> list[Room]:
        return self.rooms.list()

    def get_room(self, room_id: int) -> Room:
        r = self.rooms.get(room_id)
        if r is None:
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

    def seed_demo_teachers(self, now: datetime) -> list[Teacher]:
        """Optional demo data (not part of migrations)."""
        out = []
        for name in ("หมวย", "Ben", "OTWO", "โอม"):
            t = self.teachers.by_name(name) or self.teachers.save(
                Teacher(name=name, pay_type="hour", pay_rate=0, created_at=now))
            out.append(t)
        return out


class ScheduleService:
    def __init__(self, classes: ClassRepository, sessions: SessionRepository, teachers: TeacherRepository,
                 rooms: RoomRepository, courses: CourseRepository, enrollments: EnrollmentRepository,
                 attendance: AttendanceRepository, students: StudentRepository):
        self.classes = classes
        self.sessions = sessions
        self.teachers = teachers
        self.rooms = rooms
        self.courses = courses
        self.enrollments = enrollments
        self.attendance = attendance
        self.students = students

    # ---------- validation helpers ----------
    def _check_refs(self, teacher_id: int | None, room_id: int | None, course_id: int | None = None) -> None:
        if teacher_id is not None and self.teachers.get(teacher_id) is None:
            raise NotFound("ไม่พบครู")
        if room_id is not None and self.rooms.get(room_id) is None:
            raise NotFound("ไม่พบห้อง")
        if course_id is not None and self.courses.get(course_id) is None:
            raise NotFound("ไม่พบคอร์ส")

    def get_class(self, class_id: int) -> SchoolClass:
        c = self.classes.get(class_id)
        if c is None:
            raise NotFound("ไม่พบคลาส")
        return c

    def get_session(self, session_id: int) -> ClassSession:
        s = self.sessions.get(session_id)
        if s is None:
            raise NotFound("ไม่พบคาบเรียน")
        return s

    # ---------- classes ----------
    def list_classes(self) -> list[ClassOut]:
        return self.describe_classes(self.classes.list())

    def describe_classes(self, items: list[SchoolClass]) -> list[ClassOut]:
        courses = self.courses.by_ids({c.course_id for c in items})
        teachers = self.teachers.by_ids({c.teacher_id for c in items})
        rooms = self.rooms.by_ids({c.room_id for c in items if c.room_id})
        counts: dict[int, int] = defaultdict(int)
        for e in self.enrollments.by_classes({c.id for c in items}):
            counts[e.class_id] += 1
        out = []
        for c in items:
            o = ClassOut.model_validate(c)
            o.course_name = courses[c.course_id].name
            o.teacher_name = teachers[c.teacher_id].name
            o.room_name = rooms[c.room_id].name if c.room_id else None
            o.label = c.name or o.course_name
            o.student_count = counts[c.id]
            out.append(o)
        return out

    def create_class(self, data: ClassIn, now: datetime) -> SchoolClass:
        self._check_refs(data.teacher_id, data.room_id, data.course_id)
        _check_times(data.start_time, data.end_time)
        if data.end_date and data.end_date < data.start_date:
            raise Invalid("วันสิ้นสุดต้องไม่ก่อนวันเริ่ม")
        return self.classes.save(SchoolClass(**data.model_dump(), created_at=now))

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

    def generate(self, start: date, end: date, commit: bool = True) -> int:
        """Create missing sessions for recurring classes in [start, end]. Idempotent."""
        if end < start:
            raise Invalid("ช่วงวันที่ไม่ถูกต้อง")
        if (end - start).days > MAX_GENERATE_DAYS:
            raise Invalid(f"สร้างได้ครั้งละไม่เกิน {MAX_GENERATE_DAYS} วัน")
        classes = self.classes.overlapping_range(start, end)
        existing = self.sessions.existing_keys({c.id for c in classes}, start, end)
        created = 0
        for c in classes:
            d = max(start, c.start_date)
            d += timedelta(days=(c.weekday - d.weekday()) % 7)
            last = min(end, c.end_date) if c.end_date else end
            while d <= last:
                if (c.id, d) not in existing:
                    self.sessions.add(ClassSession(
                        class_id=c.id, teacher_id=c.teacher_id, room_id=c.room_id, session_date=d,
                        start_time=c.start_time, end_time=c.end_time,
                    ))
                    created += 1
                d += timedelta(days=7)
        if commit:
            self.sessions.commit()
        else:
            self.sessions.flush()
        return created

    # ---------- sessions ----------
    def create_session(self, data: SessionIn) -> ClassSession:
        self._check_refs(data.teacher_id, data.room_id)
        _check_times(data.start_time, data.end_time)
        if data.class_id is not None:
            self.get_class(data.class_id)
            if self.sessions.for_class_on(data.class_id, data.session_date):
                raise Conflict("คลาสนี้มีคาบในวันนั้นแล้ว")
        return self.sessions.save(ClassSession(**data.model_dump()))

    def update_session(self, session_id: int, data: SessionUpdate) -> ClassSession:
        s = self.get_session(session_id)
        values = data.model_dump(exclude_unset=True)
        self._check_refs(values.get("teacher_id"), values.get("room_id"))
        for k, v in values.items():
            if v is None and k not in ("room_id", "note", "title"):
                continue
            setattr(s, k, v)
        _check_times(s.start_time, s.end_time)
        if "session_date" in values and s.class_id is not None:
            other = self.sessions.for_class_on(s.class_id, s.session_date)
            if other and other.id != s.id:
                raise Conflict("คลาสนี้มีคาบในวันนั้นแล้ว")
        return self.sessions.save(s)

    def list_sessions(self, start: date, end: date, teacher_id: int | None = None, room_id: int | None = None,
                      student_id: int | None = None) -> list[SessionOut]:
        if end < start or (end - start).days > MAX_GENERATE_DAYS:
            raise Invalid("ช่วงวันที่ไม่ถูกต้อง")
        class_ids = session_ids = None
        if student_id is not None:
            class_ids = {e.class_id for e in self.enrollments.for_student(student_id) if e.class_id}
            session_ids = self.attendance.session_ids_for_student(student_id, start, end)
        items = self.sessions.in_range(start, end, teacher_id, room_id, class_ids, session_ids)
        # conflicts are checked against *all* sessions of those days, not only the filtered ones
        days = {s.session_date for s in items}
        pool = self.sessions.in_range(min(days), max(days)) if days else []
        return self.describe_sessions(items, pool)

    def describe_sessions(self, items: list[ClassSession], pool: list[ClassSession] | None = None) -> list[SessionOut]:
        pool = pool if pool is not None else items
        everything = {s.id: s for s in [*items, *pool]}.values()
        classes = self.classes.by_ids({s.class_id for s in everything if s.class_id})
        courses = self.courses.by_ids({c.course_id for c in classes.values()})
        teachers = self.teachers.by_ids({s.teacher_id for s in everything})
        rooms = self.rooms.by_ids({s.room_id for s in everything if s.room_id})

        def label(s: ClassSession) -> str:
            if s.title:
                return s.title
            c = classes.get(s.class_id)
            return (c.name or courses[c.course_id].name) if c else "คาบพิเศษ"

        by_day: dict[date, list[ClassSession]] = defaultdict(list)
        for s in pool:
            if s.status == SessionStatus.normal.value:
                by_day[s.session_date].append(s)

        out = []
        for s in items:
            o = SessionOut.model_validate(s)
            c = classes.get(s.class_id)
            o.label = label(s)
            o.course_name = courses[c.course_id].name if c else None
            o.teacher_name = teachers[s.teacher_id].name
            o.room_name = rooms[s.room_id].name if s.room_id else None
            if s.status == SessionStatus.normal.value:
                for other in by_day[s.session_date]:
                    if other.id == s.id or not overlaps(s, other):
                        continue
                    when = f"{other.start_time:%H:%M}-{other.end_time:%H:%M}"
                    if other.teacher_id == s.teacher_id:
                        o.conflicts.append(f"ครู{teachers[s.teacher_id].name}มีสอน “{label(other)}” {when} ซ้อนกัน")
                    if s.room_id is not None and other.room_id == s.room_id:
                        o.conflicts.append(f"{rooms[s.room_id].name} ถูกใช้โดย “{label(other)}” {when}")
            out.append(o)
        return out

    def describe_session(self, s: ClassSession) -> SessionOut:
        pool = self.sessions.in_range(s.session_date, s.session_date)
        return self.describe_sessions([s], pool)[0]

    # ---------- attendance linking ----------
    def session_for(self, class_id: int | None, day: date) -> ClassSession | None:
        """The (not cancelled) session of this class on that day, if any."""
        if class_id is None:
            return None
        s = self.sessions.for_class_on(class_id, day)
        if s is None:
            self.generate(day, day, commit=False)  # sessions are generated lazily
            s = self.sessions.for_class_on(class_id, day)
        return s if s and s.status == SessionStatus.normal.value else None

    def link(self, rec: Attendance) -> None:
        """Point attendance.session_id / teacher_id at the student's session for that day (or clear)."""
        enr = self.enrollments.get(rec.enrollment_id) if rec.enrollment_id else None
        s = self.session_for(enr.class_id if enr else None, rec.attend_date)
        if s is not None:
            rec.session_id, rec.teacher_id = s.id, s.teacher_id
        else:
            if rec.session_id is not None:  # teacher came from the old session; a manual teacher is kept
                rec.teacher_id = None
            rec.session_id = None

    def enrollment_for(self, s: ClassSession, student_id: int):
        """The student's package that belongs to this session's class and is valid that day."""
        if s.class_id is None:
            return None
        for e in self.enrollments.by_classes({s.class_id}):
            if e.student_id == student_id and valid_on(e, s.session_date):
                return e
        return None

    # ---------- roster: expected vs scanned ----------
    def roster(self, session_id: int, now: datetime) -> SessionRosterOut:
        s = self.get_session(session_id)
        day_records = self.attendance.on_date(s.session_date)
        by_student: dict[int, list[Attendance]] = defaultdict(list)
        for r in day_records:
            by_student[r.student_id].append(r)
        session_end = datetime.combine(s.session_date, s.end_time, tzinfo=local_tz())
        finished = to_local(now) >= session_end

        rows: list[ExpectedStudent] = []
        seen: set[int] = set()
        expected = [e for e in self.enrollments.by_classes({s.class_id}) if s.class_id] if s.class_id else []
        students = self.students.by_ids({e.student_id for e in expected} | {r.student_id for r in day_records})
        for e in expected:
            st = students.get(e.student_id)
            if st is None or st.status != "active" or e.student_id in seen:
                continue
            if not valid_on(e, s.session_date) or to_local(e.purchased_at).date() > s.session_date:
                continue
            seen.add(st.id)
            rec = next((r for r in by_student[st.id] if r.session_id == s.id or r.enrollment_id == e.id), None)
            rows.append(self._row(st, rec, True, finished))
        for r in day_records:  # walk-ins linked to this session
            if r.session_id == s.id and r.student_id not in seen:
                seen.add(r.student_id)
                rows.append(self._row(students[r.student_id], r, False, finished))
        rows.sort(key=lambda x: (x.status in ("present",), x.nickname))
        return SessionRosterOut(
            session=self.describe_session(s), students=rows,
            expected_count=sum(1 for x in rows if x.expected),
            present_count=sum(1 for x in rows if x.status == "present"),
            missing_count=sum(1 for x in rows if x.status == "missing"),
        )

    @staticmethod
    def _row(student, rec: Attendance | None, expected: bool, finished: bool) -> ExpectedStudent:
        if rec is None:
            status = "missing" if finished else "not_yet"
        else:
            status = rec.status if rec.status in (AttendanceStatus.present.value, "leave", "absent") else "not_yet"
        return ExpectedStudent(
            student_id=student.id, student_code=student.student_code, nickname=student.nickname, expected=expected,
            status=status, attendance_id=rec.id if rec else None,
            check_in_at=rec.check_in_at if rec else None, check_out_at=rec.check_out_at if rec else None,
        )

    def day_rosters(self, day: date, now: datetime, teacher_id: int | None = None) -> list[SessionRosterOut]:
        self.generate(day, day)
        return [self.roster(s.id, now) for s in self.sessions.in_range(day, day, teacher_id)
                if s.status == SessionStatus.normal.value]
