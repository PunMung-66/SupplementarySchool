"""Money from a package is price x used / quota, rounded only at the end: 7,000 / 24 hrs used in full is
7,000.00 (never 24 x 291.67 = 7,000.08), and the check-ins of one package add up to it to the satang."""

from decimal import Decimal

from app.services.money import allocate, summarize, value_of
from tests.test_cleanup import _checkin, _pay


def test_value_of_full_and_partial():
    assert value_of(7000, 24, 24) == Decimal("7000.00")
    assert value_of(7000, 24, 1) == Decimal("291.67")
    assert value_of(7000, 24, 2) == Decimal("583.33")
    assert value_of(1000, 3, 3) == Decimal("1000.00")
    vals = allocate(7000, 24, [(i, Decimal(1)) for i in range(24)])
    assert sum(vals.values()) == Decimal("7000.00")
    assert set(vals.values()) <= {Decimal("291.66"), Decimal("291.67")}
    vals = allocate(1000, 3, [(i, Decimal("0.5")) for i in range(6)])
    assert sum(vals.values()) == Decimal("1000.00")


def test_full_payment_covers_full_use_exactly():
    ps = summarize(Decimal(7000), Decimal(24), Decimal(7000), Decimal(0), Decimal(24))
    assert ps.paid_units == 24 and ps.uncovered_units == 0 and ps.uncovered_value == 0
    ps = summarize(Decimal(7000), Decimal(24), Decimal(3500), Decimal(0), Decimal(24))
    assert ps.uncovered_value == Decimal("3500.00")


def test_end_course_used_in_full_owes_nothing(client, clock, make_student, make_course, sell, teacher):
    clock.set(2026, 12, 1, 3, 0)
    t = teacher("บี")
    s = make_student(nickname="ใบบัว")
    c = make_course(name="เรียนเสริมเพิ่มเกรด", unit="hour", amount=24, price=7000)
    e = sell(s["id"], c["id"], paid_now=0)
    _pay(client, e["id"], 7000)
    clock.set(2026, 12, 28, 3, 0)
    for d in range(1, 25):  # 24 check-ins of 1 hour
        _checkin(client, s["id"], e["id"], f"2026-12-{d:02d}", "16:00", "17:00", t["id"])

    p = client.get(f"/api/enrollments/{e['id']}/end").json()
    assert p["used_units"] == 24 and p["quota_total"] == 24
    assert p["used_value"] == 7000 and p["owed"] == 0 and p["refund"] == 0
    r = client.post(f"/api/enrollments/{e['id']}/end", json={})
    assert r.status_code == 200 and r.json()["owed"] == 0 and r.json()["refund"] == 0

    pkg = next(x for x in client.get(f"/api/students/{s['id']}/enrollments").json() if x["id"] == e["id"])
    assert pkg["outstanding"] == 0 and pkg["pay_status"] == "paid"

    rows = client.get("/api/reports/checkins", params={"start": "2026-12-01", "end": "2026-12-31"}).json()
    amounts = [Decimal(str(x["amount"])) for x in rows["rows"]]
    assert len(amounts) == 24 and sum(amounts) == Decimal("7000.00")
    rev = client.get("/api/reports/revenue", params={"start": "2026-12-01", "end": "2026-12-31"}).json()
    assert rev["earned"] == 7000

    cov = client.get(f"/api/enrollments/{e['id']}/coverage").json()
    assert sum(Decimal(str(u["value"])) for u in cov["usage"]) == Decimal("7000.00")
    assert all(u["state"] == "paid" for u in cov["usage"])

    st = {x["name"]: x for x in client.get("/api/cleanup/courses").json()}
    assert st["เรียนเสริมเพิ่มเกรด"]["purgeable"]  # a few satang can never hold a course


def test_end_course_partly_used(client, clock, make_student, make_course, sell, teacher):
    clock.set(2026, 12, 1, 3, 0)
    s = make_student(nickname="ใบเตย")
    c = make_course(name="คอร์ส 7000", unit="hour", amount=24, price=7000)
    e = sell(s["id"], c["id"], paid_now=0)
    _pay(client, e["id"], 7000)
    clock.set(2026, 12, 20, 3, 0)
    _checkin(client, s["id"], e["id"], "2026-12-05", "16:00", "18:00")
    p = client.get(f"/api/enrollments/{e['id']}/end").json()
    assert p["used_value"] == 583.33 and p["refund"] == 6416.67 and p["owed"] == 0


def test_health_reports_version(client, monkeypatch):
    from app.config import settings
    assert client.get("/api/health").json() == {"ok": True, "version": settings.version}
    monkeypatch.setattr(settings, "version", "v1.2.3")
    assert client.get("/api/health").json()["version"] == "v1.2.3"
