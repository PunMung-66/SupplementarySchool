"""The same course more than once a day, several teachers in one check-in, and moving / copying a check-in."""

from tests.test_quota import edit, manual, pkg, scan
from tests.test_reports import pay, revenue


def _parts(*items):
    return [{"teacher_id": t, "start_at": f"2026-12-20T{a}:00", "end_at": f"2026-12-20T{b}:00"} for t, a, b in items]


# ---------- the same course twice a day ----------
def test_scan_same_course_twice_a_day(client, clock, carded_student, make_course, sell):
    s, token = carded_student()
    clock.set(2026, 12, 1, 3, 0)
    e = sell(s["id"], make_course(name="เพิ่มเกรด", unit="hour", amount=20)["id"])
    clock.set(2026, 12, 21, 2, 0)  # 09:00 BKK
    first = scan(client, token)
    assert first["action"] == "check_in" and first["attendance"]["enrollment_id"] == e["id"]
    clock.advance(hours=2)
    assert scan(client, token)["action"] == "check_out"  # an open check-in: the scan checks out
    clock.advance(hours=5)  # 16:00
    second = scan(client, token)
    assert second["action"] == "check_in" and "รอบที่ 2" in second["message"]
    assert second["attendance"]["enrollment_id"] == e["id"] and second["attendance"]["id"] != first["attendance"]["id"]
    clock.advance(seconds=20)
    assert scan(client, token)["action"] == "duplicate"  # an accidental double scan books nothing
    clock.advance(hours=2)
    assert scan(client, token)["action"] == "check_out"
    clock.advance(seconds=20)
    assert scan(client, token)["action"] == "duplicate"  # right after checking out: still nothing new
    assert pkg(client, e["id"])["remaining"] == 16  # 2 h + 2 h
    day = client.get("/api/dashboard/day", params={"day": "2026-12-21"}).json()
    assert day["present"] == 2


def test_manual_second_session_and_overlap(client, make_student, make_course, sell):
    s = make_student()
    e = sell(s["id"], make_course(name="เพิ่มเกรด", unit="hour", amount=20)["id"])
    day = dict(student_id=s["id"], attend_date="2026-12-20", status="present", enrollment_id=e["id"])
    a = manual(client, **day, check_in_at="2026-12-20T09:00:00", check_out_at="2026-12-20T11:00:00")
    assert a.status_code == 201
    assert manual(client, **day, check_in_at="2026-12-20T10:30:00", check_out_at="2026-12-20T12:00:00").status_code == 409
    b = manual(client, **day, check_in_at="2026-12-20T16:00:00", check_out_at="2026-12-20T18:00:00")
    assert b.status_code == 201
    # editing one into the other's time is refused too
    r = edit(client, b.json()["id"], check_in_at="2026-12-20T10:00:00")
    assert r.status_code == 409
    assert pkg(client, e["id"])["remaining"] == 16


# ---------- several teachers ----------
def test_multiple_teachers_pay_by_part(client, clock, make_student, make_course, sell, teacher):
    clock.set(2026, 12, 22, 5, 0)
    a, b = teacher("เอ"), teacher("บี", pay_type="session", pay_rate=200)
    s = make_student()
    e = sell(s["id"], make_course(name="คณิต 20 ชม.", unit="hour", amount=20, price=6000)["id"])  # 300 / h
    r = manual(client, student_id=s["id"], attend_date="2026-12-20", status="present", enrollment_id=e["id"],
               check_in_at="2026-12-20T17:00:00", check_out_at="2026-12-20T19:10:00",
               teachers=_parts((a["id"], "17:00", "18:00"), (b["id"], "18:00", "19:00")))
    assert r.status_code == 201, r.text
    rec = r.json()
    assert [t["teacher_name"] for t in rec["teachers"]] == ["เอ", "บี"] and rec["teacher_id"] == a["id"]
    assert rec["billable_hours"] == 2.0 and pkg(client, e["id"])["remaining"] == 18  # quota from the whole check-in
    p = pay(client)
    assert p["เอ"]["total"] == 300 and p["เอ"]["hours"] == 1  # 1 h x 300
    assert p["บี"]["total"] == 200  # per-session teacher: one whole session even for part of it
    rev = revenue(client, "2026-12-20", "2026-12-20")
    assert rev["earned"] == 600 and rev["teacher_pay"] == 500
    # billed 2 h (2h10m rounds to 2): A 1 h and B 1 h share it
    assert {g["key"]: g["earned"] for g in rev["by_teacher"]} == {"เอ": 300, "บี": 300}
    # a part nobody covers is the school's
    r = edit(client, rec["id"], teachers=_parts((a["id"], "17:00", "18:00")))
    assert r.status_code == 200
    rev = revenue(client, "2026-12-20", "2026-12-20")
    assert {g["key"]: g["earned"] for g in rev["by_teacher"]} == {"เอ": 300, "ไม่ระบุครู": 300}


