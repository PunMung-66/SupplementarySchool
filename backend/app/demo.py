"""Full demo data for trying the system (`python -m app.cli seed-demo --full`).

Modelled on the school's paper notebook: teachers หมวย / Ben / OTWO / โอม, Thai nicknames, 1-3 hour visits,
pay-per-visit at 250 baht per hour, a 22-session package, students with two courses, leave / absent / make-up,
holidays, a substitute teacher, installments and some unpaid balances. October 1 2026 up to yesterday.
The weekly classes are only the timetable; every visit is a check-in that names its course (or pay-per-visit).
The last three days keep a few check-ins of two-course students without a course, to show the "unassigned" rows.

Everything is created through the app's own API with a simulated clock, so quota, payments, teacher pay and
reports follow the real rules. It refuses to run on a database that already has students.
"""

import random
from collections.abc import Callable
from datetime import date, datetime, time, timedelta, timezone

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from .clock import get_now
from .models import StaffUser, Student
from .security import create_token

BKK = timezone(timedelta(hours=7))
START = date(2026, 10, 1)
HOLIDAYS = {date(2026, 10, 13): "วันนวมินทรมหาราช", date(2026, 10, 23): "วันปิยมหาราช",
            date(2026, 12, 5): "วันพ่อแห่งชาติ", date(2026, 12, 10): "วันรัฐธรรมนูญ"}

TEACHERS = [("หมวย", "session", 450), ("Ben", "hour", 250), ("OTWO", "session", 350), ("โอม", "hour", 200)]
ROOMS = [("ห้อง A", 8), ("ห้อง B", 8), ("ห้องเล็ก", 3)]
COURSES = {  # key: (name, subject, level, price, unit, amount, who usually teaches it - only used for the timetable)
    "math5": ("คณิต ป.5 (22 ครั้ง)", "คณิต", "ป.5", 5500, "session", 22, "หมวย"),
    "eng6": ("English ป.6 (10 ครั้ง)", "อังกฤษ", "ป.6", 3500, "session", 10, "Ben"),
    "sci8": ("วิทย์ ม.2 (20 ชม.)", "วิทย์", "ม.2", 6000, "hour", 20, "OTWO"),
    "math9": ("คณิต ม.3 ตัวต่อตัว (10 ชม.)", "คณิต", "ม.3", 4500, "hour", 10, "โอม"),
}
# key: (course, teacher, room, weekday 0=Mon, start, end)
CLASSES = {
    "math5_mon": ("math5", "หมวย", "ห้อง A", 0, "16:00", "18:00"),
    "math5_wed": ("math5", "หมวย", "ห้อง A", 2, "16:00", "18:00"),
    "eng6_tue": ("eng6", "Ben", "ห้อง B", 1, "16:30", "18:00"),
    "sci8_thu": ("sci8", "OTWO", "ห้อง A", 3, "16:00", "18:00"),
    "sci8_sat": ("sci8", "OTWO", "ห้อง B", 5, "09:00", "11:00"),
    "math9_sat": ("math9", "โอม", "ห้องเล็ก", 5, "13:00", "15:00"),
}
# nickname, first name, grade, class key (None = pay-per-visit), paid at sale: "full" / "half" / "none"
STUDENTS = [
    ("เอญ่า", "เอญ่า สุขใจ", "ป.5", "math5_mon", "full"), ("เหนือ", "ณเหนือ ใจดี", "ป.5", "math5_mon", "half"),
    ("ศิลา", "ศิลา มั่นคง", "ป.5", "math5_mon", "full"), ("เมษา", "เมษา รักเรียน", "ป.5", "math5_wed", "full"),
    ("ฮาร์", "ฮาร์ท ดีงาม", "ป.5", "math5_wed", "none"), ("อัญ", "อัญชิสา พรมดี", "ป.5", "math5_wed", "full"),
    ("ดาด้า", "ดารินทร์ ชื่นใจ", "ป.6", "eng6_tue", "full"), ("บลู", "บลู ทองดี", "ป.6", "eng6_tue", "half"),
    ("ใบบัว", "ใบบัว ศรีสุข", "ป.6", "eng6_tue", "full"), ("ณภัทร", "ณภัทร วงศ์ดี", "ป.6", "eng6_tue", "full"),
    ("ณชา", "ณชา แสงทอง", "ป.6", "eng6_tue", "half"), ("ภูเปอร์", "ภูริ เปรมใจ", "ม.2", "sci8_thu", "full"),
    ("เวฟ", "เวฟ สายลม", "ม.2", "sci8_thu", "full"), ("อานน์", "อานนท์ ศักดิ์ดี", "ม.2", "sci8_thu", "half"),
    ("มายด์", "มายด์ ใจงาม", "ม.2", "sci8_sat", "full"), ("ต้นกล้า", "ต้นกล้า ไทยดี", "ม.2", "sci8_sat", "none"),
    ("ข้าวหอม", "ข้าวหอม นาดี", "ม.2", "sci8_sat", "full"), ("ปั้น", "ปั้นวาด ศิลป์ดี", "ม.3", "math9_sat", "half"),
    ("น้ำใส", "น้ำใส ใจบุญ", "ป.3", None, "full"), ("ขิม", "ขิมทอง เสียงใส", "ม.5", None, "full"),
]
# a second course for some students (they then pick the course at each check-in)
SECOND = {"ศิลา": "eng6_tue", "มายด์": "math9_sat", "เวฟ": "sci8_sat"}


