"""Phase 3: teachers, rooms, recurring classes, sessions, timetable and roster."""
import pytest
from fastapi.testclient import TestClient

# 2026-12-21 is a Monday (weekday 0)
MON, TUE = "2026-12-21", "2026-12-22"


@pytest.fixture
def teacher(client):
    def _make(name="หมวย", **kw):
        r = client.post("/api/teachers", json={"name": name, "pay_type": "hour", "pay_rate": 300, **kw})
        assert r.status_code == 201, r.text
        return r.json()
    return _make


@pytest.fixture
def room(client):
    def _make(name="ห้อง A", capacity=8):
        r = client.post("/api/rooms", json={"name": name, "capacity": capacity})
        assert r.status_code == 201, r.text
        return r.json()
    return _make


@pytest.fixture
def make_class(client, make_course):
    def _make(teacher_id, weekday=0, start="16:00", end="18:00", course_id=None, room_id=None,
              start_date="2026-12-01", end_date=None, name=None):
        course_id = course_id or make_course()["id"]
        r = client.post("/api/classes", json={
            "course_id": course_id, "teacher_id": teacher_id, "room_id": room_id, "weekday": weekday,
            "start_time": start, "end_time": end, "start_date": start_date, "end_date": end_date, "name": name,
        })
        assert r.status_code == 201, r.text
        return r.json()
    return _make


def sessions(client, start, end, **params):
    r = client.get("/api/schedule/sessions", params={"start": start, "end": end, **params})
    assert r.status_code == 200, r.text
    return r.json()


# ---------- teachers / rooms ----------
def test_teacher_and_room_crud(client, teacher, room):
    t = teacher(phone="0812345678")
    assert t["pay_rate"] == 300.0 and t["is_active"]
    r = client.patch(f"/api/teachers/{t['id']}", json={"pay_type": "session", "pay_rate": 500, "is_active": False})
    assert r.json()["pay_type"] == "session" and not r.json()["is_active"]
    assert client.get("/api/teachers", params={"active_only": True}).json() == []
    room("ห้อง A")
    assert client.post("/api/rooms", json={"name": "ห้อง A"}).status_code == 409
    assert client.post("/api/teachers", json={"name": "x", "pay_type": "month", "pay_rate": 1}).status_code == 422


def test_seed_demo_teachers_is_idempotent(session):
    from app.repositories.schedule import RoomRepository, TeacherRepository
    from app.services.schedule import ResourceService
    from app.timeutil import utcnow
    svc = ResourceService(TeacherRepository(session), RoomRepository(session))
    svc.seed_demo_teachers(utcnow())
    svc.seed_demo_teachers(utcnow())
    assert sorted(t.name for t in svc.list_teachers()) == sorted(["หมวย", "Ben", "OTWO", "โอม"])


# ---------- classes & generation ----------
def test_class_validation(client, teacher, make_course):
    t, c = teacher(), make_course()
    base = {"course_id": c["id"], "teacher_id": t["id"], "weekday": 0, "start_date": "2026-12-01"}
    assert client.post("/api/classes", json={**base, "start_time": "18:00", "end_time": "16:00"}).status_code == 422
    assert client.post("/api/classes", json={**base, "weekday": 7, "start_time": "16:00", "end_time": "18:00"}).status_code == 422
    assert client.post("/api/classes", json={**base, "teacher_id": 999, "start_time": "16:00", "end_time": "18:00"}).status_code == 404


def test_generate_weekly_sessions_idempotent(client, teacher, make_class):
    t = teacher()
    mon = make_class(t["id"], weekday=0, start_date="2026-12-01", end_date="2026-12-31")
    wed = make_class(t["id"], weekday=2, start="10:00", end="11:00")
    r = client.post("/api/schedule/generate", json={"start": "2026-12-01", "end": "2026-12-31"})
    # Mondays in Dec 2026: 7,14,21,28 ; Wednesdays: 2,9,16,23,30
    assert r.json() == {"created": 9}
    assert client.post("/api/schedule/generate", json={"start": "2026-12-01", "end": "2026-12-31"}).json() == {"created": 0}
    # end_date respected for the Monday class
    jan = sessions(client, "2027-01-01", "2027-01-31")
    assert {s["class_id"] for s in jan} == {wed["id"]}
    dec = sessions(client, "2026-12-01", "2026-12-31")
    assert [s["session_date"] for s in dec if s["class_id"] == mon["id"]] == ["2026-12-07", "2026-12-14", "2026-12-21", "2026-12-28"]
    assert dec[0]["start_time"] == "10:00" and dec[0]["teacher_name"] == "หมวย"


