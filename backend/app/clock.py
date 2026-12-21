from datetime import datetime

from .timeutil import utcnow


def get_now() -> datetime:
    """FastAPI dependency returning the current UTC time (timezone-aware).
    Tests override this to simulate scans at specific moments."""
    return utcnow()
