import pytest


@pytest.mark.parametrize("method,path", [
    ("get", "/api/students"),
    ("post", "/api/scan"),
    ("get", "/api/dashboard/today"),
    ("get", "/api/dashboard/month?year=2026&month=12"),
    ("get", "/api/attendance?day=2026-12-21"),
    ("get", "/api/auth/me"),
])
def test_endpoints_require_auth(anon, method, path):
    r = getattr(anon, method)(path, **({"json": {"qr_token": "x"}} if method == "post" else {}))
    assert r.status_code == 401


def test_login_wrong_password(anon, admin_user):
    r = anon.post("/api/auth/login", json={"username": "admin", "password": "nope"})
    assert r.status_code == 401


def test_login_sets_cookie_and_me_works(anon, admin_user):
    r = anon.post("/api/auth/login", json={"username": "admin", "password": "secret123"})
    assert r.status_code == 200
    assert "km_session" in r.cookies
    me = anon.get("/api/auth/me")  # cookie auth
    assert me.status_code == 200 and me.json()["username"] == "admin"
    anon.post("/api/auth/logout")
    anon.cookies.clear()
    assert anon.get("/api/auth/me").status_code == 401


def test_password_is_hashed(session, admin_user):
    assert admin_user.password_hash.startswith("$argon2")
    assert "secret123" not in admin_user.password_hash


def test_invalid_token_rejected(anon):
    r = anon.get("/api/students", headers={"Authorization": "Bearer garbage"})
    assert r.status_code == 401


def test_staff_can_use_but_teacher_cannot(app, make_user):
    from fastapi.testclient import TestClient
    make_user("staff1", "staff")
    make_user("teacher1", "teacher")
    for name, expected in (("staff1", 200), ("teacher1", 403)):
        c = TestClient(app)
        assert c.post("/api/auth/login", json={"username": name, "password": "secret123"}).status_code == 200
        assert c.get("/api/students").status_code == expected


def test_only_admin_manages_users(app, client, make_user):
    from fastapi.testclient import TestClient
    r = client.post("/api/users", json={"username": "newstaff", "password": "pass1234", "display_name": "N", "role": "staff"})
    assert r.status_code == 201
    c = TestClient(app)
    c.post("/api/auth/login", json={"username": "newstaff", "password": "pass1234"})
    assert c.get("/api/users").status_code == 403


def test_inactive_user_cannot_login(client, anon):
    r = client.post("/api/users", json={"username": "gone", "password": "pass1234", "display_name": "G"})
    client.patch(f"/api/users/{r.json()['id']}", json={"is_active": False})
    assert anon.post("/api/auth/login", json={"username": "gone", "password": "pass1234"}).status_code == 401