def test_class_start_date_respected(client, teacher, make_class):
    t = teacher()
    make_class(t["id"], weekday=0, start_date="2026-12-15")
    dates = [s["session_date"] for s in sessions(client, "2026-12-01", "2026-12-31")]
    assert dates == ["2026-12-21", "2026-12-28"]


def test_editing_class_does_not_change_existing_sessions(client, teacher, make_class):
    t1, t2 = teacher("หมวย"), teacher("Ben")
    c = make_class(t1["id"], weekday=0)
    sessions(client, MON, MON)
    client.patch(f"/api/classes/{c['id']}", json={"teacher_id": t2["id"]})
    assert sessions(client, MON, MON)[0]["teacher_id"] == t1["id"]
    assert sessions(client, "2026-12-28", "2026-12-28")[0]["teacher_id"] == t2["id"]


# ---------- per-session changes & conflicts ----------
def test_cancel_and_change_teacher(client, teacher, make_class):
    t1, t2 = teacher("หมวย"), teacher("โอม")
    make_class(t1["id"])
    s = sessions(client, MON, MON)[0]
    r = client.patch(f"/api/schedule/sessions/{s['id']}", json={"teacher_id": t2["id"], "note": "ครูหมวยลา"})
    assert r.json()["teacher_name"] == "โอม"
    r = client.patch(f"/api/schedule/sessions/{s['id']}", json={"status": "cancelled"})
    assert r.json()["status"] == "cancelled"
    assert client.post("/api/schedule/generate", json={"start": MON, "end": MON}).json()["created"] == 0  # not recreated


def test_conflict_warnings_teacher_and_room(client, teacher, room, make_class):
    t1, t2 = teacher("หมวย"), teacher("Ben")
    a = room("ห้อง A")
    make_class(t1["id"], start="16:00", end="18:00", room_id=a["id"], name="คณิต")
    make_class(t1["id"], start="17:00", end="19:00", name="อังกฤษ")           # same teacher overlaps
    make_class(t2["id"], start="17:30", end="18:30", room_id=a["id"], name="ไทย")  # same room overlaps
    make_class(t2["id"], start="18:00", end="19:00", name="วิทย์")             # touches 18:00 only -> fine for room
    by_label = {s["label"]: s for s in sessions(client, MON, MON)}
    assert any("ครูหมวย" in c and "อังกฤษ" in c for c in by_label["คณิต"]["conflicts"])
    assert any(c.startswith("ห้อง A ถูกใช้") and "ไทย" in c for c in by_label["คณิต"]["conflicts"])
    assert by_label["วิทย์"]["conflicts"] == [] or all("ไทย" in c for c in by_label["วิทย์"]["conflicts"])
    # cancelling removes the warning
    client.patch(f"/api/schedule/sessions/{by_label['อังกฤษ']['id']}", json={"status": "cancelled"})
    client.patch(f"/api/schedule/sessions/{by_label['ไทย']['id']}", json={"status": "cancelled"})
    by_label = {s["label"]: s for s in sessions(client, MON, MON)}
    assert by_label["คณิต"]["conflicts"] == []


def test_one_off_session_without_class(client, teacher):
    t = teacher()
    r = client.post("/api/schedule/sessions", json={
        "teacher_id": t["id"], "session_date": TUE, "start_time": "09:00", "end_time": "10:30", "title": "ติวพิเศษ"})
    assert r.status_code == 201 and r.json()["class_id"] is None and r.json()["label"] == "ติวพิเศษ"
    assert [s["label"] for s in sessions(client, TUE, TUE)] == ["ติวพิเศษ"]


def test_filters_teacher_room_student(client, teacher, room, make_class, make_student, make_course, sell):
    t1, t2 = teacher("หมวย"), teacher("Ben")
    a = room("ห้อง A")
    course = make_course()
    c1 = make_class(t1["id"], room_id=a["id"], course_id=course["id"], name="คณิต")
    make_class(t2["id"], start="10:00", end="11:00", name="อังกฤษ")
    s = make_student()
    sell(s["id"], course["id"], class_id=c1["id"])
    assert [x["label"] for x in sessions(client, MON, MON, teacher_id=t2["id"])] == ["อังกฤษ"]
    assert [x["label"] for x in sessions(client, MON, MON, room_id=a["id"])] == ["คณิต"]
    assert [x["label"] for x in sessions(client, MON, MON, student_id=s["id"])] == ["คณิต"]


