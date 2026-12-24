"""Service-layer tests without HTTP: services are built from repositories directly,
and a fake repository shows they can be unit-tested in isolation."""
from datetime import datetime, timedelta, timezone

import pytest

from app.errors import Conflict, Gone, NotFound
from app.models import Student, StudentCard
from app.repositories.attendance import AttendanceRepository
from app.repositories.cards import CardRepository
from app.repositories.students import StudentRepository
from app.services.attendance import AttendanceService
from app.services.cards import CardService
from app.services.photo_storage import PhotoStorage
from app.services.students import StudentService
from app.services.quota import QuotaService
from app.repositories.enrollments import EnrollmentRepository
from app.repositories.courses import CourseRepository
from app.schemas import ManualAttendanceIn

NOW = datetime(2026, 12, 21, 9, 0, tzinfo=timezone.utc)


@pytest.fixture
def svcs(session, admin_user, tmp_path):
    students, cards, att = StudentRepository(session), CardRepository(session), AttendanceRepository(session)
    photos = PhotoStorage(tmp_path / "photos")
    return (StudentService(students, cards, photos), CardService(students, cards, photos),
            AttendanceService(att, students, cards, QuotaService(EnrollmentRepository(session), CourseRepository(session), students)), admin_user.id)


def test_scan_flow_via_services(svcs):
    student_svc, card_svc, att_svc, uid = svcs
    from app.schemas import StudentCreate
    s = student_svc.create(StudentCreate(nickname="มิว", first_name="ก"), NOW)
    card = card_svc.issue(s.id, uid, NOW)
    assert att_svc.scan(card.qr_token, uid, NOW)[0] == "check_in"
    action, _, _, rec, _ = att_svc.scan(card.qr_token, uid, NOW + timedelta(hours=2, minutes=10))
    assert action == "check_out" and float(rec.billable_hours) == 2.0
    with pytest.raises(Conflict):  # the same student at the same time twice
        att_svc.manual_checkin(ManualAttendanceIn(student_id=s.id, attend_date=rec.attend_date, status="present",
                                                  check_in_at=NOW + timedelta(hours=1)), uid, NOW)


def test_reissue_then_old_token_gone(svcs):
    student_svc, card_svc, att_svc, uid = svcs
    from app.schemas import StudentCreate
    s = student_svc.create(StudentCreate(nickname="a", first_name="b"), NOW)
    old = card_svc.issue(s.id, uid, NOW)
    card_svc.issue(s.id, uid, NOW)
    with pytest.raises(Gone):
        att_svc.scan(old.qr_token, uid, NOW)
    with pytest.raises(NotFound):
        att_svc.scan("nope", uid, NOW)


class FakeStudentRepo:
    def __init__(self, codes):
        self._codes = codes

    def codes_with_prefix(self, prefix):
        return [c for c in self._codes if c.startswith(prefix)]


def test_next_code_with_fake_repository():
    svc = StudentService(FakeStudentRepo(["KM-0007", "KM-0012", "OLD-9999", "KM-abc"]), None, None)  # type: ignore[arg-type]
    assert svc.next_code() == "KM-0013"


class FakeCardRepo:
    def __init__(self, card):
        self.card = card

    def by_token(self, token):
        return self.card if token == self.card.qr_token else None


def test_scan_revoked_with_fakes():
    card = StudentCard(id=1, student_id=1, qr_token="t", issued_by=1, issued_at=NOW, revoked_at=NOW)
    svc = AttendanceService(None, None, FakeCardRepo(card), None)  # type: ignore[arg-type]
    with pytest.raises(Gone):
        svc.scan("t", 1, NOW)
    _ = Student  # keep import for readability
