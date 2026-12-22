"""Courses with no make-up classes (ไม่ชดเชย): a leave or absence costs quota as if the student came."""


def remaining(client, eid):
    return client.get(f"/api/enrollments/{eid}/ledger").json()[-1]["balance"]


def leave(client, s, e, day, status="leave", **kw):
    if status == "leave" and "check_in_at" not in kw:  # every leave says which hours it missed
        kw |= {"check_in_at": f"{day}T16:00", "check_out_at": f"{day}T18:00"}
    r = client.post("/api/attendance", json={"student_id": s["id"], "attend_date": day, "status": status,
                                             "enrollment_id": e["id"], **kw})
    assert r.status_code == 201, r.text
    return r.json()


def test_session_course_leave_and_absence_cost_a_class(client, clock, make_student, make_course, sell):
    c = make_course(name="ไม่ชดเชย", unit="session", amount=10, price=5000, no_makeup=True)
    assert c["no_makeup"]
    s = make_student()
    clock.set(2026, 12, 1, 3, 0)
    e = sell(s["id"], c["id"])
    assert e["no_makeup"]
    clock.set(2026, 12, 21, 12, 0)
    rec = leave(client, s, e, "2026-12-19")
    assert rec["no_makeup"] and remaining(client, e["id"]) == 9
    leave(client, s, e, "2026-12-20", status="absent")
    assert remaining(client, e["id"]) == 8
    # no make-up for that leave
    assert client.get(f"/api/students/{s['id']}/makeup-candidates").json() == []
    r = client.post("/api/attendance", json={"student_id": s["id"], "attend_date": "2026-12-21", "enrollment_id": e["id"],
                                             "makeup_for_id": rec["id"], "check_in_at": "2026-12-21T16:00"})
    assert r.status_code == 422
    # the leave counts as used: earned, and not refunded when the course ends
    pre = client.get(f"/api/enrollments/{e['id']}/end").json()
    assert (pre["used_units"], pre["used_value"], pre["refund"]) == (2, 1000, 4000)
    rev = client.get("/api/reports/revenue", params={"start": "2026-12-01", "end": "2026-12-31"}).json()
    assert rev["earned"] == 1000
    # edited back to present -> still one class; deleted -> given back
    client.patch(f"/api/attendance/{rec['id']}", json={"status": "present", "check_in_at": "2026-12-19T16:00"})
    assert remaining(client, e["id"]) == 8
    client.delete(f"/api/attendance/{rec['id']}")
    assert remaining(client, e["id"]) == 9


def test_makeup_course_is_unchanged(client, clock, make_student, make_course, sell):
    c = make_course(name="ชดเชยได้", unit="session", amount=10, price=5000)
    assert not c["no_makeup"]
    s = make_student()
    e = sell(s["id"], c["id"])
    clock.set(2026, 12, 21, 12, 0)
    rec = leave(client, s, e, "2026-12-19")
    assert remaining(client, e["id"]) == 10
    assert [r["id"] for r in client.get(f"/api/students/{s['id']}/makeup-candidates").json()] == [rec["id"]]


def test_hour_course_leave_takes_the_hours_of_its_time_range(client, clock, make_student, make_course, sell):
    c = make_course(name="ชม.", unit="hour", amount=10, price=5000, no_makeup=True)
    s = make_student()
    e = sell(s["id"], c["id"])
    clock.set(2026, 12, 21, 12, 0)
    r = client.post("/api/attendance", json={"student_id": s["id"], "attend_date": "2026-12-19", "status": "leave",
                                             "enrollment_id": e["id"]})
    assert r.status_code == 422  # which hours were missed?
    r = client.post("/api/attendance", json={"student_id": s["id"], "attend_date": "2026-12-19", "status": "leave",
                                             "enrollment_id": e["id"], "check_in_at": "2026-12-19T16:00"})
    assert r.status_code == 422  # start and end
    rec = leave(client, s, e, "2026-12-19", check_in_at="2026-12-19T16:00", check_out_at="2026-12-19T18:00")
    assert (rec["billable_hours"], rec["deduct_hours"]) == (None, 2) and remaining(client, e["id"]) == 8
    leave(client, s, e, "2026-12-20", status="absent", check_in_at="2026-12-20T16:00", check_out_at="2026-12-20T17:30")
    assert remaining(client, e["id"]) == 6.5
    # staff fix the leave's time -> hours follow
    fixed = client.patch(f"/api/attendance/{rec['id']}", json={"check_out_at": "2026-12-19T19:00", "reason": "3 ชม."}).json()
    assert fixed["deduct_hours"] == 3 and remaining(client, e["id"]) == 5.5
    # earned revenue counts the leave hours (500 an hour)
    rev = client.get("/api/reports/revenue", params={"start": "2026-12-01", "end": "2026-12-31"}).json()
    assert rev["earned"] == 2250


