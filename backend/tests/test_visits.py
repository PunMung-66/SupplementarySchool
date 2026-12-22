"""A course never goes below 0; hours beyond it are charged per visit; per-visit charges are paid later."""


def remaining(client, eid):
    return client.get(f"/api/enrollments/{eid}/ledger").json()[-1]["balance"]


def test_overflow_becomes_per_visit_and_is_recomputed_on_edit(client, clock, make_student, make_course, sell):
    c = make_course(name="คณิต", unit="hour", amount=3, price=3000)
    s = make_student()
    clock.set(2026, 12, 1, 3, 0)
    e = sell(s["id"], c["id"])
    clock.set(2026, 12, 21, 7, 0)  # 14:00 Bangkok, came in "late" scanning (forgot to scan at 16:00)
    client.post("/api/scan", json={"student_id": s["id"]})
    clock.set(2026, 12, 21, 11, 0)  # 18:00 -> 4 h, but only 3 h are left
    rec = client.post("/api/scan", json={"student_id": s["id"]}).json()["attendance"]
    assert (rec["billable_hours"], rec["overflow_hours"], rec["fee"], rec["fee_state"]) == (4, 1, 250, "unpaid")
    assert remaining(client, e["id"]) == 0  # never below 0
    board = client.get("/api/payments/students").json()
    assert [(v["course_name"], v["fee"], v["state"]) for v in board[0]["visits"]] == [("คณิต", 250, "unpaid")]
    # staff fix the check-in time: 2 h fits in the course -> the per-visit part disappears
    fixed = client.patch(f"/api/attendance/{rec['id']}", json={"check_in_at": "2026-12-21T16:00", "reason": "ลืมสแกน"}).json()
    assert (fixed["billable_hours"], fixed["overflow_hours"], fixed["fee"]) == (2, None, None)
    assert remaining(client, e["id"]) == 1
    assert client.get("/api/payments/students").json() == []
    # 5 h of a 3 h course -> 2 h per visit, the course stays at 0
    bigger = client.patch(f"/api/attendance/{rec['id']}", json={"billable_hours": 5}).json()
    assert (bigger["overflow_hours"], bigger["fee"]) == (2, 500) and remaining(client, e["id"]) == 0
    rep = client.get("/api/reports/checkins", params={"start": "2026-12-21", "end": "2026-12-21"}).json()
    assert sorted((r["course_name"], r["amount"]) for r in rep["rows"]) == [("คณิต", 3000), ("คณิต (เกินคอร์ส)", 500)]


def test_session_course_used_up_charges_the_whole_visit(client, clock, make_student, make_course, sell):
    c = make_course(name="ครั้ง", unit="session", amount=1, price=500)
    s = make_student()
    e = sell(s["id"], c["id"])
    clock.set(2026, 12, 21, 12, 0)
    rec = client.post("/api/attendance", json={"student_id": s["id"], "attend_date": "2026-12-20", "enrollment_id": e["id"],
                                               "check_in_at": "2026-12-20T16:00", "check_out_at": "2026-12-20T17:00"}).json()
    assert rec["fee"] is None
    rec2 = client.post("/api/attendance", json={"student_id": s["id"], "attend_date": "2026-12-21", "enrollment_id": e["id"],
                                                "check_in_at": "2026-12-21T16:00", "check_out_at": "2026-12-21T18:00"}).json()
    assert (rec2["overflow_hours"], rec2["fee"]) == (2, 500) and remaining(client, e["id"]) == 0


def test_per_visit_paid_tick_partial_payments_and_untick(client, clock, make_student):
    s = make_student()
    clock.set(2026, 12, 21, 9, 0)
    rec = client.post("/api/attendance", json={"student_id": s["id"], "attend_date": "2026-12-21", "no_package": True,
                                               "check_in_at": "2026-12-21T16:00", "check_out_at": "2026-12-21T18:00"}).json()
    assert (rec["fee"], rec["fee_state"]) == (500, "unpaid")  # 2 h x 250, unpaid by default
    out = client.get("/api/payments/outstanding").json()
    assert out[0]["outstanding"] == 500 and out[0]["visits"][0]["attendance_id"] == rec["id"]
    # part payment, like an installment
    assert client.post(f"/api/attendance/{rec['id']}/payments", json={"amount": 200, "method": "cash"}).status_code == 201
    assert client.post(f"/api/attendance/{rec['id']}/payments", json={"amount": 400}).status_code == 422  # more than owed
    row = client.get("/api/payments/students").json()[0]
    assert (row["paid"], row["outstanding"], row["state"], row["visits"][0]["state"]) == (200, 300, "partial", "partial")
    # tick "paid": the rest is paid now
    d = client.put(f"/api/attendance/{rec['id']}/paid", json={"paid": True}).json()
    assert (d["charge"]["state"], d["charge"]["paid"], len(d["payments"])) == ("paid", 500, 2)
    assert client.get("/api/payments/students").json() == []
    rev = client.get("/api/reports/revenue", params={"start": "2026-12-21", "end": "2026-12-21"}).json()
    assert (rev["fees"], rev["earned"]) == (500, 500)
    # can't delete a check-in that has money on it; untick first
    assert client.delete(f"/api/attendance/{rec['id']}").status_code == 422
    d = client.put(f"/api/attendance/{rec['id']}/paid", json={"paid": False}).json()
    assert d["charge"]["state"] == "unpaid" and d["payments"] == []  # deleted, no history kept
    assert client.delete(f"/api/attendance/{rec['id']}").status_code in (200, 204)


