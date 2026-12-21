"""Phase 4: users admin, revenue report, teacher pay, adjustments, exports, role rules."""
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook


def _login(app, username, password="secret123"):
    c = TestClient(app)
    assert c.post("/api/auth/login", json={"username": username, "password": password}).status_code == 200
    return c


def revenue(client, start, end):
    r = client.get("/api/reports/revenue", params={"start": start, "end": end})
    assert r.status_code == 200, r.text
    return r.json()


def pay(client, year=2026, month=12):
    r = client.get("/api/reports/teacher-pay", params={"year": year, "month": month})
    assert r.status_code == 200, r.text
    return {t["name"]: t for t in r.json()["teachers"]}


# ---------- users ----------
def test_admin_manages_users_and_staff_cannot(app, client, make_user, teacher):
    t = teacher("Ben")
    r = client.post("/api/users", json={"username": "ben", "password": "pass1234", "display_name": "ครูเบน",
                                        "role": "teacher", "teacher_id": t["id"]})
    uid = r.json()["id"]
    assert client.patch(f"/api/users/{uid}", json={"password": "newpass99"}).status_code == 200
    _login(app, "ben", "newpass99")
    assert client.patch(f"/api/users/{uid}", json={"is_active": False}).status_code == 200
    bad = TestClient(app).post("/api/auth/login", json={"username": "ben", "password": "newpass99"})
    assert bad.status_code == 401
    make_user("staff1", "staff")
    sc = _login(app, "staff1")
    assert sc.get("/api/users").status_code == 403
    assert sc.post("/api/users", json={"username": "x", "password": "pass1234", "display_name": "x"}).status_code == 403


def test_last_admin_cannot_be_disabled_or_demoted(client):
    me = client.get("/api/auth/me").json()
    assert client.patch(f"/api/users/{me['id']}", json={"is_active": False}).status_code == 409
    assert client.patch(f"/api/users/{me['id']}", json={"role": "staff"}).status_code == 409
    client.post("/api/users", json={"username": "owner2", "password": "pass1234", "display_name": "O2", "role": "admin"})
    assert client.patch(f"/api/users/{me['id']}", json={"role": "staff"}).status_code == 200


# ---------- revenue ----------
def test_revenue_sales_fees_refunds_and_bangkok_boundaries(client, clock, make_student, make_course, sell, teacher, make_class):
    t = teacher("หมวย")
    math = make_course(name="คณิต", price=3000)
    eng = make_course(name="อังกฤษ", price=2000)
    c = make_class(t["id"], course_id=math["id"])
    s = make_student()
    # 30 Nov 23:30 Bangkok = 30 Nov 16:30 UTC -> November
    clock.set(2026, 11, 30, 16, 30)
    sell(s["id"], eng["id"])
    # 1 Dec 00:30 Bangkok = 30 Nov 17:30 UTC -> December, even though the UTC date is 30 Nov
    clock.set(2026, 11, 30, 17, 30)
    e = sell(s["id"], math["id"], class_id=c["id"], price=2800)
    clock.set(2026, 12, 21, 3, 0)
    # pay-per-visit with a fee, and one without (counted in the to-do list instead)
    client.post("/api/attendance", json={"student_id": s["id"], "attend_date": "2026-12-05", "no_package": True,
                                         "fee": 350, "check_in_at": "2026-12-05T10:00", "check_out_at": "2026-12-05T12:00"})
    client.post("/api/attendance", json={"student_id": s["id"], "attend_date": "2026-12-06", "no_package": True,
                                         "check_in_at": "2026-12-06T10:00", "check_out_at": "2026-12-06T11:00"})
    r = client.post(f"/api/enrollments/{e['id']}/adjust", json={"delta": -2, "kind": "refund", "amount": 560, "note": "ย้ายบ้าน"})
    assert r.status_code == 200, r.text

    nov = revenue(client, "2026-11-01", "2026-11-30")
    assert (nov["payments"], nov["net"]) == (2000, 2000)
    dec = revenue(client, "2026-12-01", "2026-12-31")
    assert (dec["payments"], dec["fees"], dec["refunds"], dec["net"]) == (2800, 350, -560, 2590)
    assert dec["earned"] == 350 and dec["outstanding"] == 0
    assert len(dec["by_day"]) == 31
    day1 = next(d for d in dec["by_day"] if d["key"] == "2026-12-01")
    assert day1["payments"] == 2800
    by_teacher = {g["key"]: g for g in dec["by_teacher"]}
    assert by_teacher["หมวย"]["net"] == 2240 and by_teacher["ไม่ระบุครู"]["fees"] == 350
    by_course = {g["key"]: g["net"] for g in dec["by_course"]}
    assert by_course["คณิต"] == 2240
    one_day = revenue(client, "2026-12-05", "2026-12-05")
    assert one_day["net"] == 350 and one_day["lines"][0]["kind"] == "fee"

    todo = client.get("/api/attendance/missing-fees").json()
    assert [x["attend_date"] for x in todo] == ["2026-12-06"]


