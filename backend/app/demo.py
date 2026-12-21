"""Full demo data for trying the system (`python -m app.cli seed-demo --full`).

Modelled on the school's paper notebook: teachers หมวย / Ben / OTWO / โอม, Thai nicknames, 1-3 hour visits,
pay-per-visit at 250 baht per hour, a 22-session package, leave / absent / make-up, holidays, a substitute
teacher, installments and some unpaid balances. October 1 2026 up to yesterday.

Everything is created through the app's own API with a simulated clock, so quota, payments, sessions and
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
COURSES = {  # key: (name, subject, level, price, unit, amount)
    "math5": ("คณิต ป.5 (22 ครั้ง)", "คณิต", "ป.5", 5500, "session", 22),
    "eng6": ("English ป.6 (10 ครั้ง)", "อังกฤษ", "ป.6", 3500, "session", 10),
    "sci8": ("วิทย์ ม.2 (20 ชม.)", "วิทย์", "ม.2", 6000, "hour", 20),
    "math9": ("คณิต ม.3 ตัวต่อตัว (10 ชม.)", "คณิต", "ม.3", 4500, "hour", 10),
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
    courses = {k: call("POST", "/api/courses", json={"name": n, "subject": sub, "level": lv, "price": price,
                                                     "quota_unit": unit, "quota_amount": amt})
               for k, (n, sub, lv, price, unit, amt) in COURSES.items()}
    classes = {k: call("POST", "/api/classes", json={
        "course_id": courses[co]["id"], "teacher_id": teachers[t], "room_id": rooms[r], "weekday": wd,
        "start_time": st, "end_time": en, "start_date": START.isoformat()})["id"]
        for k, (co, t, r, wd, st, en) in CLASSES.items()}
    log(f"teachers {len(teachers)}, rooms {len(rooms)}, courses {len(courses)}, classes {len(classes)}")

    students, packages, pay_plan = {}, {}, {}
    for i, (nick, full, grade, cls, plan) in enumerate(STUDENTS):
        first, last = full.split(" ", 1)
        st = call("POST", "/api/students", json={"nickname": nick, "first_name": first, "last_name": last, "grade": grade,
                                                 "parent_phone": f"08{rnd.randint(10000000, 99999999)}"})
        students[nick] = st
        call("POST", f"/api/students/{st['id']}/card")
        if cls:
            course = courses[CLASSES[cls][0]]
            price = course["price"]
            paid = {"full": price, "half": round(price / 2), "none": 0}[plan]
            clock["now"] = _utc(START, "10:00", i)
            packages[nick] = call("POST", f"/api/students/{st['id']}/enrollments", json={
                "course_id": course["id"], "class_id": classes[cls], "paid_now": paid,
                "payment_method": rnd.choice(["cash", "transfer"]), "purchased_at": f"{START}T10:{i:02d}"})
            pay_plan[nick] = plan
    log(f"students {len(students)}, packages {len(packages)}")

    today = datetime.now(BKK).date()
    last_day = min(today - timedelta(days=1), date(2026, 12, 31))
    call("POST", "/api/schedule/generate", json={"start": START.isoformat(), "end": last_day.isoformat()})
    sessions = call("GET", "/api/schedule/sessions", params={"start": START.isoformat(), "end": (last_day + timedelta(days=14)).isoformat()})
    for sess in sessions:
        d = date.fromisoformat(sess["session_date"])
        if d in HOLIDAYS:
            call("PATCH", f"/api/schedule/sessions/{sess['id']}", json={"status": "cancelled", "note": f"หยุด {HOLIDAYS[d]}"})
    # substitute teacher: Ben teaches หมวย's Monday class once
    sub = next(s for s in sessions if s["session_date"] == "2026-11-16" and s["teacher_id"] == teachers["หมวย"])
    call("PATCH", f"/api/schedule/sessions/{sub['id']}", json={"teacher_id": teachers["Ben"], "note": "ครูหมวยลา Ben สอนแทน"})

    leaves: dict[str, list[int]] = {}
    visits = 0
    d = START
    while d <= last_day:
        clock["now"] = _utc(d, "08:00")
        for roster in call("GET", "/api/schedule/day", params={"day": d.isoformat()}):
            sess = roster["session"]
            for stu in roster["students"]:
                nick, roll = stu["nickname"], rnd.random()
                if roll < 0.84:
                    late = rnd.randint(-10, 10)
                    clock["now"] = _utc(d, sess["start_time"], late)
                    call("POST", "/api/scan", json={"student_id": stu["student_id"]})
                    clock["now"] = _utc(d, sess["end_time"], rnd.randint(0, 15))
                    call("POST", "/api/scan", json={"student_id": stu["student_id"]})
                    visits += 1
                elif roll < 0.93:
                    clock["now"] = _utc(d, sess["end_time"], 30)
                    rec = call("POST", f"/api/schedule/sessions/{sess['id']}/mark",
                               json={"student_id": stu["student_id"], "status": "leave", "note": "ลา (ผู้ปกครองแจ้ง)"})
                    leaves.setdefault(nick, []).append(rec["id"])
                elif roll < 0.97:
                    clock["now"] = _utc(d, sess["end_time"], 30)
                    call("POST", f"/api/schedule/sessions/{sess['id']}/mark",
                         json={"student_id": stu["student_id"], "status": "absent", "note": "ขาด"})
                # else: no record at all
        # Saturday 10:00: pay-per-visit walk-ins with โอม, 250 baht per hour
        if d.weekday() == 5:
            for nick in ("น้ำใส", "ขิม"):
                if rnd.random() < 0.7:
                    hours = rnd.choice([1, 1.5, 2, 3])
                    clock["now"] = _utc(d, "15:00")
                    call("POST", "/api/attendance", json={
                        "student_id": students[nick]["id"], "attend_date": d.isoformat(), "no_package": True,
                        "teacher_id": teachers["โอม"], "check_in_at": f"{d}T10:00",
                        "check_out_at": (datetime(2000, 1, 1, 10) + timedelta(hours=hours)).strftime(f"{d}T%H:%M"),
                        "fee": int(250 * hours), "note": "จ่ายรายครั้ง"})
                    visits += 1
        if d.weekday() == 4:  # Friday (no regular classes): make-up for an earlier leave
            for nick, ids in leaves.items():
                if ids and rnd.random() < 0.5:
                    clock["now"] = _utc(d, "18:30")
                    call("POST", "/api/attendance", json={
                        "student_id": students[nick]["id"], "attend_date": d.isoformat(), "enrollment_id": packages[nick]["id"],
                        "makeup_for_id": ids.pop(0), "check_in_at": f"{d}T16:00", "check_out_at": f"{d}T18:00",
                        "teacher_id": teachers["หมวย"], "note": "ชดเชย"})
                    visits += 1
        # installments: the second half is paid at the start of November for most "half" plans
        if d == date(2026, 11, 2):
            for nick, plan in pay_plan.items():
                if plan == "half" and nick != "บลู":
                    pkg = packages[nick]
                    clock["now"] = _utc(d, "17:00")
                    call("POST", f"/api/enrollments/{pkg['id']}/payments",
                         json={"amount": pkg["price"] - round(pkg["price"] / 2), "method": "transfer", "note": "งวด 2"})
        # renewals when a package runs out
        if d.weekday() == 6:
            for nick, pkg in list(packages.items()):
                now_pkg = call("GET", f"/api/enrollments/{pkg['id']}")
                if now_pkg["remaining"] <= 0:
                    clock["now"] = _utc(d, "11:00")
                    paid = now_pkg["price"] if rnd.random() < 0.6 else 0
                    packages[nick] = call("POST", f"/api/students/{students[nick]['id']}/enrollments", json={
                        "course_id": now_pkg["course_id"], "class_id": now_pkg["class_id"], "paid_now": paid,
                        "payment_method": "transfer", "note": "ต่อคอร์ส"})
        d += timedelta(days=1)

    clock["now"] = _utc(date(2026, 11, 30), "18:00")
    call("POST", "/api/reports/teacher-pay/adjustments",
         json={"teacher_id": teachers["Ben"], "year": 2026, "month": 11, "amount": 500, "reason": "โบนัสสอนแทน"})
    log(f"check-ins {visits}, days {START} .. {last_day}")
    app.dependency_overrides.clear()
