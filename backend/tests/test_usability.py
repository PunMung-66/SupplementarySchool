"""Usability round: check-in by student code, delete a check-in, search, report tables, theme."""
from fastapi.testclient import TestClient


def test_checkin_by_student_code_and_id(client, clock, make_student):
    s = make_student()
    clock.set(2026, 12, 21, 9, 0)
    r = client.post("/api/scan", json={"student_code": s["student_code"].lower()})
    assert r.status_code == 200 and r.json()["action"] == "check_in", r.text
    clock.set(2026, 12, 21, 11, 0)
    r = client.post("/api/scan", json={"student_id": s["id"]})
    assert r.json()["action"] == "check_out" and r.json()["attendance"]["billable_hours"] == 2
    assert client.post("/api/scan", json={"student_code": "KM-9999"}).status_code == 404
    assert client.post("/api/scan", json={}).status_code == 422
    assert client.post("/api/scan", json={"student_id": s["id"], "qr_token": "x"}).status_code == 422


def test_delete_checkin_gives_quota_back(app, client, clock, make_student, make_course, make_user, sell):
    s = make_student()
    e = sell(s["id"], make_course(amount=10)["id"])
    clock.set(2026, 12, 21, 9, 0)
    rec = client.post("/api/scan", json={"student_id": s["id"]}).json()["attendance"]
    client.patch(f"/api/attendance/{rec['id']}", json={"note": "x"})  # leaves an edit row behind
    assert client.get(f"/api/enrollments/{e['id']}").json()["remaining"] == 9
    make_user("staff1", "staff")
    staff = TestClient(app)
    staff.post("/api/auth/login", json={"username": "staff1", "password": "secret123"})
    assert staff.delete(f"/api/attendance/{rec['id']}").status_code == 204
    assert client.get(f"/api/enrollments/{e['id']}").json()["remaining"] == 10
    assert client.get("/api/attendance", params={"day": "2026-12-21"}).json() == []
    assert client.delete(f"/api/attendance/{rec['id']}").status_code == 404
    ledger = client.get(f"/api/enrollments/{e['id']}/ledger").json()
    assert any("ลบการเช็คชื่อ" in (row["note"] or "") for row in ledger)
    assert client.get(f"/api/enrollments/{e['id']}/coverage").json()["usage"] == []


def test_list_search(client, make_course, teacher):
    make_course(name="คณิต ป.5")
    make_course(name="English Grammar")
    assert [c["name"] for c in client.get("/api/courses", params={"q": "eng"}).json()] == ["English Grammar"]
    teacher("Ben")
    teacher("หมวย")
    assert [t["name"] for t in client.get("/api/teachers", params={"q": "หมว"}).json()] == ["หมวย"]
    assert len(client.get("/api/users", params={"q": "adm"}).json()) == 1


def test_report_tables(client, clock, teacher, make_class, make_course, make_student, sell):
    t = teacher("Ben", pay_type="hour", pay_rate=200)
    c = make_course(name="คณิต", price=3000, amount=10)  # 300 / session
    cls = make_class(t["id"], course_id=c["id"], start="16:00", end="18:00")
    a, b = make_student(nickname="เอญ่า"), make_student(nickname="เหนือ")
    clock.set(2026, 12, 1, 3, 0)
    sell(a["id"], c["id"], class_id=cls["id"])
    sell(b["id"], c["id"], class_id=cls["id"], paid_now=0)
    clock.set(2026, 12, 21, 9, 0)  # Monday 16:00
    for s in (a, b):
        client.post("/api/scan", json={"student_id": s["id"]})
    client.post("/api/attendance", json={"student_id": a["id"], "attend_date": "2026-12-20", "no_package": True,
                                         "check_in_at": "2026-12-20T10:00", "check_out_at": "2026-12-20T11:00", "fee": 250})
    rng = {"start": "2026-12-01", "end": "2026-12-31"}
    rep = client.get("/api/reports/checkins", params=rng).json()
    assert [(r["nickname"], r["kind"], r["amount"], r["pay_state"]) for r in rep["rows"]] == [
        ("เอญ่า", "visit", 250, "paid"), ("เหนือ", "package", 300, "unpaid"), ("เอญ่า", "package", 300, "paid")]
    assert (rep["total"], rep["unpaid_total"]) == (850, 300)
    assert len(client.get("/api/reports/checkins", params={**rng, "q": "เหนือ"}).json()["rows"]) == 1
    by = client.get("/api/reports/by-course", params=rng).json()
    math = next(r for r in by["rows"] if r["course"] == "คณิต")
    assert (math["students"], math["checkins"], math["sessions"], math["hours"]) == (2, 2, 1, 2)
    assert (math["earned"], math["teacher_pay"], math["net"]) == (600, 400, 200)
    assert (by["total"]["earned"], by["total"]["net"], by["total"]["students"]) == (850, 450, 2)
    for path in ("by-course.xlsx", "checkins.xlsx"):
        x = client.get(f"/api/reports/{path}", params=rng)
        assert x.status_code == 200 and x.content[:2] == b"PK"


def test_theme_settings(app, client, make_user):
    assert client.get("/api/settings/theme").json()["mode"] == "light"
    r = client.put("/api/settings/theme", json={"primary": "#E11D48", "mode": "dark"})
    assert r.status_code == 200 and r.json() == {"primary": "#e11d48", "mode": "dark"}
    assert client.put("/api/settings/theme", json={"primary": "red"}).status_code == 422
    make_user("staff1", "staff")
    staff = TestClient(app)
    staff.post("/api/auth/login", json={"username": "staff1", "password": "secret123"})
    assert staff.put("/api/settings/theme", json={"primary": "#000000"}).status_code == 403
    assert TestClient(app).get("/api/settings/theme").json()["primary"] == "#e11d48"


def test_dashboard_day_search(client, clock, make_student):
    a, b = make_student(nickname="เอญ่า"), make_student(nickname="เหนือ")
    clock.set(2026, 12, 21, 9, 0)
    for s in (a, b):
        client.post("/api/scan", json={"student_id": s["id"]})
    day = client.get("/api/dashboard/day", params={"day": "2026-12-21", "q": "เอญ"}).json()
    assert [r["student_nickname"] for r in day["records"]] == ["เอญ่า"]
    assert day["present"] == 2  # counts stay for the whole day
