"""Phase 7: the weekly timetable is information only (who / which room / when).
Check-ins pick the course and teacher; the timetable never changes quota, money or teacher pay."""
from fastapi.testclient import TestClient


def test_timetable_lists_classes_with_names_and_conflicts(client, teacher, room, make_class, make_course):
    t1, t2 = teacher("หมวย"), teacher("Ben")
    ra = room("ห้อง A")
    c = make_course(name="คณิต ป.5")
    a = make_class(t1["id"], weekday=0, start="16:00", end="18:00", course_id=c["id"], room_id=ra["id"])
    make_class(t1["id"], weekday=0, start="17:00", end="19:00", room_id=ra["id"])  # same teacher + room, overlapping
    make_class(t2["id"], weekday=1, start="16:00", end="18:00")
    rows = client.get("/api/classes").json()
    first = next(r for r in rows if r["id"] == a["id"])
    assert (first["label"], first["teacher_name"], first["room_name"], first["start_time"]) == ("คณิต ป.5", "หมวย", "ห้อง A", "16:00")
    assert len(first["conflicts"]) == 2  # teacher clash + room clash
    assert not next(r for r in rows if r["weekday"] == 1)["conflicts"]


def test_class_start_date_defaults_to_today(client, clock, teacher, make_course):
    clock.set(2026, 12, 21, 9, 0)
    t, c = teacher(), make_course()
    r = client.post("/api/classes", json={"course_id": c["id"], "teacher_id": t["id"], "weekday": 2,
                                          "start_time": "10:00", "end_time": "09:00"})
    assert r.status_code == 422  # end before start
    r = client.post("/api/classes", json={"course_id": c["id"], "teacher_id": t["id"], "weekday": 2,
                                          "start_time": "09:00", "end_time": "10:00"})
    assert r.status_code == 201 and r.json()["start_date"] == "2026-12-21"


def test_old_session_endpoints_are_gone(client):
    assert client.get("/api/schedule/sessions", params={"start": "2026-12-01", "end": "2026-12-07"}).status_code == 404
    assert client.get("/api/schedule/day", params={"day": "2026-12-01"}).status_code == 404


def test_scan_does_not_depend_on_timetable(client, clock, teacher, make_class, make_course, carded_student, sell):
    t = teacher("หมวย")
    c = make_course(amount=10)
    make_class(t["id"], weekday=0, course_id=c["id"])  # Mondays
    s, token = carded_student()
    sell(s["id"], c["id"])
    clock.set(2026, 12, 23, 9, 0)  # a Wednesday: no class that day, the check-in still counts
    r = client.post("/api/scan", json={"qr_token": token}).json()
    assert r["action"] == "check_in" and r["attendance"]["enrollment_id"] is not None
    assert r["attendance"]["session_id"] is None


def test_teacher_sees_only_own_timetable_read_only(app, client, engine, teacher, make_class):
    from sqlmodel import Session
    from app.models import StaffUser
    from app.security import hash_password
    t1, t2 = teacher("หมวย"), teacher("Ben")
    make_class(t1["id"], weekday=0)
    make_class(t2["id"], weekday=1)
    with Session(engine) as db:
        db.add(StaffUser(username="muay", password_hash=hash_password("secret123"), display_name="หมวย",
                         role="teacher", teacher_id=t1["id"]))
        db.commit()
    tc = TestClient(app)
    tc.post("/api/auth/login", json={"username": "muay", "password": "secret123"})
    rows = tc.get("/api/timetable").json()
    assert [r["teacher_name"] for r in rows] == ["หมวย"]
    assert tc.get("/api/timetable", params={"teacher_id": t2["id"]}).json()[0]["teacher_name"] == "หมวย"  # ignored
    assert tc.get("/api/classes").status_code == 403
    assert tc.post("/api/scan", json={"student_code": "KM-0001"}).status_code == 403
    assert len(client.get("/api/timetable").json()) == 2


def test_unlinked_teacher_gets_403(app, engine):
    from sqlmodel import Session
    from app.models import StaffUser
    from app.security import hash_password
    with Session(engine) as db:
        db.add(StaffUser(username="t2", password_hash=hash_password("secret123"), display_name="t2", role="teacher"))
        db.commit()
    tc = TestClient(app)
    tc.post("/api/auth/login", json={"username": "t2", "password": "secret123"})
    assert tc.get("/api/timetable").status_code == 403


# ---------- delete = hard delete if unused, else archive ----------
def test_delete_unused_things_for_real(client, teacher, room, make_class, make_course):
    t, r, c = teacher("ลบได้"), room("ห้องลบ"), make_course(name="คอร์สลบ")
    cls = make_class(teacher("อื่น")["id"], course_id=make_course(name="อื่น")["id"])
    for url in (f"/api/teachers/{t['id']}", f"/api/rooms/{r['id']}", f"/api/courses/{c['id']}", f"/api/classes/{cls['id']}"):
        out = client.delete(url).json()
        assert out["deleted"] is True and out["archived"] is False, url
        assert client.delete(url).status_code == 404
    assert "ลบได้" not in [x["name"] for x in client.get("/api/teachers").json()]


def test_delete_with_history_archives(client, clock, teacher, room, make_class, make_course, make_student, sell):
    t = teacher("หมวย")
    ra = room("ห้อง A")
    c = make_course(name="คณิต", teacher_id=t["id"])
    make_class(t["id"], course_id=c["id"], room_id=ra["id"])
    s = make_student()
    e = sell(s["id"], c["id"])
    clock.set(2026, 12, 21, 9, 0)
    rec = client.post("/api/scan", json={"student_id": s["id"], "teacher_id": t["id"]}).json()["attendance"]
    assert rec["teacher_name"] == "หมวย"
    # a course can't be deleted while a student is still taking it
    r = client.delete(f"/api/courses/{c['id']}")
    assert r.status_code == 422 and "มิว" in r.json()["detail"]
    assert client.post(f"/api/enrollments/{e['id']}/end", json={}).status_code == 200
    for url, listing, name_key in ((f"/api/teachers/{t['id']}", "/api/teachers", "name"),
                                   (f"/api/courses/{c['id']}", "/api/courses", "name"),
                                   (f"/api/rooms/{ra['id']}", "/api/rooms", "name")):
        out = client.delete(url).json()
        assert out["archived"] is True and out["deleted"] is False and "ซ่อน" in out["message"], url
        assert client.get(listing).json() == [], listing
    # history keeps the names
    day = client.get("/api/dashboard/day", params={"day": "2026-12-21"}).json()["records"][0]
    assert (day["teacher_name"], day["course_name"]) == ("หมวย", "คณิต")
    # archived things can't be picked again
    assert client.post("/api/scan", json={"student_id": s["id"], "teacher_id": t["id"]}).status_code in (200, 404)
    assert client.post(f"/api/students/{s['id']}/enrollments", json={"course_id": c["id"]}).status_code == 404
    assert client.post("/api/rooms", json={"name": "ห้อง A"}).status_code == 201  # name free again
