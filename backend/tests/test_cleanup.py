"""Clean up (Phase 13): delete a finished, fully paid course for real; past reports keep their totals."""

from pathlib import Path

from sqlmodel import func, select

from app.config import settings
from app.models import Attendance, Enrollment, Payment, PurgedTotal, QuotaLedger, Student
from tests.test_quota import manual
from tests.test_reports import _login, pay, revenue


def _checkin(client, sid, eid, day, a, b, teacher_id=None, **kw):
    r = manual(client, student_id=sid, attend_date=day, status="present", enrollment_id=eid,
               check_in_at=f"{day}T{a}:00", check_out_at=f"{day}T{b}:00", teacher_id=teacher_id, **kw)
    assert r.status_code == 201, r.text
    return r.json()


def _pay(client, eid, amount, when="2026-12-01T10:00:00"):
    r = client.post(f"/api/enrollments/{eid}/payments", json={"amount": amount, "paid_at": when, "method": "cash"})
    assert r.status_code == 201, r.text


def _status(client):
    r = client.get("/api/cleanup/courses")
    assert r.status_code == 200, r.text
    return {c["name"]: c for c in r.json()}


def _school(client, clock, make_student, make_course, sell, teacher):
    """X: finished and paid. Y: another course left alone. Z: still studying. W: used up but owes money."""
    clock.set(2026, 12, 1, 3, 0)
    a = teacher("เอ")  # 300 / h
    s1, s2, s3, s4 = (make_student(nickname=n) for n in ("หนึ่ง", "สอง", "สาม", "สี่"))
    x = make_course(name="คอร์ส X", unit="hour", amount=4, price=2000)  # 500 / h
    y = make_course(name="คอร์ส Y", unit="hour", amount=10, price=3000)
    z = make_course(name="คอร์ส Z", unit="hour", amount=10, price=3000)
    w = make_course(name="คอร์ส W", unit="hour", amount=2, price=1000)
    ex, ey, ez, ew = (sell(s["id"], c["id"], paid_now=0) for s, c in ((s1, x), (s2, y), (s3, z), (s4, w)))
    _pay(client, ex["id"], 2000)
    _pay(client, ey["id"], 3000)
    _pay(client, ew["id"], 400)
    clock.set(2026, 12, 20, 3, 0)
    _checkin(client, s1["id"], ex["id"], "2026-12-05", "16:00", "18:00", a["id"])
    _checkin(client, s1["id"], ex["id"], "2026-12-12", "16:00", "18:00", a["id"])  # X used up
    _checkin(client, s2["id"], ey["id"], "2026-12-05", "16:00", "17:00", a["id"])
    _checkin(client, s3["id"], ez["id"], "2026-12-05", "09:00", "10:00", a["id"])
    _checkin(client, s4["id"], ew["id"], "2026-12-06", "09:00", "11:00", a["id"])  # W used up, owes 600
    return a, (s1, s2, s3, s4), (x, y, z, w)


def test_who_holds_a_course(client, clock, make_student, make_course, sell, teacher):
    _school(client, clock, make_student, make_course, sell, teacher)
    st = _status(client)
    assert st["คอร์ส X"]["purgeable"] and st["คอร์ส X"]["done_students"] == 1 and st["คอร์ส X"]["checkins"] == 2
    assert st["คอร์ส X"]["rows"][0]["state"] == "done" and "เรียนครบ" in st["คอร์ส X"]["rows"][0]["reason"]
    z = st["คอร์ส Z"]
    assert not z["purgeable"] and z["blocking_students"] == 1 and z["rows"][0]["state"] == "studying"
    assert "เหลือ 9" in z["rows"][0]["reason"]
    w = st["คอร์ส W"]
    assert not w["purgeable"] and w["rows"][0]["state"] == "owing" and w["rows"][0]["owed"] == 600
    assert "600.00" in w["rows"][0]["reason"]


