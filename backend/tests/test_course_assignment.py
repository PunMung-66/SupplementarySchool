"""Phase 7: a check-in is recorded first; its course can be chosen now or later.
Quota moves with the assignment through compensating ledger rows."""
from fastapi.testclient import TestClient


def pkg(client, eid):
    return client.get(f"/api/enrollments/{eid}").json()


def patch(client, aid, **body):
    r = client.patch(f"/api/attendance/{aid}", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def setup_two(client, clock, make_student, make_course, sell, teacher):
    ben, muay = teacher("Ben"), teacher("หมวย")
    a = make_course(name="คณิต", unit="hour", amount=10, teacher_id=muay["id"])
    b = make_course(name="อังกฤษ", unit="hour", amount=10, teacher_id=ben["id"])
    s = make_student()
    clock.set(2026, 12, 1, 3, 0)
    ea, eb = sell(s["id"], a["id"]), sell(s["id"], b["id"])
    clock.set(2026, 12, 21, 9, 0)  # 16:00 Bangkok
    return s, ea, eb, ben, muay


def test_unassigned_then_assigned_then_switched(client, clock, make_student, make_course, sell, teacher):
    s, ea, eb, ben, muay = setup_two(client, clock, make_student, make_course, sell, teacher)
    r = client.post("/api/scan", json={"student_id": s["id"]}).json()
    rec = r["attendance"]
    assert rec["unassigned"] and rec["enrollment_id"] is None and "ยังไม่ระบุคอร์ส" in r["warnings"][0]
    assert len(r["options"]) == 2
    clock.advance(hours=2)
    rec = client.post("/api/scan", json={"student_id": s["id"]}).json()["attendance"]  # out: 2 h
    assert rec["billable_hours"] == 2 and pkg(client, ea["id"])["remaining"] == 10  # still nothing deducted
    day = client.get("/api/dashboard/day", params={"day": "2026-12-21"}).json()
    assert day["records"][0]["unassigned"] is True

    rec = patch(client, rec["id"], enrollment_id=ea["id"])  # assigned later on the dashboard
    assert not rec["unassigned"] and rec["teacher_name"] == "หมวย"  # course's teacher filled in
    assert pkg(client, ea["id"])["remaining"] == 8
    assert client.get("/api/attendance/unassigned").json() == []

    rec = patch(client, rec["id"], enrollment_id=eb["id"], teacher_id=ben["id"])  # wrong course: switch
    assert pkg(client, ea["id"])["remaining"] == 10 and pkg(client, eb["id"])["remaining"] == 8
    ledger = client.get(f"/api/enrollments/{ea['id']}/ledger").json()
    assert [row["delta"] for row in ledger] == [10, -2, 2]  # append-only: deducted, then given back


def test_switch_to_pay_per_visit_and_back(client, clock, make_student, make_course, sell, teacher):
    s, ea, eb, ben, muay = setup_two(client, clock, make_student, make_course, sell, teacher)
    rec = client.post("/api/scan", json={"student_id": s["id"], "enrollment_id": ea["id"]}).json()["attendance"]
    clock.advance(hours=1, minutes=30)
    client.post("/api/scan", json={"student_id": s["id"]})
    assert pkg(client, ea["id"])["remaining"] == 8.5
    rec = patch(client, rec["id"], pay_per_visit=True)
    assert rec["enrollment_id"] is None and rec["pay_per_visit"] and rec["fee"] == 375  # 250 x 1.5
    assert pkg(client, ea["id"])["remaining"] == 10
    fees = client.get("/api/reports/checkins", params={"start": "2026-12-01", "end": "2026-12-31"}).json()
    assert [(x["kind"], x["amount"]) for x in fees["rows"]] == [("visit", 375)]
    rec = patch(client, rec["id"], pay_per_visit=False)  # back to "not chosen yet"
    assert rec["unassigned"] and rec["fee"] is None
    rec = patch(client, rec["id"], enrollment_id=eb["id"])
    assert rec["pay_per_visit"] is False and pkg(client, eb["id"])["remaining"] == 8.5
    # visit rate is a setting
    assert client.put("/api/settings/school", json={"visit_rate": 300}).json()["visit_rate"] == 300
    rec = patch(client, rec["id"], pay_per_visit=True)
    assert rec["fee"] == 450


def test_one_package_preselected_none_means_pay_per_visit(client, clock, make_student, make_course, sell):
    one, none = make_student(nickname="หนึ่ง"), make_student(nickname="ไม่มี")
    e = sell(one["id"], make_course()["id"])
    clock.set(2026, 12, 21, 9, 0)
    r1 = client.post("/api/scan", json={"student_id": one["id"]}).json()["attendance"]
    r2 = client.post("/api/scan", json={"student_id": none["id"]}).json()["attendance"]
    assert r1["enrollment_id"] == e["id"] and not r1["unassigned"]
    assert r2["pay_per_visit"] is True and not r2["unassigned"]
    r3 = client.post("/api/scan", json={"student_id": one["id"], "no_package": True})  # duplicate window
    assert r3.json()["action"] == "duplicate" or r3.status_code == 200


def test_delete_assigned_checkin_returns_quota(app, client, clock, make_student, make_course, sell, make_user):
    s = make_student()
    e = sell(s["id"], make_course(amount=10)["id"])
    clock.set(2026, 12, 21, 9, 0)
    rec = client.post("/api/scan", json={"student_id": s["id"]}).json()["attendance"]
    assert pkg(client, e["id"])["remaining"] == 9
    make_user("staff2", "staff")
    staff = TestClient(app)
    staff.post("/api/auth/login", json={"username": "staff2", "password": "secret123"})
    assert staff.delete(f"/api/attendance/{rec['id']}").status_code == 204
    assert pkg(client, e["id"])["remaining"] == 10
    note = client.get(f"/api/enrollments/{e['id']}/ledger").json()[-1]["note"]
    assert note == "ลบการเช็คชื่อวันที่ 21/12/2569"


def test_student_courses_edit_and_remove(client, clock, make_student, make_course, sell, teacher):
    t = teacher("Ben")
    c = make_course(name="คณิต", price=3000)
    s = client.post("/api/students", json={"nickname": "บี", "first_name": "บี",
                                           "packages": [{"course_id": c["id"], "paid_now": 1000}]}).json()
    pk = client.get(f"/api/students/{s['id']}/enrollments").json()
    assert len(pk) == 1 and pk[0]["paid_total"] == 1000 and pk[0]["course_name"] == "คณิต"
    eid = pk[0]["id"]
    assert client.patch(f"/api/enrollments/{eid}", json={"price": 500}).status_code == 422  # below paid
    out = client.patch(f"/api/enrollments/{eid}", json={"price": 2500, "expires_on": "2027-03-31",
                                                         "teacher_id": t["id"]}).json()
    assert (out["price"], out["teacher_name"]) == (2500, "Ben") and out["expires_at"].startswith("2027-03-31T17:00")
    assert client.delete(f"/api/enrollments/{eid}").json()["archived"] is True  # has a payment
    assert client.get(f"/api/students/{s['id']}/enrollments").json()[0]["is_archived"] is True
    clock.set(2026, 12, 21, 9, 0)
    r = client.post("/api/scan", json={"student_id": s["id"]}).json()["attendance"]
    assert r["pay_per_visit"] is True  # archived course is not used
    fresh = sell(s["id"], c["id"], paid_now=0)
    assert client.delete(f"/api/enrollments/{fresh['id']}").json()["deleted"] is True
    bad = client.post("/api/students", json={"nickname": "x", "first_name": "x", "packages": [{"course_id": 999}]})
    assert bad.status_code == 404
    assert [x["nickname"] for x in client.get("/api/students").json()] == ["บี"]  # nothing half-created


def test_dashboard_unassigned_filter(client, clock, make_student, make_course, sell, teacher):
    s, ea, eb, ben, muay = setup_two(client, clock, make_student, make_course, sell, teacher)
    walk_in = make_student(nickname="จร")
    client.post("/api/scan", json={"student_id": s["id"]})
    client.post("/api/scan", json={"student_id": walk_in["id"]})
    get = lambda cid: [r["student_nickname"] for r in client.get(  # noqa: E731
        "/api/dashboard/day", params={"day": "2026-12-21", "course_id": cid}).json()["records"]]
    assert get(-1) == [s["nickname"]] and get(0) == ["จร"]