def test_makeup_hour_course_leave_needs_no_time(client, clock, make_student, make_course, sell):
    c = make_course(name="ชม.", unit="hour", amount=10, price=5000)
    s = make_student()
    e = sell(s["id"], c["id"])
    clock.set(2026, 12, 21, 12, 0)
    leave(client, s, e, "2026-12-19")
    assert remaining(client, e["id"]) == 10


def test_leave_never_runs_over_into_a_per_visit_charge(client, clock, make_student, make_course, sell):
    c = make_course(name="ชม.", unit="hour", amount=3, price=1500, no_makeup=True)
    s = make_student()
    e = sell(s["id"], c["id"])
    clock.set(2026, 12, 21, 12, 0)
    leave(client, s, e, "2026-12-19", check_in_at="2026-12-19T16:00", check_out_at="2026-12-19T18:00")
    rec = leave(client, s, e, "2026-12-20", check_in_at="2026-12-20T16:00", check_out_at="2026-12-20T18:00")
    assert (rec["fee"], rec["overflow_hours"]) == (None, None) and remaining(client, e["id"]) == 0
    assert client.get("/api/payments/students").json() == []


def earned(client, month="2026-12"):
    y, m = month.split("-")
    last = {"12": 31, "11": 30}[m]
    return client.get("/api/reports/revenue", params={"start": f"{month}-01", "end": f"{month}-{last}"}).json()["earned"]


def test_switching_a_course_rebooks_its_students_leaves(client, clock, make_student, make_course, sell):
    c = make_course(name="ครั้ง", unit="session", amount=10, price=5000)  # make-up allowed, 500 a class
    a, b = make_student(nickname="เอ"), make_student(nickname="บี")
    clock.set(2026, 11, 1, 3, 0)
    ea, eb = sell(a["id"], c["id"]), sell(b["id"], c["id"])
    clock.set(2026, 12, 21, 5, 0)
    leave(client, a, ea, "2026-11-20")
    leave(client, a, ea, "2026-12-19")
    leave(client, a, ea, "2026-12-20", status="absent")
    leave(client, b, eb, "2026-12-19")
    assert client.post(f"/api/enrollments/{eb['id']}/end", json={}).status_code == 200  # ended: left alone
    before = (earned(client, "2026-11"), earned(client))

    p = client.get(f"/api/courses/{c['id']}/type-preview", params={"no_makeup": True}).json()
    assert (p["students"], p["records"]) == (1, 3)
    assert [(m["month"], m["diff"]) for m in p["months"]] == [("2026-11", 500), ("2026-12", 1000)]
    assert [(m["before"], m["after"]) for m in p["months"]] == [(before[0], before[0] + 500), (before[1], before[1] + 1000)]
    assert p["total_diff"] == 1500 and p["missing_times"] == []
    (row,) = p["by_student"]
    assert (row["nickname"], row["units_before"], row["units_after"], row["diff"]) == ("เอ", 0, 3, 1500)
    assert remaining(client, ea["id"]) == 10  # a preview changes nothing

    r = client.patch(f"/api/courses/{c['id']}", json={"no_makeup": True})
    assert r.status_code == 200 and r.json()["no_makeup"]
    assert remaining(client, ea["id"]) == 7
    assert (earned(client, "2026-11"), earned(client)) == (p["months"][0]["after"], p["months"][1]["after"])
    assert client.get(f"/api/enrollments/{ea['id']}").json()["no_makeup"]
    assert not client.get(f"/api/enrollments/{eb['id']}").json()["no_makeup"]
    assert client.get(f"/api/students/{a['id']}/makeup-candidates").json() == []
    (h,) = client.get(f"/api/courses/{c['id']}/type-changes").json()
    assert (h["no_makeup"], h["students"], h["records"], h["earned_change"]) == (True, 1, 3, 1500) and h["changed_by_name"]
    sold_later = sell(make_student(nickname="ซี")["id"], c["id"])
    assert sold_later["no_makeup"]

    # and back: the leaves are free again and can be made up
    p2 = client.get(f"/api/courses/{c['id']}/type-preview", params={"no_makeup": False}).json()
    assert p2["total_diff"] == -1500
    assert client.patch(f"/api/courses/{c['id']}", json={"no_makeup": False}).status_code == 200
    assert remaining(client, ea["id"]) == 10
    assert (earned(client, "2026-11"), earned(client)) == before
    assert len(client.get(f"/api/students/{a['id']}/makeup-candidates").json()) == 2
    assert len(client.get(f"/api/courses/{c['id']}/type-changes").json()) == 2