def _utc(day: date, hhmm: str, plus_min: int = 0) -> datetime:
    h, m = map(int, hhmm.split(":"))
    return (datetime.combine(day, time(h, m), BKK) + timedelta(minutes=plus_min)).astimezone(timezone.utc)


def seed_full(app, engine, log: Callable[[str], None] = print) -> None:
    with Session(engine) as s:
        if s.exec(select(Student)).first() is not None:
            raise SystemExit("ฐานข้อมูลนี้มีนักเรียนอยู่แล้ว: seed-demo --full ใช้ได้กับฐานข้อมูลว่าง (สำหรับทดลอง) เท่านั้น")
        admin = s.exec(select(StaffUser).where(StaffUser.role == "admin", StaffUser.is_active == True)).first()  # noqa: E712
        if admin is None:
            raise SystemExit("ยังไม่มีบัญชี admin: รัน create-admin ก่อน")
        token = create_token(admin)

    clock = {"now": _utc(START, "08:00")}
    app.dependency_overrides[get_now] = lambda: clock["now"]
    c = TestClient(app, headers={"Authorization": f"Bearer {token}"})
    rnd = random.Random(2026)

    def call(method: str, url: str, **kw):
        r = c.request(method, url, **kw)
        if r.status_code >= 400:
            raise RuntimeError(f"{method} {url}: {r.status_code} {r.text}")
        return r.json() if r.content else None

    teachers = {n: call("POST", "/api/teachers", json={"name": n, "pay_type": pt, "pay_rate": rate})["id"]
                for n, pt, rate in TEACHERS}
    rooms = {n: call("POST", "/api/rooms", json={"name": n, "capacity": cap})["id"] for n, cap in ROOMS}
    # courses are not tied to a teacher: the teacher is picked at each check-in
    courses = {k: call("POST", "/api/courses", json={"name": n, "subject": sub, "level": lv, "price": price,
                                                     "quota_unit": unit, "quota_amount": amt})
               for k, (n, sub, lv, price, unit, amt, t) in COURSES.items()}
    classes = {k: call("POST", "/api/classes", json={
        "course_id": courses[co]["id"], "teacher_id": teachers[t], "room_id": rooms[r], "weekday": wd,
        "start_time": st, "end_time": en, "start_date": START.isoformat()})["id"]
        for k, (co, t, r, wd, st, en) in CLASSES.items()}
    log(f"teachers {len(teachers)}, rooms {len(rooms)}, courses {len(courses)}, classes {len(classes)}")

    # packages[(nick, class key)] = the student's current package for that class's course
    students, packages, pay_plan = {}, {}, {}
    members: dict[str, list[str]] = {}  # class key -> nicknames
    for i, (nick, full, grade, cls, plan) in enumerate(STUDENTS):
        first, last = full.split(" ", 1)
        st = call("POST", "/api/students", json={"nickname": nick, "first_name": first, "last_name": last, "grade": grade,
                                                 "parent_phone": f"08{rnd.randint(10000000, 99999999)}"})
        students[nick] = st
        call("POST", f"/api/students/{st['id']}/card")
        for j, key in enumerate([k for k in (cls, SECOND.get(nick)) if k]):
            course = courses[CLASSES[key][0]]
            price = course["price"]
            paid = {"full": price, "half": round(price / 2), "none": 0}[plan]
            clock["now"] = _utc(START, "10:00", i)
            packages[(nick, key)] = call("POST", f"/api/students/{st['id']}/enrollments", json={
                "course_id": course["id"], "paid_now": paid,
                "payment_method": rnd.choice(["cash", "transfer"]), "purchased_at": f"{START}T10:{i:02d}:{j:02d}"})
            pay_plan[(nick, key)] = plan
            members.setdefault(key, []).append(nick)
    first_pkg = dict(packages)  # installments are paid on the package that was bought first
    log(f"students {len(students)}, packages {len(packages)}")

    today = datetime.now(BKK).date()
    last_day = min(today - timedelta(days=1), date(2026, 12, 31))
    leaves: dict[tuple[str, str], list[int]] = {}
    visits = unassigned = school = 0
    visit_charges: list[int] = []  # check-ins with a per-visit charge (walk-ins, hours beyond a course)

    def settle(rec_id: int, when: datetime, paid_share: float) -> None:
        """Parents pay a per-visit charge: most at once, some later, a few not yet."""
        r = rnd.random()
        if r < paid_share:
            clock["now"] = when
            call("PUT", f"/api/attendance/{rec_id}/paid", json={"paid": True, "method": rnd.choice(["cash", "transfer"])})
        elif r < paid_share + 0.1:
            charge = call("GET", f"/api/attendance/{rec_id}/payments")["charge"]
            if charge["outstanding"] >= 100:
                clock["now"] = when
                call("POST", f"/api/attendance/{rec_id}/payments", json={"amount": 100, "method": "cash", "note": "จ่ายก่อนบางส่วน"})

    d = START
    while d <= last_day:
        for key, (co, t, _room, wd, st_time, en_time) in CLASSES.items():
            if d.weekday() != wd or d in HOLIDAYS or d < START:
                continue
            # substitute: Ben teaches หมวย's Monday class on 16 Nov (picked on each check-in)
            sub = teachers["Ben"] if (d == date(2026, 11, 16) and t == "หมวย") else None
            for nick in members.get(key, []):
                sid, roll = students[nick]["id"], rnd.random()
                pkg = packages[(nick, key)]
                two = nick in SECOND
                if roll < 0.84:
                    clock["now"] = _utc(d, st_time, rnd.randint(-10, 10))
                    body = {"student_id": sid}
                    # two-course students: staff picks the course on the scan screen — except the last three days
                    if two and d < last_day - timedelta(days=2):
                        body["enrollment_id"] = pkg["id"]
                    # staff pick who taught; now and then the owner teaches herself = no teacher (school, no pay)
                    if rnd.random() < 0.08:
                        school += 1
                    else:
                        body["teacher_id"] = sub or teachers[t]
                    rec = call("POST", "/api/scan", json=body)["attendance"]
                    clock["now"] = _utc(d, en_time, rnd.randint(0, 15))
                    out = call("POST", "/api/scan", json={"student_id": sid})["attendance"]
                    if not two and rec["enrollment_id"] != pkg["id"]:
                        out = call("PATCH", f"/api/attendance/{rec['id']}", json={"enrollment_id": pkg["id"]})
                    if out.get("fee"):  # the course ran out during this class: the extra hours are per visit
                        visit_charges.append(out["id"])
                        settle(out["id"], _utc(min(d + timedelta(days=rnd.randint(0, 6)), last_day), "17:30"), 0.5)
                    unassigned += rec["unassigned"] and two and d >= last_day - timedelta(days=2)
                    visits += 1
                elif roll < 0.93:
                    clock["now"] = _utc(d, en_time, 30)
                    rec = call("POST", "/api/attendance", json={"student_id": sid, "attend_date": d.isoformat(), "status": "leave",
                                                               "enrollment_id": pkg["id"], "note": "ลา (ผู้ปกครองแจ้ง)"})
                    leaves.setdefault((nick, key), []).append(rec["id"])
                elif roll < 0.97:
                    clock["now"] = _utc(d, en_time, 30)
                    call("POST", "/api/attendance", json={"student_id": sid, "attend_date": d.isoformat(), "status": "absent",
                                                         "enrollment_id": pkg["id"], "note": "ขาด"})
                # else: no record at all
        # Saturday 10:00: pay-per-visit walk-ins with โอม (fee = 250 baht/hour, filled in automatically)
        if d.weekday() == 5:
            for nick in ("น้ำใส", "ขิม"):
                if rnd.random() < 0.7:
                    hours = rnd.choice([1, 1.5, 2, 3])
                    clock["now"] = _utc(d, "15:00")
                    rec = call("POST", "/api/attendance", json={
                        "student_id": students[nick]["id"], "attend_date": d.isoformat(), "no_package": True,
                        "teacher_id": teachers["โอม"], "check_in_at": f"{d}T10:00",
                        "check_out_at": (datetime(2000, 1, 1, 10) + timedelta(hours=hours)).strftime(f"{d}T%H:%M"),
                        "note": "จ่ายรายครั้ง"})
                    visits += 1
                    visit_charges.append(rec["id"])
                    recent = d >= last_day - timedelta(days=14)
                    settle(rec["id"], _utc(d, "15:00", 5), 0.4 if recent else 0.85)
        if d.weekday() == 4:  # Friday (no regular classes): make-up for an earlier leave
            for (nick, key), ids in leaves.items():
                if ids and rnd.random() < 0.5:
                    clock["now"] = _utc(d, "18:30")
                    call("POST", "/api/attendance", json={
                        "student_id": students[nick]["id"], "attend_date": d.isoformat(), "enrollment_id": packages[(nick, key)]["id"],
                        "teacher_id": teachers[CLASSES[key][1]],
                        "makeup_for_id": ids.pop(0), "check_in_at": f"{d}T16:00", "check_out_at": f"{d}T18:00", "note": "ชดเชย"})
                    visits += 1
        # installments: the second half is paid at the start of November for most "half" plans
        if d == date(2026, 11, 2):
            for (nick, key), plan in pay_plan.items():
                if plan == "half" and nick != "บลู":
                    pkg = first_pkg[(nick, key)]
                    clock["now"] = _utc(d, "17:00")
                    call("POST", f"/api/enrollments/{pkg['id']}/payments",
                         json={"amount": pkg["price"] - round(pkg["price"] / 2), "method": "transfer", "note": "งวด 2"})
        # renewals when a package runs out
        if d.weekday() == 6:
            for k, pkg in list(packages.items()):
                now_pkg = call("GET", f"/api/enrollments/{pkg['id']}")
                if now_pkg["remaining"] <= 0:
                    clock["now"] = _utc(d, "11:00")
                    paid = now_pkg["price"] if rnd.random() < 0.6 else 0
                    packages[k] = call("POST", f"/api/students/{students[k[0]]['id']}/enrollments", json={
                        "course_id": now_pkg["course_id"], "paid_now": paid, "payment_method": "transfer", "note": "ต่อคอร์ส"})
        d += timedelta(days=1)

    clock["now"] = _utc(date(2026, 11, 30), "18:00")
    call("POST", "/api/reports/teacher-pay/adjustments",
         json={"teacher_id": teachers["Ben"], "year": 2026, "month": 11, "amount": 500, "reason": "โบนัสสอนแทน"})
    # today: two students with two courses have just checked in, course not chosen yet (yellow on the Dashboard)
    real_now = datetime.now(timezone.utc)
    if today <= date(2026, 12, 31) and today not in HOLIDAYS:
        for i, nick in enumerate(("ศิลา", "มายด์")):
            clock["now"] = real_now - timedelta(minutes=40 - i * 5)
            rec = call("POST", "/api/scan", json={"student_id": students[nick]["id"]})["attendance"]
            unassigned += rec["unassigned"]
            visits += 1
    log(f"check-ins {visits} ({unassigned} still without a course, {school} taught by the school), "
        f"per-visit charges {len(visit_charges)}, days {START} .. {last_day} + today")
    app.dependency_overrides.clear()