def test_add_payment_must_be_more_than_zero(client, make_student, make_course, sell):
    e = sell(make_student()["id"], make_course(price=1000)["id"], paid_now=0)
    assert client.post(f"/api/enrollments/{e['id']}/payments", json={"amount": 0}).status_code == 422


def test_students_pagination(client, make_student):
    for i in range(25):
        make_student(nickname=f"น้อง{i:02d}")
    p1 = client.get("/api/students/page").json()
    assert (p1["total"], p1["page"], p1["page_size"], len(p1["items"])) == (25, 1, 20, 20)
    p2 = client.get("/api/students/page", params={"page": 2}).json()
    assert len(p2["items"]) == 5 and p2["items"][0]["student_code"] > p1["items"][-1]["student_code"]
    found = client.get("/api/students/page", params={"q": "น้อง24"}).json()  # search covers every page
    assert found["total"] == 1 and found["items"][0]["nickname"] == "น้อง24"


def test_staff_edit_and_delete_payments_without_history(app, client, make_user, make_student, make_course, sell):
    from fastapi.testclient import TestClient
    make_user("staff1", "staff")
    staff = TestClient(app)
    staff.post("/api/auth/login", json={"username": "staff1", "password": "secret123"})
    e = sell(make_student()["id"], make_course(price=1000)["id"], paid_now=0)
    pay = staff.post(f"/api/enrollments/{e['id']}/payments", json={"amount": 300, "method": "cash"}).json()
    r = staff.put(f"/api/payments/{pay['id']}", json={"amount": 400, "method": "transfer", "paid_at": "2026-12-20T10:00", "note": "แก้"})
    assert r.status_code == 200 and (r.json()["amount"], r.json()["method"], r.json()["note"]) == (400, "transfer", "แก้")
    assert staff.put(f"/api/payments/{pay['id']}", json={"amount": 1001}).status_code == 422  # more than the price
    assert staff.put(f"/api/payments/{pay['id']}", json={"amount": 0}).status_code == 422
    cov = client.get(f"/api/enrollments/{e['id']}/coverage").json()
    assert [p["amount"] for p in cov["payments"]] == [400]
    assert staff.delete(f"/api/payments/{pay['id']}").status_code == 204
    assert client.get(f"/api/enrollments/{e['id']}/coverage").json()["payments"] == []
    assert staff.delete(f"/api/payments/{pay['id']}").status_code == 404


def test_first_name_is_optional(client):
    r = client.post("/api/students", json={"nickname": "โอ๊ต"})
    assert r.status_code == 201 and r.json()["first_name"] == ""


def test_remaining_per_student_and_day_revenue(client, clock, make_student, make_course, sell):
    c = make_course(name="คณิต", unit="session", amount=2, price=1000)
    a, b = make_student(nickname="เอ"), make_student(nickname="บี")
    clock.set(2026, 12, 1, 3, 0)
    ea, eb = sell(a["id"], c["id"]), sell(b["id"], c["id"])
    clock.set(2026, 12, 21, 12, 0)
    client.post("/api/attendance", json={"student_id": a["id"], "attend_date": "2026-12-21", "enrollment_id": ea["id"],
                                         "check_in_at": "2026-12-21T16:00", "check_out_at": "2026-12-21T17:00"})
    rows = client.get("/api/enrollments/remaining").json()["items"]
    assert [(r["student_nickname"], r["remaining"]) for r in rows] == [("เอ", 1), ("บี", 2)]  # lowest first
    assert [r["student_nickname"] for r in client.get("/api/enrollments/remaining", params={"q": "บี"}).json()["items"]] == ["บี"]
    day = client.get("/api/dashboard/day-revenue", params={"day": "2026-12-21"}).json()
    assert [(r["nickname"], r["amount"]) for r in day] == [("เอ", 500)]
    assert eb["id"]


