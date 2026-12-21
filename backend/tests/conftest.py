from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel

from app.security import hash_password
from app.clock import get_now
from app.config import settings
from app.db import get_session, make_engine
from app.main import create_app
from app.models import StaffUser


class Clock:
    """Controllable 'now' for tests (UTC)."""

    def __init__(self):
        self.now = datetime(2026, 12, 21, 3, 0, tzinfo=timezone.utc)  # 10:00 Bangkok

    def set(self, *args):
        self.now = datetime(*args, tzinfo=timezone.utc)

    def advance(self, **kw):
        from datetime import timedelta
        self.now = self.now + timedelta(**kw)


@pytest.fixture
def engine(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path / "data")
    monkeypatch.setattr(settings, "duplicate_scan_seconds", 60)
    eng = make_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    SQLModel.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture
def session(engine):
    with Session(engine) as s:
        yield s


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def app(engine, clock):
    app = create_app()

    def _session():
        with Session(engine) as s:
            yield s

    app.dependency_overrides[get_session] = _session
    app.dependency_overrides[get_now] = lambda: clock.now
    return app


def _make_user(engine, username, role, password="secret123"):
    with Session(engine) as s:
        u = StaffUser(username=username, password_hash=hash_password(password), display_name=username.title(), role=role)
        s.add(u)
        s.commit()
        s.refresh(u)
        return u


@pytest.fixture
def anon(app):
    return TestClient(app)


@pytest.fixture
def admin_user(engine):
    return _make_user(engine, "admin", "admin")


@pytest.fixture
def client(app, admin_user):
    c = TestClient(app)
    r = c.post("/api/auth/login", json={"username": "admin", "password": "secret123"})
    assert r.status_code == 200, r.text
    c.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return c


@pytest.fixture
def make_user(engine):
    return lambda username, role: _make_user(engine, username, role)


@pytest.fixture
def make_student(client):
    def _make(nickname="มิว", first_name="สมหญิง", last_name="ใจดี", **kw):
        r = client.post("/api/students", json={"nickname": nickname, "first_name": first_name, "last_name": last_name, **kw})
        assert r.status_code == 201, r.text
        return r.json()
    return _make


@pytest.fixture
def carded_student(client, make_student):
    """A student with an issued card; returns (student, qr_token)."""
    def _make(**kw):
        s = make_student(**kw)
        r = client.post(f"/api/students/{s['id']}/card")
        assert r.status_code == 201, r.text
        return s, r.json()["qr_token"]
    return _make


@pytest.fixture
def make_course(client):
    def _make(name="คณิต 10 ครั้ง", unit="session", amount=10, price=3000, **kw):
        r = client.post("/api/courses", json={"name": name, "price": price, "quota_unit": unit, "quota_amount": amount, **kw})
        assert r.status_code == 201, r.text
        return r.json()
    return _make


@pytest.fixture
def sell(client):
    def _sell(student_id, course_id, **kw):
        r = client.post(f"/api/students/{student_id}/enrollments", json={"course_id": course_id, **kw})
        assert r.status_code == 201, r.text
        return r.json()
    return _sell


# ---------- phase 3 helpers ----------
@pytest.fixture
def teacher(client):
    def _make(name="หมวย", **kw):
        r = client.post("/api/teachers", json={"name": name, "pay_type": "hour", "pay_rate": 300, **kw})
        assert r.status_code == 201, r.text
        return r.json()
    return _make


@pytest.fixture
def room(client):
    def _make(name="ห้อง A", capacity=8):
        r = client.post("/api/rooms", json={"name": name, "capacity": capacity})
        assert r.status_code == 201, r.text
        return r.json()
    return _make


@pytest.fixture
def make_class(client, make_course):
    def _make(teacher_id, weekday=0, start="16:00", end="18:00", course_id=None, room_id=None,
              start_date="2026-12-01", end_date=None, name=None):
        course_id = course_id or make_course()["id"]
        r = client.post("/api/classes", json={
            "course_id": course_id, "teacher_id": teacher_id, "room_id": room_id, "weekday": weekday,
            "start_time": start, "end_time": end, "start_date": start_date, "end_date": end_date, "name": name,
        })
        assert r.status_code == 201, r.text
        return r.json()
    return _make
