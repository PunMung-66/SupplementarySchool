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
    math = make_course(name="คณิต", price=3000, teacher_id=t["id"])  # course's usual teacher
    eng = make_course(name="อังกฤษ", price=2000)
    s = make_student()
    # 30 Nov 23:30 Bangkok = 30 Nov 16:30 UTC -> November
    clock.set(2026, 11, 30, 16, 30)
    sell(s["id"], eng["id"])
    # 1 Dec 00:30 Bangkok = 30 Nov 17:30 UTC -> December, even though the UTC date is 30 Nov
    clock.set(2026, 11, 30, 17, 30)
    e = sell(s["id"], math["id"], price=2800)
    clock.set(2026, 12, 21, 3, 0)
    # pay-per-visit with a fee, and one not checked out yet (no hours -> no fee -> in the to-do list)
    visit = client.post("/api/attendance", json={"student_id": s["id"], "attend_date": "2026-12-05", "no_package": True,
                                         "fee": 350, "check_in_at": "2026-12-05T10:00", "check_out_at": "2026-12-05T12:00"}).json()
    # a per-visit charge is cash only once paid (here: paid on the day)
    assert client.post(f"/api/attendance/{visit['id']}/payments", json={"amount": 350, "paid_at": "2026-12-05T12:00"}).status_code == 201
    client.post("/api/attendance", json={"student_id": s["id"], "attend_date": "2026-12-06", "no_package": True,
                                         "check_in_at": "2026-12-06T10:00"})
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
    assert by_teacher["ไม่ระบุครู"]["net"] == 2590  # course money is not tied to a teacher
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


# ---------- teacher pay (Phase 7: from check-ins) ----------
def test_pay_per_checkin_hour_vs_session_and_substitute(client, clock, teacher, make_course, make_student, sell):
    hourly = teacher("Ben", pay_type="hour", pay_rate=400)
    per_visit = teacher("OTWO", pay_type="session", pay_rate=500)
    course = make_course(teacher_id=hourly["id"])
    a, b = make_student(nickname="เอ"), make_student(nickname="บี")
    for st in (a, b):
        sell(st["id"], course["id"])
    clock.set(2026, 12, 21, 9, 0)  # 16:00 Bangkok
    for st in (a, b):  # a group of two, 2 h; staff pick the teacher at check-in
        client.post("/api/scan", json={"student_id": st["id"], "teacher_id": hourly["id"]})
    clock.advance(hours=2)
    for st in (a, b):
        client.post("/api/scan", json={"student_id": st["id"]})
    # 14 Dec: OTWO taught เอ as a substitute (teacher picked on the check-in)
    r = client.post("/api/attendance", json={"student_id": a["id"], "attend_date": "2026-12-14", "teacher_id": per_visit["id"],
                                             "check_in_at": "2026-12-14T16:00", "check_out_at": "2026-12-14T18:00"})
    assert r.status_code == 201, r.text
    # absent / leave are not taught
    client.post("/api/attendance", json={"student_id": b["id"], "attend_date": "2026-12-14", "status": "absent"})

    p = pay(client)
    ben, otwo = p["Ben"], p["OTWO"]
    assert [(ln["date"], ln["nickname"], ln["hours"]) for ln in ben["lines"]] == [("2026-12-21", "เอ", 2), ("2026-12-21", "บี", 2)]
    assert (ben["checkins"], ben["hours"], ben["total"]) == (2, 4, 1600)  # counted per student: 2 x 2 h x 400
    assert [(ln["date"], ln["amount"]) for ln in otwo["lines"]] == [("2026-12-14", 500)]
    assert (otwo["checkins"], otwo["total"]) == (1, 500)


def test_checkin_not_checked_out_is_listed_but_not_paid(client, clock, teacher, make_student):
    t = teacher("Ben", pay_type="hour", pay_rate=300)
    s = make_student()
    clock.set(2026, 12, 21, 9, 0)
    client.post("/api/scan", json={"student_id": s["id"], "teacher_id": t["id"]})
    line = pay(client)["Ben"]["lines"][0]
    assert not line["paid"] and line["amount"] == 0 and "ยังไม่สแกนออก" in line["note"]


def test_pay_month_boundary(client, clock, teacher, make_student):
    t = teacher("โอม", pay_type="hour", pay_rate=300)
    s = make_student()
    for day, cin, cout in (("2026-11-30", "21:00", "23:30"), ("2026-12-01", "09:00", "10:30")):
        r = client.post("/api/attendance", json={
            "student_id": s["id"], "attend_date": day, "no_package": True, "teacher_id": t["id"],
            "check_in_at": f"{day}T{cin}", "check_out_at": f"{day}T{cout}"})
        assert r.status_code == 201, r.text
    assert pay(client, 2026, 11)["โอม"]["total"] == 750  # 2.5 h
    dec = pay(client, 2026, 12)["โอม"]
    assert dec["lines"][0]["check_in"] == "09:00" and dec["total"] == 450  # 1.5 h


def test_teacher_can_be_changed_on_a_checkin(client, clock, teacher, make_course, make_student, sell):
    t1, t2 = teacher("หมวย"), teacher("Ben")
    course = make_course(teacher_id=t1["id"])
    s = make_student()
    sell(s["id"], course["id"])
    clock.set(2026, 12, 21, 9, 0)
    a = client.post("/api/scan", json={"student_id": s["id"], "teacher_id": t1["id"]}).json()["attendance"]
    assert a["teacher_name"] == "หมวย"
    r = client.patch(f"/api/attendance/{a['id']}", json={"teacher_id": t2["id"]})
    assert r.status_code == 200 and r.json()["teacher_name"] == "Ben"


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


def test_no_teacher_means_the_school_teaches(client, clock, teacher, make_course, make_student, sell):
    t = teacher("Ben", pay_type="hour", pay_rate=400)
    s = make_student()
    sell(s["id"], make_course(teacher_id=t["id"])["id"])  # a course's old usual teacher is not used any more
    clock.set(2026, 12, 21, 9, 0)
    rec = client.post("/api/scan", json={"student_id": s["id"]}).json()["attendance"]
    assert rec["teacher_id"] is None
    clock.advance(hours=2)
    client.post("/api/scan", json={"student_id": s["id"]})
    assert pay(client)["Ben"]["total"] == 0
    rev = client.get("/api/reports/revenue", params={"start": "2026-12-21", "end": "2026-12-21"}).json()
    assert rev["teacher_pay"] == 0 and rev["profit"] == rev["earned"] > 0  # the profit stays with the school