def test_end_course_refunds_the_unused_part(client, clock, make_student, make_course, sell):
    c = make_course(name="คณิต", unit="session", amount=10, price=5000)  # 500 a session
    s = make_student()
    clock.set(2026, 12, 1, 3, 0)
    e = sell(s["id"], c["id"])  # paid in full
    clock.set(2026, 12, 21, 12, 0)
    for d in ("2026-12-19", "2026-12-20"):
        client.post("/api/attendance", json={"student_id": s["id"], "attend_date": d, "enrollment_id": e["id"],
                                             "check_in_at": f"{d}T16:00", "check_out_at": f"{d}T17:00"})
    pre = client.get(f"/api/enrollments/{e['id']}/end").json()
    assert (pre["paid"], pre["used_value"], pre["refund"], pre["owed"], pre["remaining"]) == (5000, 1000, 4000, 0, 8)
    done = client.post(f"/api/enrollments/{e['id']}/end", json={}).json()
    assert done["ended"] and done["refund"] == 4000
    pkg = client.get(f"/api/enrollments/{e['id']}").json()
    assert (pkg["status"], pkg["remaining"], pkg["outstanding"], pkg["pay_status"]) == ("ended", 0, 0, "paid")
    assert client.post(f"/api/enrollments/{e['id']}/end", json={}).status_code == 422  # only once
    rev = client.get("/api/reports/revenue", params={"start": "2026-12-01", "end": "2026-12-31"}).json()
    assert rev["refunds"] == -4000 and rev["earned"] == 1000
    # no longer offered at check-in
    rec = client.post("/api/scan", json={"student_id": s["id"]}).json()["attendance"]
    assert rec["enrollment_id"] is None
    assert client.get("/api/enrollments/remaining").json()["items"] == []


def test_end_course_keeps_what_is_owed(client, clock, make_student, make_course, sell):
    c = make_course(name="คณิต", unit="session", amount=10, price=5000)
    s = make_student()
    clock.set(2026, 12, 1, 3, 0)
    e = sell(s["id"], c["id"], paid_now=500)  # paid for 1 session
    clock.set(2026, 12, 21, 12, 0)
    for d in ("2026-12-18", "2026-12-19", "2026-12-20"):
        client.post("/api/attendance", json={"student_id": s["id"], "attend_date": d, "enrollment_id": e["id"],
                                             "check_in_at": f"{d}T16:00", "check_out_at": f"{d}T17:00"})
    done = client.post(f"/api/enrollments/{e['id']}/end", json={}).json()
    assert (done["refund"], done["owed"]) == (0, 1000)
    row = client.get("/api/payments/students").json()[0]
    assert row["outstanding"] == 1000  # the debt stays in Payments
    r0 = client.post(f"/api/enrollments/{e["id"]}/payments", json={"amount": 1500})
    assert r0.status_code == 422
    # can't delete the student while money is owed
    r = client.delete(f"/api/students/{s['id']}")
    assert r.status_code == 422 and "1,000.00" in r.json()["detail"]
    assert client.post(f"/api/enrollments/{e['id']}/payments", json={"amount": 1000}).status_code == 201
    assert client.get("/api/payments/students").json() == []
    # paid up: the student can be deleted; hidden everywhere, records kept for reports
    assert client.delete(f"/api/students/{s['id']}").status_code == 200
    assert client.get("/api/students").json() == [] and client.get("/api/students/page").json()["total"] == 0
    assert client.post("/api/scan", json={"student_id": s["id"]}).status_code in (403, 404, 422)
    rep = client.get("/api/reports/checkins", params={"start": "2026-12-01", "end": "2026-12-31"}).json()
    assert len(rep["rows"]) == 3 and rep["total"] == 1500


def test_month_records_page_and_filters(client, clock, make_student):
    a, b = make_student(nickname="เอ"), make_student(nickname="บี")
    clock.set(2026, 12, 21, 12, 0)
    for i in range(1, 13):
        for s in (a, b):
            d = f"2026-12-{i:02d}"
            client.post("/api/attendance", json={"student_id": s["id"], "attend_date": d, "no_package": True,
                                                 "check_in_at": f"{d}T16:00", "check_out_at": f"{d}T17:00"})
    p1 = client.get("/api/dashboard/records", params={"year": 2026, "month": 12}).json()
    assert (p1["total"], len(p1["items"]), p1["items"][0]["attend_date"]) == (24, 20, "2026-12-12")
    assert {m["attendance_id"] for m in p1["money"]} == {r["id"] for r in p1["items"]}
    assert len(client.get("/api/dashboard/records", params={"year": 2026, "month": 12, "page": 2}).json()["items"]) == 4
    only = client.get("/api/dashboard/records", params={"year": 2026, "month": 12, "q": "บี", "day": "2026-12-05"}).json()
    assert [(r["student_nickname"], r["attend_date"]) for r in only["items"]] == [("บี", "2026-12-05")]