# ---------- attendance linking ----------
def test_scan_links_session_of_enrolled_class(client, clock, teacher, make_class, carded_student, make_course, sell):
    t = teacher()
    course = make_course()
    c = make_class(t["id"], course_id=course["id"], start="16:00", end="18:00")
    s, token = carded_student()
    e = sell(s["id"], course["id"], class_id=c["id"])
    assert e["class_id"] == c["id"] and e["class_label"]
    clock.set(2026, 12, 21, 8, 50)  # 15:50 BKK Monday
    a = client.post("/api/scan", json={"qr_token": token}).json()["attendance"]
    sess = sessions(client, MON, MON)[0]
    from app.models import Attendance  # noqa
    rec = client.get("/api/attendance", params={"day": MON}).json()[0]
    assert rec["id"] == a["id"]
    detail = client.get(f"/api/schedule/sessions/{sess['id']}/roster").json()
    assert detail["students"][0]["status"] == "present" and detail["present_count"] == 1


def test_scan_without_matching_session_leaves_null(client, clock, teacher, make_class, carded_student, make_course, sell, session):
    from app.models import Attendance
    t = teacher()
    course = make_course()
    c = make_class(t["id"], course_id=course["id"], weekday=2)  # Wednesdays only
    s, token = carded_student()
    sell(s["id"], course["id"], class_id=c["id"])
    clock.set(2026, 12, 21, 9, 0)  # Monday
    a = client.post("/api/scan", json={"qr_token": token}).json()["attendance"]
    rec = session.get(Attendance, a["id"])
    assert rec.session_id is None and rec.teacher_id is None


def test_scan_sets_session_and_teacher_ids(client, clock, teacher, make_class, carded_student, make_course, sell, session):
    from app.models import Attendance
    t = teacher()
    course = make_course()
    c = make_class(t["id"], course_id=course["id"])
    s, token = carded_student()
    sell(s["id"], course["id"], class_id=c["id"])
    clock.set(2026, 12, 21, 9, 0)
    a = client.post("/api/scan", json={"qr_token": token}).json()["attendance"]
    rec = session.get(Attendance, a["id"])
    sess = sessions(client, MON, MON)[0]
    assert rec.session_id == sess["id"] and rec.teacher_id == t["id"]


def test_scan_prefers_package_with_class_today(client, clock, teacher, make_class, carded_student, make_course, sell):
    t = teacher()
    clock.set(2026, 12, 1, 3, 0)
    pooled = sell_course = None
    s, token = carded_student()
    pooled = sell(s["id"], make_course(name="แพ็กรวม", valid_days=30)["id"])  # expires sooner, no class
    math = make_course(name="คณิต")
    c = make_class(t["id"], course_id=math["id"], start="16:00", end="18:00")
    sell_course = sell(s["id"], math["id"], class_id=c["id"])
    clock.set(2026, 12, 21, 8, 55)  # 15:55 BKK Monday, class at 16:00
    a = client.post("/api/scan", json={"qr_token": token}).json()["attendance"]
    assert a["enrollment_id"] == sell_course["id"] != pooled["id"]


def test_cancelled_session_not_linked(client, clock, teacher, make_class, carded_student, make_course, sell, session):
    from app.models import Attendance
    t = teacher()
    course = make_course()
    c = make_class(t["id"], course_id=course["id"])
    s, token = carded_student()
    sell(s["id"], course["id"], class_id=c["id"])
    sess = sessions(client, MON, MON)[0]
    client.patch(f"/api/schedule/sessions/{sess['id']}", json={"status": "cancelled"})
    clock.set(2026, 12, 21, 9, 0)
    a = client.post("/api/scan", json={"qr_token": token}).json()["attendance"]
    assert session.get(Attendance, a["id"]).session_id is None