def test_switching_an_hour_course_lists_leaves_without_times(client, clock, make_student, make_course, sell):
    c = make_course(name="ชม.", unit="hour", amount=10, price=5000)
    s = make_student(nickname="ดี")
    e = sell(s["id"], c["id"])
    clock.set(2026, 12, 21, 5, 0)
    leave(client, s, e, "2026-12-18", check_in_at="2026-12-18T16:00", check_out_at="2026-12-18T17:30")
    gone = leave(client, s, e, "2026-12-19", status="absent")  # no time: can't tell how many hours
    assert remaining(client, e["id"]) == 10
    p = client.get(f"/api/courses/{c['id']}/type-preview", params={"no_makeup": True}).json()
    assert [(m["attendance_id"], m["nickname"]) for m in p["missing_times"]] == [(gone["id"], "ดี")]
    assert p["by_student"][0]["units_after"] == 1.5 and p["total_diff"] == 750
    client.patch(f"/api/courses/{c['id']}", json={"no_makeup": True})
    assert remaining(client, e["id"]) == 8.5
    # filling in the time later takes those hours too
    r = client.patch(f"/api/attendance/{gone['id']}", json={"check_in_at": "2026-12-19T16:00", "check_out_at": "2026-12-19T18:00"})
    assert r.status_code == 200 and remaining(client, e["id"]) == 6.5


def test_scanning_in_after_a_leave_drops_the_leave_time(client, clock, make_student, make_course, sell):
    c = make_course(name="ชม.", unit="hour", amount=10, price=5000, no_makeup=True)
    s = make_student()
    e = sell(s["id"], c["id"])
    clock.set(2026, 12, 21, 5, 0)  # 12:00 Bangkok
    leave(client, s, e, "2026-12-21", check_in_at="2026-12-21T16:00", check_out_at="2026-12-21T18:00")
    assert remaining(client, e["id"]) == 8
    clock.set(2026, 12, 21, 9, 0)  # 16:00: came after all
    rec = client.post("/api/scan", json={"student_id": s["id"]}).json()["attendance"]
    assert (rec["status"], rec["check_out_at"], rec["deduct_hours"]) == ("present", None, None)
    assert remaining(client, e["id"]) == 10  # nothing until checked out
    clock.set(2026, 12, 21, 11, 0)
    client.post("/api/scan", json={"student_id": s["id"]})
    assert remaining(client, e["id"]) == 8


def test_leave_pays_no_teacher(client, clock, make_student, make_course, teacher, sell):
    t = teacher(name="ครูนัด", pay_type="session", pay_rate=400)
    c = make_course(name="ไม่ชดเชย", unit="session", amount=10, price=5000, no_makeup=True)
    s = make_student()
    e = sell(s["id"], c["id"])
    clock.set(2026, 12, 21, 12, 0)
    leave(client, s, e, "2026-12-19", teacher_id=t["id"])
    assert remaining(client, e["id"]) == 9
    pay = client.get("/api/reports/teacher-pay", params={"year": 2026, "month": 12}).json()
    assert pay["total"] == 0  # nobody came: no teaching pay (rule unchanged)
