from datetime import date
from decimal import Decimal

import pytest

from app.services.attendance import round_half_hours


def scan(client, token):
    return client.post("/api/scan", json={"qr_token": token})


def test_unknown_token(client):
    r = scan(client, "does-not-exist")
    assert r.status_code == 404 and "ไม่พบบัตร" in r.json()["detail"]


def test_revoked_token_rejected(client, carded_student):
    s, old = carded_student()
    client.post(f"/api/students/{s['id']}/card")  # reissue
    r = scan(client, old)
    assert r.status_code == 410 and "ยกเลิก" in r.json()["detail"]


def test_inactive_student_rejected(client, carded_student):
    s, token = carded_student()
    client.patch(f"/api/students/{s['id']}", json={"status": "inactive"})
    assert scan(client, token).status_code == 403


def test_scan_in_out_already_out(client, clock, carded_student):
    s, token = carded_student()
    clock.set(2026, 12, 21, 6, 0)  # 13:00 BKK
    r = scan(client, token)
    assert r.status_code == 200
    body = r.json()
    assert body["action"] == "check_in"
    assert body["student"]["nickname"] == s["nickname"]
    att = body["attendance"]
    assert att["status"] == "present" and att["method"] == "qr"
    assert att["attend_date"] == "2026-12-21"
    assert att["check_in_at"] == "2026-12-21T06:00:00Z"

    clock.advance(hours=1, minutes=50)
    r = scan(client, token).json()
    assert r["action"] == "check_out"
    assert r["attendance"]["check_out_at"] == "2026-12-21T07:50:00Z"
    assert r["attendance"]["billable_hours"] == 2.0

    clock.advance(minutes=30)  # checked out already: a new scan is the next class of the day
    r = scan(client, token).json()
    assert r["action"] == "check_in" and "รอบที่ 2" in r["message"]
    assert client.get("/api/attendance", params={"day": "2026-12-21"}).json().__len__() == 2


def test_duplicate_scan_window(client, clock, carded_student):
    _, token = carded_student()
    assert scan(client, token).json()["action"] == "check_in"
    clock.advance(seconds=30)
    r = scan(client, token).json()
    assert r["action"] == "duplicate"
    assert r["attendance"]["check_out_at"] is None
    clock.advance(seconds=31)  # 61s after check-in
    assert scan(client, token).json()["action"] == "check_out"
    clock.advance(seconds=10)
    assert scan(client, token).json()["action"] == "duplicate"


def test_duplicate_window_is_configurable(client, clock, carded_student, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "duplicate_scan_seconds", 300)
    _, token = carded_student()
    scan(client, token)
    clock.advance(seconds=200)
    assert scan(client, token).json()["action"] == "duplicate"


@pytest.mark.parametrize("minutes,expected", [
    (0, "0.00"), (14, "0.00"), (15, "0.50"), (44, "0.50"), (45, "1.00"),
    (60, "1.00"), (74, "1.00"), (75, "1.50"), (89, "1.50"), (90, "1.50"), (104, "1.50"), (105, "2.00"), (180, "3.00"),
])
def test_billable_hours_rounding(minutes, expected):
    from datetime import timedelta
    assert round_half_hours(timedelta(minutes=minutes)) == Decimal(expected)


def test_timezone_boundary_scan_counts_on_bangkok_day(client, clock, carded_student):
    _, token = carded_student()
    clock.set(2026, 12, 20, 23, 30)  # = 2026-12-21 06:30 in Bangkok
    r = scan(client, token).json()
    assert r["attendance"]["attend_date"] == "2026-12-21"
    month = client.get("/api/dashboard/month", params={"year": 2026, "month": 12}).json()
    by_day = {d["date"]: d["present"] for d in month["days"]}
    assert by_day["2026-12-21"] == 1 and by_day["2026-12-20"] == 0


def test_new_day_creates_new_record(client, clock, carded_student):
    _, token = carded_student()
    clock.set(2026, 12, 20, 6, 0)
    scan(client, token)
    clock.set(2026, 12, 21, 6, 0)
    assert scan(client, token).json()["action"] == "check_in"


# ---------- manual ----------
def test_manual_checkin_in_the_past(client, make_student):
    s = make_student()
    r = client.post("/api/attendance", json={
        "student_id": s["id"], "attend_date": "2026-12-15", "status": "present",
        "check_in_at": "2026-12-15T16:00:00", "check_out_at": "2026-12-15T17:40:00",  # Bangkok local
    })
    assert r.status_code == 201, r.text
    a = r.json()
    assert a["method"] == "manual" and a["attend_date"] == "2026-12-15"
    assert a["check_in_at"] == "2026-12-15T09:00:00Z"
    assert a["billable_hours"] == 1.5


def test_manual_leave_and_absent(client, make_student):
    s1, s2 = make_student(), make_student(nickname="b")
    r = client.post("/api/attendance", json={"student_id": s1["id"], "attend_date": "2026-12-20", "status": "leave", "note": "ป่วย"})
    assert r.status_code == 422 and "ช่วงเวลาที่ลา" in r.json()["detail"]  # every leave says which hours
    r = client.post("/api/attendance", json={"student_id": s1["id"], "attend_date": "2026-12-20", "status": "leave", "note": "ป่วย",
                                             "check_in_at": "2026-12-20T16:00:00", "check_out_at": "2026-12-20T18:00:00"})
    assert r.status_code == 201 and r.json()["deduct_hours"] == 2 and r.json()["billable_hours"] is None
    r = client.post("/api/attendance", json={"student_id": s2["id"], "attend_date": "2026-12-20", "status": "absent"})
    assert r.status_code == 201