def test_teacher_parts_are_checked(client, make_student, teacher):
    a, b = teacher("เอ"), teacher("บี")
    s = make_student()
    base = dict(student_id=s["id"], attend_date="2026-12-20", status="present", no_package=True,
                check_in_at="2026-12-20T17:00:00", check_out_at="2026-12-20T19:00:00")
    bad = [
        _parts((a["id"], "17:00", "18:30"), (b["id"], "18:00", "19:00")),  # overlap
        _parts((a["id"], "16:30", "18:00")),  # before the check-in
        _parts((a["id"], "18:00", "19:30")),  # after the check-out
        _parts((a["id"], "18:00", "18:00")),  # empty
    ]
    for parts in bad:
        assert manual(client, **base, teachers=parts).status_code == 422, parts
    ok = manual(client, **base, teachers=_parts((a["id"], "17:00", "17:45"), (b["id"], "18:00", "19:00")))  # a break is fine
    assert ok.status_code == 201
    rid = ok.json()["id"]
    # the check-out moved earlier than B's part: refused until the parts are fixed
    assert edit(client, rid, check_out_at="2026-12-20T18:30:00").status_code == 422
    r = edit(client, rid, check_out_at="2026-12-20T18:30:00", teachers=_parts((a["id"], "17:00", "18:30")))
    assert r.status_code == 200 and len(r.json()["teachers"]) == 1
    hist = client.get(f"/api/attendance/{rid}/edits").json()
    assert any(h["field"] == "teachers" for h in hist)
    # back to one teacher
    r = edit(client, rid, teachers=[], teacher_id=b["id"])
    assert r.status_code == 200 and r.json()["teachers"] == [] and r.json()["teacher_id"] == b["id"]


def test_single_teacher_check_ins_pay_as_before(client, clock, make_student, make_course, sell, teacher):
    clock.set(2026, 12, 22, 5, 0)
    a = teacher("เอ")
    s = make_student()
    e = sell(s["id"], make_course(name="คณิต", unit="hour", amount=10, price=3000)["id"])
    assert manual(client, student_id=s["id"], attend_date="2026-12-20", status="present", enrollment_id=e["id"],
                  teacher_id=a["id"], check_in_at="2026-12-20T16:00:00", check_out_at="2026-12-20T18:00:00").status_code == 201
    assert pay(client)["เอ"]["total"] == 600
    rev = revenue(client, "2026-12-20", "2026-12-20")
    assert {g["key"]: g["earned"] for g in rev["by_teacher"]} == {"เอ": 600}


# ---------- move / copy ----------
def test_move_to_another_day_keeps_quota(client, clock, make_student, make_course, sell, teacher):
    clock.set(2026, 12, 22, 5, 0)
    a, b = teacher("เอ"), teacher("บี")
    s = make_student()
    e = sell(s["id"], make_course(name="คณิต", unit="hour", amount=10, price=3000)["id"])
    r = manual(client, student_id=s["id"], attend_date="2026-12-20", status="present", enrollment_id=e["id"],
               check_in_at="2026-12-20T16:00:00", check_out_at="2026-12-20T18:00:00",
               teachers=_parts((a["id"], "16:00", "17:00"), (b["id"], "17:00", "18:00")))
    rid = r.json()["id"]
    moved = edit(client, rid, attend_date="2026-12-14", reason="ลงผิดวัน")
    assert moved.status_code == 200, moved.text
    m = moved.json()
    assert m["attend_date"] == "2026-12-14" and m["check_in_at"] == "2026-12-14T09:00:00Z"
    assert m["check_out_at"] == "2026-12-14T11:00:00Z"
    assert [t["start_at"] for t in m["teachers"]] == ["2026-12-14T09:00:00Z", "2026-12-14T10:00:00Z"]
    assert pkg(client, e["id"])["remaining"] == 8  # moved, not deducted again
    assert revenue(client, "2026-12-20", "2026-12-20")["earned"] == 0
    assert revenue(client, "2026-12-14", "2026-12-14")["earned"] == 600
    assert edit(client, rid, attend_date="2026-12-23").status_code == 422  # not to a day still to come


def test_copy_is_a_new_check_in(client, clock, make_student, make_course, sell):
    """Copy = a manual check-in with the same course, times and teachers on another day (the page fills it in)."""
    clock.set(2026, 12, 22, 5, 0)
    s = make_student()
    e = sell(s["id"], make_course(name="คณิต", unit="hour", amount=10, price=3000)["id"])
    body = dict(student_id=s["id"], status="present", enrollment_id=e["id"])
    assert manual(client, **body, attend_date="2026-12-14", check_in_at="2026-12-14T16:00:00",
                  check_out_at="2026-12-14T17:00:00").status_code == 201
    assert manual(client, **body, attend_date="2026-12-21", check_in_at="2026-12-21T16:00:00",
                  check_out_at="2026-12-21T17:00:00").status_code == 201
    assert pkg(client, e["id"])["remaining"] == 8
    r = manual(client, **body, attend_date="2026-12-28", check_in_at="2026-12-28T16:00:00", check_out_at="2026-12-28T17:00:00")
    assert r.status_code == 422  # a day still to come
