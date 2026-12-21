import secrets
from datetime import datetime

from ..errors import NotFound
from ..models import Student, StudentCard
from ..repositories.cards import CardRepository
from ..repositories.students import StudentRepository
from . import card_render
from .photo_storage import PhotoStorage


class CardService:
    def __init__(self, students: StudentRepository, cards: CardRepository, photos: PhotoStorage):
        self.students = students
        self.cards = cards
        self.photos = photos

    def _student(self, student_id: int) -> Student:
        s = self.students.get(student_id)
        if s is None:
            raise NotFound("ไม่พบนักเรียน")
        return s

    def issue(self, student_id: int, issued_by: int, now: datetime) -> StudentCard:
        """Issue a new card. Rule: at most one active card per student, so any
        active card is revoked first (reissue after a lost card)."""
        student = self._student(student_id)
        for old in self.cards.all_active_for(student.id):
            old.revoked_at = now
            self.cards.add(old)
        card = StudentCard(student_id=student.id, qr_token=secrets.token_urlsafe(24), issued_at=now, issued_by=issued_by)
        return self.cards.save(card)

    def history(self, student_id: int) -> list[StudentCard]:
        self._student(student_id)
        return self.cards.history(student_id)

    def preview_png(self, student_id: int) -> bytes:
        s = self._student(student_id)
        card = self.cards.active_for(s.id)
        return card_render.card_png(s, card.qr_token if card else None, self.photos.path(s.photo_path))

    def qr_png(self, student_id: int) -> bytes:
        card = self.cards.active_for(self._student(student_id).id)
        if card is None:
            raise NotFound("นักเรียนยังไม่มีบัตร")
        return card_render.qr_png(card.qr_token)

    def pdf(self, student_ids: list[int], issued_by: int, now: datetime) -> bytes:
        """PDF sheet for the given students; students without an active card get one issued."""
        items = []
        for sid in student_ids:
            s = self._student(sid)
            card = self.cards.active_for(s.id) or self.issue(s.id, issued_by, now)
            items.append((s, card.qr_token, self.photos.path(s.photo_path)))
        return card_render.cards_pdf(items)
