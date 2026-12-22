def _present(client, sid, day, cin="16:00", cout="18:00"):
    r = client.post("/api/attendance", json={"student_id": sid, "attend_date": day, "status": "present",
                                             "check_in_at": f"{day}T{cin}:00", "check_out_at": f"{day}T{cout}:00"})
    assert r.status_code == 201, r.text


def test_month_and_day_counts(client, make_student):
    a, b, c = (make_student(nickname=n)["id"] for n in ("a", "b", "c"))
    _present(client, a, "2026-12-01")
    _present(client, b, "2026-12-01")
    client.post("/api/attendance", json={"student_id": c, "attend_date": "2026-12-01", "status": "leave",
                                         "check_in_at": "2026-12-01T16:00:00", "check_out_at": "2026-12-01T17:00:00"})
    _present(client, a, "2026-12-05")
    _present(client, a, "2026-11-30")  # previous month, excluded

    m = client.get("/api/dashboard/month", params={"year": 2026, "month": 12}).json()
    assert len(m["days"]) == 31
    days = {d["date"]: d for d in m["days"]}
    assert days["2026-12-01"]["present"] == 2 and days["2026-12-01"]["leave"] == 1
    assert days["2026-12-05"]["present"] == 1
    assert days["2026-12-02"]["present"] == 0
    assert m["total_present"] == 3

    d = client.get("/api/dashboard/day", params={"day": "2026-12-01"}).json()
    assert d["present"] == 2 and d["leave"] == 1 and len(d["records"]) == 3
    assert {r["student_nickname"] for r in d["records"]} == {"a", "b", "c"}


def test_student_month_history(client, make_student):
    a = make_student(nickname="a")["id"]
    _present(client, a, "2026-12-01", "16:00", "18:00")  # 2h
    _present(client, a, "2026-12-03", "16:00", "17:30")  # 1.5h
    client.post("/api/attendance", json={"student_id": a, "attend_date": "2026-12-08", "status": "absent"})
    _present(client, a, "2026-11-20")
    r = client.get(f"/api/dashboard/student/{a}", params={"year": 2026, "month": 12}).json()
    assert r["days_present"] == 2
    assert r["total_hours"] == 3.5
    assert [x["attend_date"] for x in r["records"]] == ["2026-12-01", "2026-12-03", "2026-12-08"]


def test_today_summary(client, clock, carded_student):
    _, t1 = carded_student(nickname="a")
    _, t2 = carded_student(nickname="b")
    clock.set(2026, 12, 21, 8, 0)
    client.post("/api/scan", json={"qr_token": t1})
    client.post("/api/scan", json={"qr_token": t2})
    r = client.get("/api/dashboard/today").json()
    assert r["date"] == "2026-12-21" and r["present"] == 2


def test_month_validation(client):
    assert client.get("/api/dashboard/month", params={"year": 2026, "month": 13}).status_code == 422
