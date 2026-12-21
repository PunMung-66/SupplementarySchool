from sqlmodel import select

from ..models import StaffUser
from .base import BaseRepository


class UserRepository(BaseRepository[StaffUser]):
    model = StaffUser

    def by_username(self, username: str) -> StaffUser | None:
        return self.session.exec(select(StaffUser).where(StaffUser.username == username)).first()

    def list_all(self) -> list[StaffUser]:
        return list(self.session.exec(select(StaffUser).order_by(StaffUser.id)).all())
