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
    assert d["charge"]["state"] == "unpaid" and all(p["voided_at"] for p in d["payments"])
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
