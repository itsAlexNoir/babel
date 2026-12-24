import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Enum, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


def utcnow() -> datetime:
    """Naive UTC "now", to the millisecond.

    SQLite has no time zones: every timestamp in the database is UTC. The
    sync merge compares ``updated_at`` between two devices, so it must be UTC
    and finer than a second (CURRENT_TIMESTAMP is neither guaranteed). The
    sync sends milliseconds, so that is the precision kept here: a finer
    value would never equal the copy the other device sends back.
    """
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    return now.replace(microsecond=now.microsecond // 1000 * 1000)


def new_uid() -> str:
    return str(uuid.uuid4())


class BookStatus(str, enum.Enum):
    available = "available"
    borrowed = "borrowed"
    archived = "archived"


class Book(Base):
    __tablename__ = "books"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # Identifies the same book on every device; ``id`` is local to one database.
    uid: Mapped[str] = mapped_column(String(36), nullable=False, unique=True, default=new_uid)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    original_title: Mapped[str | None] = mapped_column(String(500), nullable=True)
    author: Mapped[str] = mapped_column(String(300), nullable=False)
    isbn: Mapped[str | None] = mapped_column(String(17), nullable=True)
    publisher: Mapped[str | None] = mapped_column(String(300), nullable=True)
    original_pub_date: Mapped[str | None] = mapped_column(String(20), nullable=True)
    publishing_date: Mapped[str | None] = mapped_column(String(20), nullable=True)
    edition_date: Mapped[str | None] = mapped_column(String(20), nullable=True)
    language: Mapped[str | None] = mapped_column(String(50), nullable=True)
    original_language: Mapped[str | None] = mapped_column(String(50), nullable=True)
    cover_image_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[BookStatus] = mapped_column(
        Enum(BookStatus), nullable=False, default=BookStatus.available
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    translator: Mapped[str | None] = mapped_column(String(300), nullable=True)
    tags: Mapped[str | None] = mapped_column(String(500), nullable=True)
    borrower_name: Mapped[str | None] = mapped_column(String(300), nullable=True)
    borrowed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Soft delete: the row stays as a tombstone so a sync can tell "deleted" from "never had it".
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow, onupdate=utcnow
    )


class SyncMeta(Base):
    """Key/value settings for sync: this device's id, the last sync time."""

    __tablename__ = "sync_meta"

    key: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
