"""Simple text search used by list endpoints (`?q=`): every word must appear in one of the fields."""

from collections.abc import Iterable
from typing import TypeVar

T = TypeVar("T")


def matches(q: str | None, *values: object) -> bool:
    if not q or not q.strip():
        return True
    hay = " ".join(str(v) for v in values if v is not None).casefold()
    return all(word in hay for word in q.casefold().split())


def search(items: Iterable[T], q: str | None, *attrs: str) -> list[T]:
    return [it for it in items if matches(q, *(getattr(it, a, None) for a in attrs))]
