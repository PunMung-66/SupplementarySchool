from typing import Generic, TypeVar

from sqlmodel import Session, SQLModel

T = TypeVar("T", bound=SQLModel)


class BaseRepository(Generic[T]):
    model: type[T]

    def __init__(self, session: Session):
        self.session = session

    def get(self, id_: int) -> T | None:
        return self.session.get(self.model, id_)

    def add(self, obj: SQLModel) -> None:
        self.session.add(obj)

    def save(self, obj: T) -> T:
        """Add, commit and refresh one object."""
        self.session.add(obj)
        self.session.commit()
        self.session.refresh(obj)
        return obj

    def commit(self) -> None:
        self.session.commit()

    def refresh(self, obj: SQLModel) -> None:
        self.session.refresh(obj)

    def flush(self) -> None:
        """Send pending inserts so new rows get their ids (no commit)."""
        self.session.flush()
