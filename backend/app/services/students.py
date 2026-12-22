import re
from datetime import datetime
from pathlib import Path

from ..config import settings
from ..errors import Invalid, NotFound
from ..models import Student
from ..repositories.cards import CardRepository
from ..repositories.students import StudentRepository
from ..schemas import CardOut, StudentCreate, StudentOut, StudentUpdate
from .photo_storage import PhotoStorage

REQUIRED = ("nickname", "first_name", "status")


class StudentService:
    def __init__(self, students: StudentRepository, cards: CardRepository, photos: PhotoStorage):
        self.students = students
        self.cards = cards
        self.photos = photos

    def get(self, student_id: int) -> Student:
        s = self.students.get(student_id)
        if s is None:
            raise NotFound("ไม่พบนักเรียน")
        return s

    def next_code(self) -> str:
        prefix = settings.student_code_prefix
        pattern = re.compile(rf"^{re.escape(prefix)}(\d+)$")
        numbers = [int(m.group(1)) for c in self.students.codes_with_prefix(prefix) if (m := pattern.match(c))]
        return f"{prefix}{(max(numbers, default=0) + 1):04d}"

    def search(self, q: str | None, status: str | None) -> list[Student]:
        return self.students.search(q, status)

    def create(self, data: StudentCreate, now: datetime) -> Student:
        s = Student(**data.model_dump(exclude={"packages"}), student_code=self.next_code(), created_at=now, updated_at=now)
        return self.students.save(s)

    def archive(self, student_id: int, owed: float, now: datetime) -> Student:
        """Delete a student: hidden from lists, search and check-in. Every record stays (revenue, teacher pay).
        Not while money is still owed - collect it (or end the course) first."""
        s = self.get(student_id)
        if s.is_archived:
            raise NotFound("ไม่พบนักเรียน")
        if owed > 0:
            raise Invalid(f"ลบไม่ได้: {s.nickname} ยังค้างจ่าย {owed:,.2f} บาท กรุณาเก็บเงินให้ครบ (หรือจบคอร์สแล้วคิดยอด) ก่อนลบ")
        s.is_archived, s.status, s.updated_at = True, "inactive", now
        return self.students.save(s)

    def update(self, student_id: int, data: StudentUpdate, now: datetime) -> Student:
        s = self.get(student_id)
        if s.is_archived:
            raise Invalid("นักเรียนคนนี้ถูกลบแล้ว")
        for k, v in data.model_dump(exclude_unset=True).items():
            if isinstance(v, str):
                v = v.strip() or None
            if k in REQUIRED and v is None:
                continue
            setattr(s, k, v)
        s.updated_at = now
        return self.students.save(s)

    def set_photo(self, student_id: int, data: bytes, now: datetime) -> Student:
        s = self.get(student_id)
        s.photo_path = self.photos.save(s.id, data, s.photo_path)
        s.updated_at = now
        return self.students.save(s)

    def delete_photo(self, student_id: int, now: datetime) -> Student:
        s = self.get(student_id)
        self.photos.delete(s.photo_path)
        s.photo_path = None
        s.updated_at = now
        return self.students.save(s)

    def photo_file(self, student_id: int) -> Path:
        p = self.photos.path(self.get(student_id).photo_path)
        if p is None:
            raise NotFound("ไม่มีรูป")
        return p

    def to_out(self, student: Student) -> StudentOut:
        card = self.cards.active_for(student.id)
        out = StudentOut.model_validate(student)
        out.has_photo = bool(student.photo_path)
        if student.photo_path:
            out.photo_url = f"/api/students/{student.id}/photo?v={Path(student.photo_path).stem}"
        out.active_card = CardOut.model_validate(card) if card else None
        return out
