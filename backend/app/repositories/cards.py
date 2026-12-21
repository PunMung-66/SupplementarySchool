from sqlmodel import col, select

from ..models import StudentCard
from .base import BaseRepository


class CardRepository(BaseRepository[StudentCard]):
    model = StudentCard

    def active_for(self, student_id: int) -> StudentCard | None:
        return self.session.exec(select(StudentCard).where(
            StudentCard.student_id == student_id, col(StudentCard.revoked_at).is_(None)
        )).first()

    def all_active_for(self, student_id: int) -> list[StudentCard]:
        return list(self.session.exec(select(StudentCard).where(
            StudentCard.student_id == student_id, col(StudentCard.revoked_at).is_(None)
        )).all())

    def by_token(self, token: str) -> StudentCard | None:
        return self.session.exec(select(StudentCard).where(StudentCard.qr_token == token)).first()

    def history(self, student_id: int) -> list[StudentCard]:
        return list(self.session.exec(
            select(StudentCard).where(StudentCard.student_id == student_id).order_by(col(StudentCard.id).desc())
        ).all())