def test_present_without_check_in_rejected(client, make_student):
    s = make_student()
    r = client.post("/api/attendance", json={"student_id": s["id"], "attend_date": "2026-12-20", "status": "present"})
    assert r.status_code == 422


def test_check_out_before_check_in_rejected(client, make_student):
    s = make_student()
    r = client.post("/api/attendance", json={"student_id": s["id"], "attend_date": "2026-12-20", "status": "present",
                                             "check_in_at": "2026-12-20T17:00:00", "check_out_at": "2026-12-20T16:00:00"})
    assert r.status_code == 422


def test_manual_duplicate_day_rejected(client, make_student):
    s = make_student()
    body = {"student_id": s["id"], "attend_date": "2026-12-20", "status": "absent"}
    assert client.post("/api/attendance", json=body).status_code == 201
    assert client.post("/api/attendance", json=body).status_code == 409


def test_manual_future_rejected(client, make_student):
    s = make_student()
    r = client.post("/api/attendance", json={"student_id": s["id"], "attend_date": "2027-01-05", "status": "absent"})
    assert r.status_code == 422


def test_scan_after_leave_converts_to_present(client, clock, carded_student):
    s, token = carded_student()
    client.post("/api/attendance", json={"student_id": s["id"], "attend_date": "2026-12-21", "status": "leave",
                                         "check_in_at": "2026-12-21T16:00:00", "check_out_at": "2026-12-21T18:00:00"})
    r = scan(client, token).json()
    assert r["action"] == "check_in" and r["attendance"]["status"] == "present"
    edits = client.get(f"/api/attendance/{r['attendance']['id']}/edits").json()
    assert {e["field"] for e in edits} == {"status", "check_in_at"}


# ---------- edit ----------
def _present(client, s, day="2026-12-20", cin="16:00", cout="18:00"):
    r = client.post("/api/attendance", json={"student_id": s["id"], "attend_date": day, "status": "present",
                                             "check_in_at": f"{day}T{cin}:00", "check_out_at": f"{day}T{cout}:00"})
    assert r.status_code == 201, r.text
    return r.json()


def test_edit_reason_is_optional(client, make_student):
    a = _present(client, make_student())
    r = client.patch(f"/api/attendance/{a['id']}", json={"billable_hours": 1})
    assert r.status_code == 200 and r.json()["billable_hours"] == 1


def test_edit_writes_history(client, make_student, admin_user):
    a = _present(client, make_student())
    r = client.patch(f"/api/attendance/{a['id']}", json={
        "check_out_at": "2026-12-20T17:30:00", "note": "เลิกก่อน", "reason": "เด็กสแกนออกช้ากว่าเวลาเลิกจริง",
    })
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["check_out_at"] == "2026-12-20T10:30:00Z"
    assert out["billable_hours"] == 1.5  # recomputed from new times
    assert out["edited"] is True
    edits = client.get(f"/api/attendance/{a['id']}/edits").json()
    by_field = {e["field"]: e for e in edits}
    assert set(by_field) == {"check_out_at", "billable_hours", "note"}
    assert by_field["check_out_at"]["old_value"] == "2026-12-20T11:00:00Z"
    assert by_field["check_out_at"]["new_value"] == "2026-12-20T10:30:00Z"
    assert by_field["billable_hours"]["old_value"] == "2" and by_field["billable_hours"]["new_value"] == "1.5"
    assert all(e["reason"] == "เด็กสแกนออกช้ากว่าเวลาเลิกจริง" for e in edits)
    assert all(e["edited_by"] == admin_user.id and e["edited_by_name"] == "Admin" for e in edits)


def test_edit_explicit_hours_override(client, make_student):
    a = _present(client, make_student())
    r = client.patch(f"/api/attendance/{a['id']}", json={"billable_hours": 1.5, "reason": "ตกลงกับผู้ปกครอง"}).json()
    assert r["billable_hours"] == 1.5 and r["check_out_at"] == a["check_out_at"]


def test_edit_cannot_make_present_without_check_in(client, make_student):
    s = make_student()
    a = client.post("/api/attendance", json={"student_id": s["id"], "attend_date": "2026-12-20", "status": "absent"}).json()
    r = client.patch(f"/api/attendance/{a['id']}", json={"status": "present", "reason": "จริงๆ มาเรียน"})
    assert r.status_code == 422
    r = client.patch(f"/api/attendance/{a['id']}", json={"status": "present", "check_in_at": "2026-12-20T16:00:00", "reason": "จริงๆ มาเรียน"})
    assert r.status_code == 200


def test_edit_no_change_rejected(client, make_student):
    a = _present(client, make_student())
    r = client.patch(f"/api/attendance/{a['id']}", json={"note": None, "reason": "x"})
    assert r.status_code == 422


def test_forgotten_checkout_flag(client, clock, carded_student):
    _, token = carded_student()
    clock.set(2026, 12, 20, 9, 0)
    scan(client, token)  # never scans out
    # same day: not yet flagged
    assert client.get("/api/attendance/forgotten-checkouts").json() == []
    clock.set(2026, 12, 21, 3, 0)
    flagged = client.get("/api/attendance/forgotten-checkouts").json()
    assert len(flagged) == 1 and flagged[0]["forgot_checkout"] is True
    day = client.get("/api/dashboard/day", params={"day": "2026-12-20"}).json()
    assert day["forgot_checkout"] == 1 and day["records"][0]["forgot_checkout"]
    # fixing it clears the flag
    client.patch(f"/api/attendance/{flagged[0]['id']}", json={"check_out_at": "2026-12-20T18:00:00", "reason": "ลืมสแกนออก"})
    assert client.get("/api/attendance/forgotten-checkouts").json() == []
