"""Phase 2: courses, packages (enrollments) and the quota ledger."""


def scan(client, token, **extra):
    r = client.post("/api/scan", json={"qr_token": token, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def pkg(client, eid):
    return client.get(f"/api/enrollments/{eid}").json()


def ledger(client, eid):
    return client.get(f"/api/enrollments/{eid}/ledger").json()


def manual(client, **body):
    return client.post("/api/attendance", json=body)


def edit(client, aid, **body):
    return client.patch(f"/api/attendance/{aid}", json={"reason": "แก้ไขทดสอบ", **body})


# ---------- courses ----------
def test_course_crud_and_validation(client, make_course):
    c = make_course(subject="คณิต", level="ม.1", valid_days=60)
    assert c["quota_unit"] == "session" and c["price"] == 3000.0
    r = client.patch(f"/api/courses/{c['id']}", json={"price": 3500, "is_active": False})
    assert r.json()["price"] == 3500.0 and not r.json()["is_active"]
    assert [x["id"] for x in client.get("/api/courses", params={"active_only": True}).json()] == []
    bad = client.post("/api/courses", json={"name": "x", "price": 1, "quota_unit": "hour", "quota_amount": 5, "absent_deducts": True})
    assert bad.status_code == 422
    assert client.post("/api/courses", json={"name": "x", "price": 1, "quota_unit": "day", "quota_amount": 5}).status_code == 422
    assert client.post("/api/courses", json={"name": "x", "price": 1, "quota_unit": "hour", "quota_amount": 0}).status_code == 422


def test_cannot_sell_inactive_course(client, make_student, make_course):
    s, c = make_student(), make_course()
    client.patch(f"/api/courses/{c['id']}", json={"is_active": False})
    assert client.post(f"/api/students/{s['id']}/enrollments", json={"course_id": c["id"]}).status_code == 422


# ---------- selling ----------
def test_sell_package_writes_purchase_row(client, clock, make_student, make_course, sell):
    s, c = make_student(), make_course(valid_days=30)
    clock.set(2026, 12, 1, 3, 0)  # 1 Dec 10:00 BKK
    e = sell(s["id"], c["id"])
    assert e["remaining"] == 10 and e["used"] == 0 and e["status"] == "active"
    assert e["price"] == 3000.0 and e["course_name"] == c["name"]
    # valid through 30 Dec (Bangkok) -> expires at 31 Dec 00:00 BKK = 30 Dec 17:00 UTC
    assert e["expires_at"] == "2026-12-30T17:00:00Z"
    rows = ledger(client, e["id"])
    assert [(r["reason"], r["delta"], r["balance"]) for r in rows] == [("purchase", 10.0, 10.0)]


def test_sell_with_custom_price_and_quota(client, make_student, make_course, sell):
    s, c = make_student(), make_course()
    e = sell(s["id"], c["id"], price=2500, quota_total=12, note="โปรเปิดเทอม")
    assert e["price"] == 2500.0 and e["quota_total"] == 12.0 and e["remaining"] == 12.0


# ---------- deduction per unit ----------
def test_session_unit_deducts_one_on_check_in(client, clock, carded_student, make_course, sell):
    s, token = carded_student()
    e = sell(s["id"], make_course(amount=10)["id"])
    clock.set(2026, 12, 21, 9, 0)
    r = scan(client, token)
    assert r["action"] == "check_in"
    assert r["attendance"]["enrollment_id"] == e["id"]
    assert r["quota"]["remaining"] == 9 and r["warnings"] == []
    clock.advance(hours=2)
    r = scan(client, token)
    assert r["action"] == "check_out" and r["quota"]["remaining"] == 9  # not deducted twice
    assert [x["delta"] for x in ledger(client, e["id"])] == [10.0, -1.0]


def test_hour_unit_deducts_billable_hours_on_check_out(client, clock, carded_student, make_course, sell):
    s, token = carded_student()
    e = sell(s["id"], make_course(name="อังกฤษ 20 ชม.", unit="hour", amount=20)["id"])
    clock.set(2026, 12, 21, 9, 0)
    assert scan(client, token)["quota"]["remaining"] == 20  # hours unknown yet
    clock.advance(hours=1, minutes=40)
    r = scan(client, token)
    assert r["attendance"]["billable_hours"] == 1.5
    assert r["quota"]["remaining"] == 18.5 and r["quota"]["used"] == 1.5


def test_manual_present_deducts(client, make_student, make_course, sell):
    s = make_student()
    e = sell(s["id"], make_course(unit="hour", amount=10)["id"])
    r = manual(client, student_id=s["id"], attend_date="2026-12-20", status="present",
               check_in_at="2026-12-20T16:00:00", check_out_at="2026-12-20T18:00:00")
    assert r.status_code == 201 and r.json()["enrollment_id"] == e["id"]
    assert r.json()["quota_remaining"] == 8 and r.json()["course_name"]
    assert pkg(client, e["id"])["remaining"] == 8


# ---------- compensating edits ----------
def test_edit_hours_writes_compensating_row(client, clock, carded_student, make_course, sell):
    s, token = carded_student()
    e = sell(s["id"], make_course(unit="hour", amount=10)["id"])
    clock.set(2026, 12, 21, 9, 0)
    scan(client, token)
    clock.advance(hours=2)
    a = scan(client, token)["attendance"]
    assert pkg(client, e["id"])["remaining"] == 8
    assert edit(client, a["id"], billable_hours=1.5).status_code == 200
    assert pkg(client, e["id"])["remaining"] == 8.5
    rows = ledger(client, e["id"])
    assert [(r["reason"], r["delta"]) for r in rows] == [("purchase", 10.0), ("attend", -2.0), ("attend", 0.5)]
    assert rows[-1]["attendance_id"] == a["id"] and "แก้ไข" in rows[-1]["note"]
    assert [r["balance"] for r in rows] == [10.0, 8.0, 8.5]


def test_edit_status_to_leave_refunds_and_back(client, make_student, make_course, sell):
    s = make_student()
    e = sell(s["id"], make_course()["id"])
    a = manual(client, student_id=s["id"], attend_date="2026-12-20", status="present", check_in_at="2026-12-20T16:00:00").json()
    assert pkg(client, e["id"])["remaining"] == 9
    edit(client, a["id"], status="leave", check_out_at="2026-12-20T18:00:00")
    assert pkg(client, e["id"])["remaining"] == 10
    edit(client, a["id"], status="present", check_in_at="2026-12-20T16:00:00")
    assert pkg(client, e["id"])["remaining"] == 9
    assert len(ledger(client, e["id"])) == 4  # purchase, -1, +1, -1: rows are never deleted


def test_change_package_moves_deduction(client, make_student, make_course, sell):
    s = make_student()
    e1 = sell(s["id"], make_course(name="A")["id"])
    e2 = sell(s["id"], make_course(name="B")["id"])
    a = manual(client, student_id=s["id"], attend_date="2026-12-20", status="present",
               check_in_at="2026-12-20T16:00:00", enrollment_id=e1["id"]).json()
    assert (pkg(client, e1["id"])["remaining"], pkg(client, e2["id"])["remaining"]) == (9, 10)
    assert edit(client, a["id"], enrollment_id=e2["id"]).status_code == 200
    assert (pkg(client, e1["id"])["remaining"], pkg(client, e2["id"])["remaining"]) == (10, 9)
    edits = client.get(f"/api/attendance/{a['id']}/edits").json()
    assert edits[-1]["field"] == "enrollment_id"


def test_cannot_link_other_students_package(client, make_student, make_course, sell):
    a, b = make_student(nickname="a"), make_student(nickname="b")
    e = sell(b["id"], make_course()["id"])
    r = manual(client, student_id=a["id"], attend_date="2026-12-20", status="absent", enrollment_id=e["id"])
    assert r.status_code == 422


# ---------- leave / absent / makeup ----------
def test_leave_no_deduction_absent_depends_on_course(client, make_student, make_course, sell):
    s1, s2 = make_student(nickname="a"), make_student(nickname="b")
    strict = sell(s1["id"], make_course(name="ขาดหัก", absent_deducts=True)["id"])
    lenient = sell(s2["id"], make_course(name="ขาดไม่หัก")["id"])
    manual(client, student_id=s1["id"], attend_date="2026-12-19", status="leave",
           check_in_at="2026-12-19T16:00:00", check_out_at="2026-12-19T17:00:00")
    manual(client, student_id=s1["id"], attend_date="2026-12-20", status="absent")
    manual(client, student_id=s2["id"], attend_date="2026-12-20", status="absent")
    assert pkg(client, strict["id"])["remaining"] == 9
    assert pkg(client, lenient["id"])["remaining"] == 10


def test_makeup_class(client, make_student, make_course, sell):
    s = make_student()
    e = sell(s["id"], make_course()["id"])
    leave = manual(client, student_id=s["id"], attend_date="2026-12-15", status="leave",
                   check_in_at="2026-12-15T16:00:00", check_out_at="2026-12-15T17:00:00").json()
    assert leave["enrollment_id"] == e["id"] and pkg(client, e["id"])["remaining"] == 10
    cands = client.get(f"/api/students/{s['id']}/makeup-candidates").json()
    assert [c["id"] for c in cands] == [leave["id"]]
    mk = manual(client, student_id=s["id"], attend_date="2026-12-20", status="present",
                check_in_at="2026-12-20T10:00:00", makeup_for_id=leave["id"])
    assert mk.status_code == 201, mk.text
    assert mk.json()["makeup_for_id"] == leave["id"] and mk.json()["enrollment_id"] == e["id"]
    assert pkg(client, e["id"])["remaining"] == 9  # makeup deducts normally
    assert client.get(f"/api/students/{s['id']}/makeup-candidates").json() == []
    again = manual(client, student_id=s["id"], attend_date="2026-12-21", status="present",
                   check_in_at="2026-12-21T10:00:00", makeup_for_id=leave["id"])
    assert again.status_code == 409


def test_makeup_must_reference_leave(client, make_student):
    s = make_student()
    absent = manual(client, student_id=s["id"], attend_date="2026-12-15", status="absent").json()
    r = manual(client, student_id=s["id"], attend_date="2026-12-20", status="present",
               check_in_at="2026-12-20T10:00:00", makeup_for_id=absent["id"])
    assert r.status_code == 422


# ---------- expiry / status ----------
def test_expired_package_not_used_and_status(client, clock, carded_student, make_course, sell):
    s, token = carded_student()
    clock.set(2026, 11, 1, 3, 0)
    e = sell(s["id"], make_course(valid_days=30)["id"])
    assert pkg(client, e["id"])["status"] == "active"
    clock.set(2026, 12, 21, 9, 0)
    assert pkg(client, e["id"])["status"] == "expired"
    r = scan(client, token)
    assert r["attendance"]["enrollment_id"] is None and r["quota"] is None
    assert r["attendance"]["pay_per_visit"] is True and r["warnings"] == ["จ่ายรายครั้ง (ไม่ตัดแพ็กเกจ)"]
    assert pkg(client, e["id"])["remaining"] == 10


def test_last_valid_day_still_usable(client, clock, carded_student, make_course, sell):
    s, token = carded_student()
    clock.set(2026, 12, 1, 3, 0)
    e = sell(s["id"], make_course(valid_days=30)["id"])
    clock.set(2026, 12, 30, 12, 0)  # 30 Dec 19:00 BKK = last valid day
    assert scan(client, token)["attendance"]["enrollment_id"] == e["id"]


def test_low_and_used_up_warnings(client, clock, carded_student, make_course, sell):
    s, token = carded_student()
    e = sell(s["id"], make_course(amount=3)["id"])
    for day in (18, 19):
        manual(client, student_id=s["id"], attend_date=f"2026-12-{day}", status="present", check_in_at=f"2026-12-{day}T16:00:00")
    clock.set(2026, 12, 21, 9, 0)
    r = scan(client, token)  # 3rd session -> 0 left
    assert r["quota"]["remaining"] == 0 and r["quota"]["status"] == "used_up"
    assert "หมด" in r["warnings"][0]
    assert pkg(client, e["id"])["status"] == "used_up"
    alerts = client.get("/api/enrollments/alerts").json()
    assert [a["id"] for a in alerts] == [e["id"]] and alerts[0]["student_nickname"] == s["nickname"]


def test_low_warning_at_two(client, clock, carded_student, make_course, sell):
    s, token = carded_student()
    sell(s["id"], make_course(amount=3)["id"])
    clock.set(2026, 12, 21, 9, 0)
    r = scan(client, token)
    assert r["quota"]["status"] == "low" and "ใกล้หมด" in r["warnings"][0]


def test_used_up_package_is_not_picked(client, make_student, make_course, sell):
    s = make_student()
    e = sell(s["id"], make_course(amount=1)["id"])
    manual(client, student_id=s["id"], attend_date="2026-12-18", status="present", check_in_at="2026-12-18T16:00:00")
    r = manual(client, student_id=s["id"], attend_date="2026-12-19", status="present", check_in_at="2026-12-19T16:00:00").json()
    assert r["enrollment_id"] is None
    assert pkg(client, e["id"])["remaining"] == 0


# ---------- multiple enrollments ----------
def test_several_packages_leave_course_unassigned(client, clock, make_student, make_course, sell):
    s = make_student()
    clock.set(2026, 12, 1, 3, 0)
    a = sell(s["id"], make_course(name="A")["id"])
    b = sell(s["id"], make_course(name="B")["id"])
    clock.set(2026, 12, 21, 9, 0)
    r = manual(client, student_id=s["id"], attend_date="2026-12-21", status="present", check_in_at="2026-12-21T16:00:00").json()
    assert r["enrollment_id"] is None and r["unassigned"] is True and r["pay_per_visit"] is False
    assert {pkg(client, x["id"])["remaining"] for x in (a, b)} == {10}  # nothing deducted yet
    assert [x["id"] for x in client.get("/api/attendance/unassigned").json()] == [r["id"]]


def test_two_classes_same_day_two_packages(client, clock, carded_student, make_course, sell):
    s, token = carded_student()
    clock.set(2026, 12, 1, 3, 0)
    math = sell(s["id"], make_course(name="คณิต", valid_days=30)["id"])
    eng = sell(s["id"], make_course(name="อังกฤษ", unit="hour", amount=20)["id"])
    clock.set(2026, 12, 21, 6, 0)
    r1 = scan(client, token, enrollment_id=math["id"])  # staff picked the course on the scan screen
    assert r1["action"] == "check_in" and r1["attendance"]["enrollment_id"] == math["id"]
    assert {o["id"] for o in r1["options"]} == {math["id"], eng["id"]}
    clock.advance(hours=2)
    assert scan(client, token)["action"] == "check_out"
    clock.advance(minutes=5)
    r3 = scan(client, token)  # only English is left for today -> used without asking
    assert r3["action"] == "check_in" and r3["attendance"]["enrollment_id"] == eng["id"]
    clock.advance(hours=2)
    assert scan(client, token)["action"] == "check_out"
    clock.advance(minutes=5)
    r5 = scan(client, token)  # a third class: both courses were used today -> staff choose
    assert r5["action"] == "check_in" and r5["attendance"]["unassigned"]
    assert pkg(client, math["id"])["remaining"] == 9 and pkg(client, eng["id"])["remaining"] == 18
    client.delete(f"/api/attendance/{r5['attendance']['id']}")
    day = client.get("/api/dashboard/day", params={"day": "2026-12-21"}).json()
    assert len(day["records"]) == 2 and day["present"] == 2
    assert {r["course_name"] for r in day["records"]} == {"คณิต", "อังกฤษ"}


def test_same_course_twice_a_day_but_never_at_the_same_time(client, make_student, make_course, sell):
    s = make_student()
    e1 = sell(s["id"], make_course(name="A")["id"])
    e2 = sell(s["id"], make_course(name="B")["id"])
    day = dict(student_id=s["id"], attend_date="2026-12-20", status="present")
    morning = dict(check_in_at="2026-12-20T09:00:00", check_out_at="2026-12-20T11:00:00")
    assert manual(client, **day, **morning, enrollment_id=e1["id"]).status_code == 201
    r = manual(client, **day, check_in_at="2026-12-20T10:00:00", check_out_at="2026-12-20T12:00:00", enrollment_id=e2["id"])
    assert r.status_code == 409 and "ซ้อน" in r.json()["detail"]  # one student, two places at once
    r = manual(client, **day, check_in_at="2026-12-20T16:00:00", check_out_at="2026-12-20T18:00:00", enrollment_id=e1["id"])
    assert r.status_code == 201  # the same course again in the afternoon
    assert pkg(client, e1["id"])["remaining"] == 8


def test_duplicate_guard_still_applies_with_packages(client, clock, carded_student, make_course, sell):
    s, token = carded_student()
    sell(s["id"], make_course(name="A")["id"])
    sell(s["id"], make_course(name="B")["id"])
    clock.set(2026, 12, 21, 6, 0)
    scan(client, token)
    clock.advance(hours=1)
    scan(client, token)  # out
    clock.advance(seconds=20)
    assert scan(client, token)["action"] == "duplicate"  # not a new check-in for B


# ---------- pay-per-visit ----------
def test_pay_per_visit_with_fee(client, clock, carded_student):
    s, token = carded_student()
    clock.set(2026, 12, 21, 9, 0)
    r = scan(client, token)
    assert r["attendance"]["enrollment_id"] is None and r["quota"] is None
    assert r["attendance"]["pay_per_visit"] is True and r["warnings"] == ["จ่ายรายครั้ง (ไม่ตัดแพ็กเกจ)"]
    clock.advance(hours=2)
    out = scan(client, token)["attendance"]
    assert out["fee"] == 500.0  # default visit rate 250/hr x 2 h
    a = edit(client, r["attendance"]["id"], fee=350).json()
    assert a["fee"] == 350.0
    m = manual(client, student_id=s["id"], attend_date="2026-12-20", status="present",
               check_in_at="2026-12-20T16:00:00", fee=300).json()
    assert m["fee"] == 300.0 and m["enrollment_id"] is None


def test_no_package_flag_skips_deduction(client, make_student, make_course, sell):
    s = make_student()
    e = sell(s["id"], make_course()["id"])
    r = manual(client, student_id=s["id"], attend_date="2026-12-20", status="present",
               check_in_at="2026-12-20T16:00:00", no_package=True, fee=400).json()
    assert r["enrollment_id"] is None and pkg(client, e["id"])["remaining"] == 10


# ---------- manual adjust ----------
def test_manual_adjust_shows_in_ledger(client, make_student, make_course, sell):
    s = make_student()
    e = sell(s["id"], make_course()["id"])
    url = f"/api/enrollments/{e['id']}/adjust"
    assert client.post(url, json={"delta": 0, "note": "x"}).status_code == 422
    r = client.post(url, json={"delta": 2, "note": "แถมให้ 2 ครั้ง"})
    assert r.status_code == 200 and r.json()["remaining"] == 12
    r = client.post(url, json={"delta": -12, "kind": "refund", "note": "คืนเงิน"})
    assert r.json()["remaining"] == 0
    rows = ledger(client, e["id"])
    assert [(x["reason"], x["delta"]) for x in rows] == [("purchase", 10.0), ("adjust", 2.0), ("refund", -12.0)]
    assert rows[1]["note"] == "แถมให้ 2 ครั้ง" and rows[1]["created_by_name"] == "Admin"


def test_student_packages_list(client, make_student, make_course, sell):
    s = make_student()
    sell(s["id"], make_course(name="A")["id"])
    sell(s["id"], make_course(name="B", unit="hour", amount=20)["id"])
    rows = client.get(f"/api/students/{s['id']}/enrollments").json()
    assert {(r["course_name"], r["quota_unit"], r["remaining"]) for r in rows} == {("A", "session", 10.0), ("B", "hour", 20.0)}