# ---------- roster: expected vs scanned ----------
def test_day_roster_expected_vs_scanned(client, clock, teacher, make_class, carded_student, make_student, make_course, sell):
    t = teacher()
    course = make_course()
    c = make_class(t["id"], course_id=course["id"], start="16:00", end="18:00")
    a, token_a = carded_student(nickname="เอ")
    b = make_student(nickname="บี")
    d = make_student(nickname="ดี")
    for st in (a, b, d):
        sell(st["id"], course["id"], class_id=c["id"])
    client.post("/api/attendance", json={"student_id": d["id"], "attend_date": MON, "status": "leave"})
    clock.set(2026, 12, 21, 9, 5)  # 16:05 BKK
    client.post("/api/scan", json={"qr_token": token_a})
    day = client.get("/api/schedule/day", params={"day": MON}).json()
    assert len(day) == 1
    st = {x["nickname"]: x["status"] for x in day[0]["students"]}
    assert st == {"เอ": "present", "บี": "not_yet", "ดี": "leave"}
    clock.set(2026, 12, 21, 11, 30)  # 18:30 BKK, class over
    day = client.get("/api/schedule/day", params={"day": MON}).json()
    st = {x["nickname"]: x["status"] for x in day[0]["students"]}
    assert st["บี"] == "missing" and day[0]["missing_count"] == 1 and day[0]["expected_count"] == 3


def test_roster_excludes_expired_package(client, clock, teacher, make_class, make_student, make_course, sell):
    t = teacher()
    course = make_course(valid_days=10)
    c = make_class(t["id"], course_id=course["id"])
    s = make_student()
    clock.set(2026, 11, 1, 3, 0)
    sell(s["id"], course["id"], class_id=c["id"])
    clock.set(2026, 12, 21, 3, 0)
    day = client.get("/api/schedule/day", params={"day": MON}).json()
    assert day[0]["students"] == []


def test_assign_class_to_existing_package(client, teacher, make_class, make_student, make_course, sell):
    t = teacher()
    course = make_course()
    c = make_class(t["id"], course_id=course["id"])
    e = sell(make_student()["id"], course["id"])
    r = client.patch(f"/api/enrollments/{e['id']}", json={"class_id": c["id"]})
    assert r.json()["class_id"] == c["id"]
    assert client.get("/api/classes").json()[0]["student_count"] == 1
    assert client.patch(f"/api/enrollments/{e['id']}", json={"class_id": 999}).status_code == 404


# ---------- teacher role ----------
def _login(app, username, password="secret123"):
    c = TestClient(app)
    assert c.post("/api/auth/login", json={"username": username, "password": password}).status_code == 200
    return c


def test_teacher_sees_only_own_timetable_read_only(app, client, teacher, make_class):
    t1, t2 = teacher("หมวย"), teacher("Ben")
    make_class(t1["id"], name="คณิต")
    make_class(t2["id"], start="10:00", end="11:00", name="อังกฤษ")
    r = client.post("/api/users", json={"username": "muay", "password": "pass1234", "display_name": "ครูหมวย",
                                        "role": "teacher", "teacher_id": t1["id"]})
    assert r.status_code == 201 and r.json()["teacher_id"] == t1["id"]
    tc = _login(app, "muay", "pass1234")
    got = tc.get("/api/schedule/sessions", params={"start": MON, "end": MON, "teacher_id": t2["id"]}).json()
    assert [s["label"] for s in got] == ["คณิต"]  # filter forced to own teacher
    # read-only: no writes, no other data
    assert tc.post("/api/classes", json={}).status_code == 403
    assert tc.patch(f"/api/schedule/sessions/{got[0]['id']}", json={"status": "cancelled"}).status_code == 403
    assert tc.get("/api/students").status_code == 403
    assert tc.get("/api/schedule/day", params={"day": MON}).status_code == 403
    assert tc.post("/api/scan", json={"qr_token": "x"}).status_code == 403


def test_teacher_account_requires_teacher_link(client):
    r = client.post("/api/users", json={"username": "t", "password": "pass1234", "display_name": "T", "role": "teacher"})
    assert r.status_code == 422


def test_unlinked_teacher_gets_403(app, make_user):
    make_user("lonely", "teacher")
    tc = _login(app, "lonely")
    assert tc.get("/api/schedule/sessions", params={"start": MON, "end": MON}).status_code == 403


def test_teacher_can_read_own_profile(app, client, teacher):
    t = teacher()
    client.post("/api/users", json={"username": "ben", "password": "pass1234", "display_name": "Ben",
                                    "role": "teacher", "teacher_id": t["id"]})
    tc = _login(app, "ben", "pass1234")
    me = tc.get("/api/auth/me").json()
    assert me["role"] == "teacher" and me["teacher_id"] == t["id"]
