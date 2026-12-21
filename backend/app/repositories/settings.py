from datetime import datetime

from sqlmodel import select

from ..models import AppSetting
from .base import BaseRepository


class SettingsRepository(BaseRepository[AppSetting]):
    model = AppSetting

    def all(self) -> dict[str, str]:
        return {s.key: s.value for s in self.session.exec(select(AppSetting)).all()}

    def put(self, values: dict[str, str], now: datetime) -> None:
        for k, v in values.items():
            row = self.get(k) or AppSetting(key=k, value=v)
            row.value, row.updated_at = v, now
            self.session.add(row)
        self.session.commit()