def test_refund_amount_only_for_refunds(client, make_student, make_course, sell):
    e = sell(make_student()["id"], make_course()["id"])
    assert client.post(f"/api/enrollments/{e['id']}/adjust", json={"delta": 1, "kind": "adjust", "amount": 100, "note": "x"}).status_code == 422
    # money-only refund (quota unchanged) is allowed
    r = client.post(f"/api/enrollments/{e['id']}/adjust", json={"delta": 0, "kind": "refund", "amount": 100, "note": "ส่วนลดย้อนหลัง"})
    assert r.status_code == 200
    ledger = client.get(f"/api/enrollments/{e['id']}/ledger").json()
    assert ledger[-1]["amount"] == 100


# ---------- teacher pay ----------
def test_pay_hour_vs_session_cancel_and_substitute(client, clock, teacher, make_class, make_course, carded_student, sell):
    hourly = teacher("Ben", pay_type="hour", pay_rate=400)
    per_session = teacher("OTWO", pay_type="session", pay_rate=500)
    course = make_course()
    # Ben: Mondays 16:00-18:00 (2 h). December Mondays up to the 21st: 7, 14, 21
    c = make_class(hourly["id"], weekday=0, start="16:00", end="18:00", course_id=course["id"])
    # OTWO: Wednesdays 10:00-11:30. Wednesdays up to the 21st: 2, 9, 16
    make_class(per_session["id"], weekday=2, start="10:00", end="11:30")
    s, token = carded_student()
    sell(s["id"], course["id"], class_id=c["id"])
    sess = client.get("/api/schedule/sessions", params={"start": "2026-12-01", "end": "2026-12-31"}).json()
    by_date = {x["session_date"]: x for x in sess}
    # 7 Dec cancelled, 14 Dec taught by OTWO as substitute
    client.patch(f"/api/schedule/sessions/{by_date['2026-12-07']['id']}", json={"status": "cancelled"})
    client.patch(f"/api/schedule/sessions/{by_date['2026-12-14']['id']}", json={"teacher_id": per_session["id"]})
    clock.set(2026, 12, 21, 9, 0)  # Monday 16:00 Bangkok
    client.post("/api/scan", json={"qr_token": token})
    # the student also came on 14 Dec (substitute session)
    r = client.post("/api/attendance", json={"student_id": s["id"], "attend_date": "2026-12-14",
                                             "check_in_at": "2026-12-14T16:00", "check_out_at": "2026-12-14T18:00"})
    assert r.status_code == 201, r.text

    p = pay(client)
    ben, otwo = p["Ben"], p["OTWO"]
    assert [ln["date"] for ln in ben["lines"]] == ["2026-12-21"]  # 28th not taught yet, 7th cancelled
    assert ben["lines"][0]["students_present"] == 1
    assert (ben["hours"], ben["total"]) == (2, 800)
    assert sorted(ln["date"] for ln in otwo["lines"]) == ["2026-12-02", "2026-12-09", "2026-12-14", "2026-12-16"]
    # Wednesday class has no students -> listed but not paid; the substitute session is paid per session
    sub = next(ln for ln in otwo["lines"] if ln["date"] == "2026-12-14")
    assert sub["paid"] and sub["hours"] == 2 and sub["amount"] == 500
    empty = [ln for ln in otwo["lines"] if not ln["paid"]]
    assert len(empty) == 3 and all(ln["amount"] == 0 and "ไม่มีนักเรียน" in ln["note"] for ln in empty)
    assert (otwo["sessions"], otwo["total"]) == (1, 500)


def test_session_with_only_absent_students_is_not_paid(client, clock, teacher, make_class, make_course, make_student, sell):
    t = teacher("Ben", pay_type="session", pay_rate=500)
    course = make_course()
    c = make_class(t["id"], course_id=course["id"])
    a, b = make_student(nickname="เอ"), make_student(nickname="บี")
    for st in (a, b):
        sell(st["id"], course["id"], class_id=c["id"])
    sess = client.get("/api/schedule/sessions", params={"start": "2026-12-14", "end": "2026-12-14"}).json()[0]
    clock.set(2026, 12, 21, 3, 0)
    r = client.post(f"/api/schedule/sessions/{sess['id']}/mark", json={"student_id": a["id"], "status": "absent"})
    assert r.status_code == 201, r.text
    assert client.post(f"/api/schedule/sessions/{sess['id']}/mark", json={"student_id": b["id"], "status": "leave"}).status_code == 201
    # marking the same student twice is refused (edit the record instead)
    assert client.post(f"/api/schedule/sessions/{sess['id']}/mark", json={"student_id": a["id"], "status": "leave"}).status_code == 409
    roster = client.get(f"/api/schedule/sessions/{sess['id']}/roster").json()
    assert {x["nickname"]: x["status"] for x in roster["students"]} == {"เอ": "absent", "บี": "leave"}
    line = next(ln for ln in pay(client)["Ben"]["lines"] if ln["date"] == "2026-12-14")
    assert not line["paid"] and line["amount"] == 0 and line["students_present"] == 0


