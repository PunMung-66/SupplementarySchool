"""Installments, FIFO coverage of used classes, earned vs cash, profit."""
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.services.money import fifo, summarize


def pkg(client, enrollment_id):
    return client.get(f"/api/enrollments/{enrollment_id}/coverage").json()


def attend(client, student_id, day, enrollment_id, cin="16:00", cout="18:00"):
    r = client.post("/api/attendance", json={"student_id": student_id, "attend_date": day, "enrollment_id": enrollment_id,
                                             "check_in_at": f"{day}T{cin}", "check_out_at": f"{day}T{cout}"})
    assert r.status_code == 201, r.text
    return r.json()


# ---------- pure calculations ----------
def test_summary_statuses_and_rounding():
    s = summarize(Decimal(1000), Decimal(3), Decimal(0), Decimal(0), Decimal(0))
    assert s.status == "unpaid" and s.outstanding == 1000
    s = summarize(Decimal(1000), Decimal(3), Decimal(500), Decimal(0), Decimal(2))
    assert s.status == "partial" and s.paid_units == Decimal(500) / (Decimal(1000) / 3)  # 1.5 units, no early rounding
    assert round(s.uncovered_units, 2) == Decimal("0.50") and round(s.uncovered_value, 2) == Decimal("166.67")
    assert summarize(Decimal(1000), Decimal(3), Decimal(1000), Decimal(0), Decimal(3)).status == "paid"
    free = summarize(Decimal(0), Decimal(5), Decimal(0), Decimal(0), Decimal(5))
    assert free.status == "paid" and free.uncovered_units == 0


def test_fifo_marks_partial_and_carries_over():
    usage = [(1, "d1", Decimal(1)), (2, "d2", Decimal(1)), (3, "d3", Decimal(1))]
    rows = fifo(usage, Decimal("1.5"), Decimal(3000), Decimal(10))  # 300 / unit
    assert [r["state"] for r in rows] == ["paid", "partial", "unpaid"]
    assert rows[1]["covered_units"] == 0.5 and rows[2]["value"] == 300


# ---------- API ----------
def test_installments_cover_sessions_fifo(client, clock, make_student, make_course, sell):
    c = make_course(price=3000, amount=10)  # 300 / session
    s = make_student()
    clock.set(2026, 12, 1, 3, 0)
    e = sell(s["id"], c["id"], paid_now=600, payment_method="cash")
    assert (e["pay_status"], e["paid_total"], e["outstanding"], e["unit_price"]) == ("partial", 600, 2400, 300)
    clock.set(2026, 12, 21, 3, 0)
    for d in ("2026-12-02", "2026-12-03", "2026-12-04"):
        attend(client, s["id"], d, e["id"])
    cov = pkg(client, e["id"])
    assert [u["state"] for u in cov["usage"]] == ["paid", "paid", "unpaid"]
    assert cov["enrollment"]["uncovered_units"] == 1 and cov["enrollment"]["uncovered_value"] == 300
    # 450 more: pays for the 3rd class (300) and half of the next one ("ทบ")
    r = client.post(f"/api/enrollments/{e['id']}/payments", json={"amount": 450, "method": "transfer", "note": "งวด 2"})
    assert r.status_code == 201 and r.json()["received_by_name"]
    cov = pkg(client, e["id"])
    assert [u["state"] for u in cov["usage"]] == ["paid", "paid", "paid"] and cov["prepaid_units"] == 0.5
    attend(client, s["id"], "2026-12-05", e["id"])
    assert pkg(client, e["id"])["usage"][-1]["state"] == "partial"
    # cannot pay more than the price
    assert client.post(f"/api/enrollments/{e['id']}/payments", json={"amount": 2000}).status_code == 422
    client.post(f"/api/enrollments/{e['id']}/payments", json={"amount": 1950})
    assert pkg(client, e["id"])["enrollment"]["pay_status"] == "paid"


