from sqlmodel import col, select

from ..models import StaffUser
from .base import BaseRepository


class UserRepository(BaseRepository[StaffUser]):
    model = StaffUser

    def active_admin_count(self) -> int:
        return len(self.session.exec(
            select(StaffUser).where(StaffUser.role == "admin", col(StaffUser.is_active).is_(True))
        ).all())

    def by_username(self, username: str) -> StaffUser | None:
        return self.session.exec(select(StaffUser).where(StaffUser.username == username)).first()

    def list_all(self) -> list[StaffUser]:
        return list(self.session.exec(select(StaffUser).order_by(StaffUser.id)).all())