def test_purge_keeps_report_totals(client, clock, session, make_student, make_course, sell, teacher):
    a, (s1, s2, *_), (x, y, z, w) = _school(client, clock, make_student, make_course, sell, teacher)
    before_rev = revenue(client, "2026-12-01", "2026-12-31")
    before_pay = pay(client)["เอ"]
    before_course = {r["course"]: r for r in client.get("/api/reports/by-course", params={"start": "2026-12-01", "end": "2026-12-31"}).json()["rows"]}
    before_sum = client.get("/api/reports/summary", params={"year": 2026, "month": 12}).json()

    assert client.post("/api/cleanup/purge", json={"course_ids": [x["id"]], "confirm": "ผิด"}).status_code == 422
    r = client.post("/api/cleanup/purge", json={"course_ids": [z["id"]], "confirm": "คอร์ส Z"})
    assert r.status_code == 422 and "ยังลบไม่ได้" in r.json()["detail"]
    r = client.post("/api/cleanup/purge", json={"course_ids": [x["id"]], "confirm": "คอร์ส X"})
    assert r.status_code == 200, r.text
    out = r.json()
    folder = Path(settings.data_dir) / "backups"
    assert (folder / out["backup_file"]).stat().st_size > 0 and (folder / out["excel_file"]).stat().st_size > 0
    p = out["purges"][0]
    assert p["course_name"] == "คอร์ส X" and p["checkins"] == 2 and p["cash"] == 2000 and p["earned"] == 2000

    # gone for real: the course, its package, check-ins, payments, quota rows; the student stays
    assert all(c["name"] != "คอร์ส X" for c in client.get("/api/courses").json())
    session.expire_all()
    assert session.exec(select(func.count()).select_from(Enrollment).where(Enrollment.course_id == x["id"])).one() == 0
    assert session.exec(select(func.count()).select_from(Attendance).where(Attendance.student_id == s1["id"])).one() == 0
    assert session.exec(select(func.count()).select_from(Payment)).one() == 2  # Y and W only
    assert session.exec(select(func.count()).select_from(QuotaLedger)).all()
    assert session.get(Student, s1["id"]) is not None
    assert session.exec(select(func.count()).select_from(PurgedTotal)).one() > 0

    # every total is the same as before
    after_rev = revenue(client, "2026-12-01", "2026-12-31")
    for k in ("payments", "fees", "refunds", "net", "earned", "teacher_pay", "hours", "profit"):
        assert after_rev[k] == before_rev[k], k
    assert {g["key"]: g["earned"] for g in after_rev["by_course"]} == {g["key"]: g["earned"] for g in before_rev["by_course"]}
    assert {g["key"]: g["teacher_pay"] for g in after_rev["by_teacher"]} == {g["key"]: g["teacher_pay"] for g in before_rev["by_teacher"]}
    assert [d["earned"] for d in after_rev["by_day"]] == [d["earned"] for d in before_rev["by_day"]]
    after_pay = pay(client)["เอ"]
    assert (after_pay["total"], after_pay["hours"], after_pay["checkins"]) == (before_pay["total"], before_pay["hours"], before_pay["checkins"])
    assert any("คอร์สที่ลบแล้ว" in (ln["note"] or "") for ln in after_pay["lines"])
    after_course = {r["course"]: r for r in client.get("/api/reports/by-course", params={"start": "2026-12-01", "end": "2026-12-31"}).json()["rows"]}
    for k in ("students", "checkins", "hours", "earned", "teacher_pay"):
        assert after_course["คอร์ส X"][k] == before_course["คอร์ส X"][k], k
    after_sum = client.get("/api/reports/summary", params={"year": 2026, "month": 12}).json()
    assert after_sum == before_sum
    # only the days of the course count: a range without them is unchanged too
    assert revenue(client, "2026-12-13", "2026-12-31")["earned"] == 0

    hist = client.get("/api/cleanup/history").json()
    assert len(hist) == 1 and hist[0]["course_name"] == "คอร์ส X" and hist[0]["purged_by_name"]
    assert "คอร์ส X" not in _status(client)


def test_purge_several_and_an_empty_course_and_excel(client, clock, make_student, make_course, sell, teacher):
    _, (s1, *_), (x, *_ ) = _school(client, clock, make_student, make_course, sell, teacher)
    empty = make_course(name="คอร์สว่าง")
    st = _status(client)
    assert st["คอร์สว่าง"]["purgeable"] and st["คอร์สว่าง"]["students"] == 0
    r = client.get("/api/cleanup/export.xlsx", params={"ids": f"{x['id']},{empty['id']}"})
    assert r.status_code == 200 and r.content[:2] == b"PK"
    body = {"course_ids": [x["id"], empty["id"]], "confirm": "คอร์ส X"}
    assert client.post("/api/cleanup/purge", json=body).status_code == 422  # several: type "ลบ 2 คอร์ส"
    r = client.post("/api/cleanup/purge", json={**body, "confirm": "ลบ 2 คอร์ส"})
    assert r.status_code == 200, r.text
    assert [p["course_name"] for p in r.json()["purges"]] == ["คอร์ส X", "คอร์สว่าง"]
    assert revenue(client, "2026-12-01", "2026-12-31")["earned"] == 2000 + 300 + 300 + 1000  # X + Y + Z + W


def test_ended_course_with_refund_and_admin_only(app, client, clock, make_student, make_course, sell, teacher, make_user):
    clock.set(2026, 12, 1, 3, 0)
    a = teacher("เอ")
    s = make_student()
    c = make_course(name="คอร์สจบก่อน", unit="hour", amount=10, price=3000)
    e = sell(s["id"], c["id"], paid_now=0)
    _pay(client, e["id"], 3000)
    clock.set(2026, 12, 6, 3, 0)
    _checkin(client, s["id"], e["id"], "2026-12-05", "16:00", "18:00", a["id"])
    clock.set(2026, 12, 10, 3, 0)
    r = client.post(f"/api/enrollments/{e['id']}/end", json={})
    assert r.status_code == 200, r.text
    clock.set(2026, 12, 20, 3, 0)
    before = revenue(client, "2026-12-01", "2026-12-31")
    assert before["refunds"] < 0
    st = _status(client)["คอร์สจบก่อน"]
    assert st["purgeable"] and "End course" in st["rows"][0]["reason"]

    make_user("staff1", "staff")
    sc = _login(app, "staff1")
    assert sc.get("/api/cleanup/courses").status_code == 403
    assert sc.post("/api/cleanup/purge", json={"course_ids": [c["id"]], "confirm": "คอร์สจบก่อน"}).status_code == 403

    r = client.post("/api/cleanup/purge", json={"course_ids": [c["id"]], "confirm": "คอร์สจบก่อน"})
    assert r.status_code == 200, r.text
    after = revenue(client, "2026-12-01", "2026-12-31")
    for k in ("payments", "refunds", "net", "earned", "teacher_pay", "profit"):
        assert after[k] == before[k], k
    assert r.json()["purges"][0]["cash"] == before["net"]


def test_open_checkin_holds_the_course(client, clock, carded_student, make_course, sell):
    from tests.test_quota import scan
    s, token = carded_student()
    clock.set(2026, 12, 1, 3, 0)
    c = make_course(name="คอร์สสั้น", unit="session", amount=1, price=0)
    sell(s["id"], c["id"])
    clock.set(2026, 12, 21, 2, 0)
    assert scan(client, token)["action"] == "check_in"  # the only session: used up, but still in class
    row = _status(client)["คอร์สสั้น"]["rows"][0]
    assert row["state"] == "open" and not _status(client)["คอร์สสั้น"]["purgeable"]
