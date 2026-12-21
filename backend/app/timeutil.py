"""Time helpers. All datetimes are timezone-aware UTC in Python and stored as UTC
in the database (SQLModel's UTCDateTime type; portable to Postgres timestamptz).
Business dates (attend_date) use the school's local timezone (Asia/Bangkok)."""

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from .config import settings


def local_tz() -> ZoneInfo:
    return ZoneInfo(settings.timezone)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def to_utc(dt: datetime) -> datetime:
    """Naive input is interpreted as school-local (Bangkok) time."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=local_tz())
    return dt.astimezone(timezone.utc)


def to_local(dt: datetime) -> datetime:
    return to_utc(dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).astimezone(local_tz())


def local_date(dt: datetime) -> date:
    return to_local(dt).date()


def iso_utc(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def thai_date(d: date | datetime | None) -> str:
    """DD/MM/YYYY with the Buddhist year (พ.ศ.), the one date format shown to people: 21/12/2569."""
    if d is None:
        return ""
    if isinstance(d, datetime):
        d = local_date(d)
    return f"{d.day:02d}/{d.month:02d}/{d.year + 543}"
