"""Look & feel chosen by the owner, applied to every user: theme colours and the school logo."""

from datetime import datetime

from ..config import settings
from ..repositories.settings import SettingsRepository
from decimal import Decimal

from ..schemas import SchoolSettingsIn, SchoolSettingsOut, ThemeIn, ThemeOut
from .logo_storage import LogoStorage

DEFAULT = ThemeOut(primary="#4f46e5", mode="light")
DEFAULT_VISIT_RATE = Decimal(250)  # baht per hour for pay-per-visit, like the paper notebook


class SettingsService:
    def __init__(self, repo: SettingsRepository, logo: LogoStorage | None = None):
        self.repo = repo
        self.logo = logo or LogoStorage()

    def theme(self) -> ThemeOut:
        s = self.repo.all()
        logo_url = f"/api/settings/logo?v={s.get('logo_version', '0')}" if self.logo.path() else None
        return ThemeOut(primary=s.get("theme_primary", DEFAULT.primary), mode=s.get("theme_mode", DEFAULT.mode),
                        logo_url=logo_url, school_name=settings.school_name)

    def set_theme(self, data: ThemeIn, now: datetime) -> ThemeOut:
        self.repo.put({"theme_primary": data.primary.lower(), "theme_mode": data.mode}, now)
        return self.theme()

    def visit_rate(self) -> Decimal:
        return Decimal(self.repo.all().get("visit_rate", DEFAULT_VISIT_RATE))

    def school(self) -> SchoolSettingsOut:
        return SchoolSettingsOut(visit_rate=float(self.visit_rate()))

    def set_school(self, data: SchoolSettingsIn, now: datetime) -> SchoolSettingsOut:
        self.repo.put({"visit_rate": str(data.visit_rate.quantize(Decimal("0.01")))}, now)
        return self.school()

    def set_logo(self, data: bytes, filename: str, now: datetime) -> ThemeOut:
        self.logo.save(data, filename)
        self.repo.put({"logo_version": str(int(now.timestamp()))}, now)  # new URL so browsers reload it
        return self.theme()

    def delete_logo(self, now: datetime) -> ThemeOut:
        self.logo.delete()
        return self.theme()