def test_pay_counts_private_lessons_and_month_boundary(client, clock, teacher, make_student):
    t = teacher("โอม", pay_type="hour", pay_rate=300)
    s = make_student()
    for day, cin, cout in (("2026-11-30", "21:00", "23:30"), ("2026-12-01", "09:00", "10:30")):
        r = client.post("/api/attendance", json={
            "student_id": s["id"], "attend_date": day, "no_package": True, "teacher_id": t["id"],
            "check_in_at": f"{day}T{cin}", "check_out_at": f"{day}T{cout}"})
        assert r.status_code == 201, r.text
    assert pay(client, 2026, 11)["โอม"]["total"] == 750  # 2.5 h
    dec = pay(client, 2026, 12)["โอม"]
    assert dec["lines"][0]["kind"] == "private" and dec["total"] == 450  # 1.5 h


def test_teacher_on_attendance_cannot_override_a_session(client, clock, teacher, make_class, make_course, carded_student, sell):
    t1, t2 = teacher("หมวย"), teacher("Ben")
    course = make_course()
    c = make_class(t1["id"], course_id=course["id"])
    s, token = carded_student()
    sell(s["id"], course["id"], class_id=c["id"])
    clock.set(2026, 12, 21, 9, 0)
    a = client.post("/api/scan", json={"qr_token": token}).json()["attendance"]
    r = client.patch(f"/api/attendance/{a['id']}", json={"teacher_id": t2["id"], "reason": "ผิดคน"})
    assert r.status_code == 422


def test_adjustments_are_audited_and_voided_not_deleted(client, teacher):
    t = teacher("Ben", pay_type="session", pay_rate=500)
    r = client.post("/api/reports/teacher-pay/adjustments",
                    json={"teacher_id": t["id"], "year": 2026, "month": 12, "amount": 400, "reason": "โบนัสสอบ"})
    assert r.status_code == 201 and r.json()["created_by_name"]
    bad = client.post("/api/reports/teacher-pay/adjustments",
                      json={"teacher_id": t["id"], "year": 2026, "month": 12, "amount": -100, "reason": " "})
    assert bad.status_code == 422
    client.post("/api/reports/teacher-pay/adjustments",
                json={"teacher_id": t["id"], "year": 2026, "month": 12, "amount": -100, "reason": "มาสาย"})
    assert pay(client)["Ben"]["total"] == 300
    v = client.post(f"/api/reports/teacher-pay/adjustments/{r.json()['id']}/void", json={"reason": "ใส่ผิดเดือน"})
    assert v.status_code == 200 and v.json()["voided_by_name"]
    ben = pay(client)["Ben"]
    assert ben["total"] == -100 and len(ben["adjustments"]) == 2  # voided one is still listed
    assert client.post(f"/api/reports/teacher-pay/adjustments/{r.json()['id']}/void", json={"reason": "x"}).status_code == 422


# ---------- exports & access ----------
def test_excel_exports_open_with_thai(client, clock, teacher, make_class, make_student, make_course, sell):
    t = teacher("หมวย")
    make_class(t["id"])
    sell(make_student()["id"], make_course(name="คณิต ม.2")["id"])
    r = client.get("/api/reports/revenue.xlsx", params={"start": "2026-12-01", "end": "2026-12-31"})
    assert r.status_code == 200 and "spreadsheetml" in r.headers["content-type"]
    wb = load_workbook(BytesIO(r.content))
    assert wb.sheetnames == ["สรุป", "รายวัน", "รายคอร์ส", "รายครู", "ค้างชำระ", "รายการ"]
    assert any(c.value == "คณิต ม.2" for row in wb["รายการ"].iter_rows() for c in row)
    r = client.get("/api/reports/teacher-pay.xlsx", params={"year": 2026, "month": 12})
    wb = load_workbook(BytesIO(r.content))
    assert "หมวย" in wb.sheetnames


@pytest.mark.parametrize("role", ["staff", "teacher"])
def test_money_reports_admin_only(app, make_user, role):
    make_user("u1", role)
    c = _login(app, "u1")
    for url in ("/api/reports/revenue?start=2026-12-01&end=2026-12-31", "/api/reports/teacher-pay?year=2026&month=12",
                "/api/reports/summary?year=2026&month=12", "/api/reports/revenue.xlsx?start=2026-12-01&end=2026-12-01"):
        assert c.get(url).status_code == 403
    assert c.get("/api/attendance/missing-fees").status_code == (200 if role == "staff" else 403)


def test_summary(client, make_student, make_course, sell):
    sell(make_student()["id"], make_course(price=1500)["id"])
    r = client.get("/api/reports/summary", params={"year": 2026, "month": 12}).json()
    assert r["net"] == 1500 and r["teacher_pay"] == 0
