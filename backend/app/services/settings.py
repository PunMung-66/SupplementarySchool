"""Theme settings chosen by the owner, applied to every user."""

from datetime import datetime

from ..repositories.settings import SettingsRepository
from ..schemas import ThemeIn, ThemeOut

DEFAULT = ThemeOut(primary="#4f46e5", mode="light")


class SettingsService:
    def __init__(self, repo: SettingsRepository):
        self.repo = repo

    def theme(self) -> ThemeOut:
        s = self.repo.all()
        return ThemeOut(primary=s.get("theme_primary", DEFAULT.primary), mode=s.get("theme_mode", DEFAULT.mode))

    def set_theme(self, data: ThemeIn, now: datetime) -> ThemeOut:
        self.repo.put({"theme_primary": data.primary.lower(), "theme_mode": data.mode}, now)
        return self.theme()