def test_hour_unit_price_and_scan_warning(client, clock, carded_student, make_course, sell):
    c = make_course(unit="hour", amount=20, price=5000)  # 250 / hour
    s, token = carded_student()
    e = sell(s["id"], c["id"], paid_now=0)
    assert e["pay_status"] == "unpaid" and e["unit_price"] == 250
    clock.set(2026, 12, 21, 9, 0)
    scan = client.post("/api/scan", json={"qr_token": token}).json()
    assert not any("ยังไม่ได้ชำระ" in w for w in scan["warnings"])  # hours unknown until check-out
    clock.set(2026, 12, 21, 11, 0)
    scan = client.post("/api/scan", json={"qr_token": token}).json()
    assert any("ยังไม่ได้ชำระ" in w for w in scan["warnings"]), scan["warnings"]
    cov = pkg(client, e["id"])
    assert cov["usage"][0]["units"] == 2 and cov["usage"][0]["value"] == 500 and cov["usage"][0]["state"] == "unpaid"


def test_void_payment_owner_only_and_uncovers(app, client, make_user, make_student, make_course, sell):
    e = sell(make_student()["id"], make_course(price=1000)["id"])  # paid in full at sale
    pay_id = pkg(client, e["id"])["payments"][0]["id"]
    make_user("staff1", "staff")
    staff = TestClient(app)
    staff.post("/api/auth/login", json={"username": "staff1", "password": "secret123"})
    assert staff.post(f"/api/payments/{pay_id}/void", json={"reason": "x"}).status_code == 403
    assert staff.post(f"/api/enrollments/{e['id']}/payments", json={"amount": 1}).status_code == 422  # already paid in full
    r = client.post(f"/api/payments/{pay_id}/void", json={"reason": "เช็คเด้ง"})
    assert r.status_code == 200 and r.json()["voided_by_name"]
    cov = pkg(client, e["id"])
    assert cov["enrollment"]["pay_status"] == "unpaid" and len(cov["payments"]) == 1  # kept, marked void
    out = client.get("/api/payments/outstanding").json()
    assert out[0]["outstanding"] == 1000


def test_earned_vs_cash_and_profit(client, clock, teacher, make_class, make_course, carded_student, sell):
    t = teacher("Ben", pay_type="hour", pay_rate=200)
    c = make_course(price=3000, amount=10, teacher_id=t["id"])  # 300 / session, Ben teaches it
    s, token = carded_student()
    clock.set(2026, 11, 20, 3, 0)
    e = sell(s["id"], c["id"])  # cash in November
    clock.set(2026, 12, 21, 9, 0)  # Monday 16:00
    client.post("/api/scan", json={"qr_token": token, "teacher_id": t["id"]})  # staff pick the teacher at check-in
    clock.advance(hours=2)
    client.post("/api/scan", json={"qr_token": token})
    nov = client.get("/api/reports/revenue", params={"start": "2026-11-01", "end": "2026-11-30"}).json()
    dec = client.get("/api/reports/revenue", params={"start": "2026-12-01", "end": "2026-12-31"}).json()
    assert (nov["payments"], nov["earned"]) == (3000, 0)
    assert (dec["payments"], dec["earned"]) == (0, 300)
    # Ben taught the 21 Dec check-in (2 h x 200)
    assert (dec["teacher_pay"], dec["hours"], dec["profit"], dec["profit_per_hour"]) == (400, 2, -100, -50)
    ben = next(g for g in dec["by_teacher"] if g["key"] == "Ben")
    assert (ben["earned"], ben["teacher_pay"]) == (300, 400)
    course = next(g for g in dec["by_course"] if g["key"] == c["name"])
    assert course["hours"] == 2 and course["profit"] == -100
    assert e["pay_status"] == "paid"
    # a monthly bonus counts in profit for a whole-month range, not for a single day
    client.post("/api/reports/teacher-pay/adjustments", json={"teacher_id": t["id"], "year": 2026, "month": 12, "amount": 100, "reason": "โบนัส"})
    dec = client.get("/api/reports/revenue", params={"start": "2026-12-01", "end": "2026-12-31"}).json()
    assert (dec["teacher_pay"], dec["profit"]) == (500, -200)
    day = client.get("/api/reports/revenue", params={"start": "2026-12-21", "end": "2026-12-21"}).json()
    assert (day["teacher_pay"], day["profit"]) == (400, -100)
    assert client.get("/api/reports/summary", params={"year": 2026, "month": 12}).json()["profit"] == -200


@pytest.mark.parametrize("paid_now,status", [(None, "paid"), (0, "unpaid"), (1000, "partial")])
def test_sale_paid_now(client, make_student, make_course, sell, paid_now, status):
    kw = {} if paid_now is None else {"paid_now": paid_now}
    e = sell(make_student()["id"], make_course(price=3000)["id"], **kw)
    assert e["pay_status"] == status


def test_payment_board_owing_paid_and_studied_today(client, clock, make_student, make_course, sell):
    c = make_course(name="คณิต", price=3000)
    full, half, none_ = make_student(nickname="ครบ"), make_student(nickname="ครึ่ง"), make_student(nickname="ยัง")
    clock.set(2026, 12, 1, 3, 0)
    sell(full["id"], c["id"])
    e_half = sell(half["id"], c["id"], paid_now=1500)
    sell(none_["id"], c["id"], paid_now=0)
    clock.set(2026, 12, 21, 9, 0)
    client.post("/api/scan", json={"student_id": none_["id"]})
    rows = client.get("/api/payments/students").json()
    assert [(r["nickname"], r["state"], r["outstanding"], r["studied_today_unpaid"]) for r in rows] == [
        ("ยัง", "unpaid", 3000, True), ("ครึ่ง", "partial", 1500, False)]  # paid in full = not listed
    assert rows[1]["last_paid_at"].startswith("2026-12-01")
    assert {r["nickname"] for r in client.get("/api/payments/students", params={"all": True}).json()} == {"ครบ", "ครึ่ง", "ยัง"}
    assert [r["nickname"] for r in client.get("/api/payments/students", params={"q": "ครึ่ง"}).json()] == ["ครึ่ง"]
    # add a payment dated today -> paid in full -> drops off the default list
    r = client.post(f"/api/enrollments/{e_half['id']}/payments", json={"amount": 1500, "method": "cash", "paid_at": "2026-12-21T16:30"})
    assert r.status_code == 201
    assert [x["nickname"] for x in client.get("/api/payments/students").json()] == ["ยัง"]


def test_switch_course_keeps_old_checkins_and_money(client, clock, make_student, make_course, sell):
    a, b = make_course(name="A", price=1000, amount=10), make_course(name="B", price=2000, amount=10)
    s = make_student()
    clock.set(2026, 12, 1, 3, 0)
    old = sell(s["id"], a["id"], paid_now=0)
    clock.set(2026, 12, 2, 9, 0)
    rec = client.post("/api/scan", json={"student_id": s["id"]}).json()["attendance"]
    # switch: add B, remove A (A has a check-in -> archived, history kept)
    new = sell(s["id"], b["id"])
    assert client.delete(f"/api/enrollments/{old['id']}").json()["archived"] is True
    day = client.get("/api/dashboard/day", params={"day": "2026-12-02"}).json()["records"]
    assert [(r["id"], r["enrollment_id"], r["course_name"]) for r in day] == [(rec["id"], old["id"], "A")]
    rows = client.get("/api/payments/students").json()  # the removed course still owes for the class taken
    # the removed course A still owes for the class taken; B (paid) is listed with it
    assert [(p["course_name"], p["is_archived"]) for p in rows[0]["packages"]] == [("B", False), ("A", True)]
    assert rows[0]["uncovered_value"] == 100
    rev = client.get("/api/reports/revenue", params={"start": "2026-12-01", "end": "2026-12-31"}).json()
    assert rev["earned"] == 100  # earned = what was studied (1 of 10 sessions of A)
    assert new["pay_status"] == "paid"


def test_photo_delete(client, make_student):
    import io
    from PIL import Image
    s = make_student()
    buf = io.BytesIO()
    Image.new("RGB", (40, 40), "red").save(buf, "JPEG")
    assert client.post(f"/api/students/{s['id']}/photo", files={"file": ("p.jpg", buf.getvalue(), "image/jpeg")}).json()["has_photo"]
    out = client.delete(f"/api/students/{s['id']}/photo").json()
    assert out["has_photo"] is False and out["photo_url"] is None
