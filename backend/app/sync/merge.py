"""Merge two catalogues book by book.

A device sends every book it has, deleted ones included (a deleted book is a
"tombstone": ``deleted_at`` is set). Books are matched by ``uid``; for each
one the newest ``updated_at`` wins, a deletion counting as a change like any
other. Equal timestamps keep this device's copy.

The same rules are never implemented on the phone: it only sends its books
and saves what comes back (see frontend/src/lib/backend/local/sync.ts).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy.orm import Session

from ..isbn import is_valid_isbn, normalize_isbn
from ..models import Book, BookStatus, utcnow
from ..services.covers import HASHED_RE

TEXT_FIELDS = [
    "title",
    "original_title",
    "author",
    "isbn",
    "publisher",
    "original_pub_date",
    "publishing_date",
    "edition_date",
    "language",
    "original_language",
    "cover_image_path",
    "notes",
    "translator",
    "tags",
    "borrower_name",
]
DATE_FIELDS = ["borrowed_at", "archived_at", "deleted_at", "created_at", "updated_at"]
WIRE_FIELDS = ["uid", *TEXT_FIELDS, "status", *DATE_FIELDS]


def parse_ts(value: str | None) -> datetime | None:
    """Parse an ISO timestamp into naive UTC. None/empty -> None."""
    if not value:
        return None
    text = value.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1]
    # Python 3.12 parses "+00:00" offsets, but databases and phones only send UTC.
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is not None:
        from datetime import timezone

        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def format_ts(value: datetime | None) -> str | None:
    """Naive UTC datetime -> ``2026-12-24T14:07:28.570Z``."""
    if value is None:
        return None
    return value.isoformat(timespec="milliseconds") + "Z"


def _ms(value: datetime) -> datetime:
    """Drop sub-millisecond digits (older rows may have microseconds; the wire format does not)."""
    return value.replace(microsecond=value.microsecond // 1000 * 1000)


def to_wire(book: Book) -> dict:
    out: dict = {"uid": book.uid}
    for name in TEXT_FIELDS:
        out[name] = getattr(book, name)
    out["status"] = book.status.value
    for name in DATE_FIELDS:
        out[name] = format_ts(getattr(book, name))
    return out


def _apply(book: Book, wire: dict) -> None:
    for name in TEXT_FIELDS:
        value = wire.get(name)
        setattr(book, name, value if value != "" else None)
    # title and author are NOT NULL in the database.
    book.title = wire.get("title") or ""
    book.author = wire.get("author") or ""
    try:
        book.status = BookStatus(wire.get("status") or "available")
    except ValueError:
        book.status = BookStatus.available
    for name in DATE_FIELDS:
        setattr(book, name, parse_ts(wire.get(name)))
    if book.created_at is None:
        book.created_at = utcnow()
    if book.updated_at is None:
        book.updated_at = book.created_at


def _fold(text: str | None) -> str:
    """Lowercase, no accents, single spaces: for matching the same book typed twice."""
    if not text:
        return ""
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", stripped.lower()).strip()


def _valid_isbn(value: str | None) -> str | None:
    if not value:
        return None
    isbn = normalize_isbn(value)
    return isbn if is_valid_isbn(isbn) else None


@dataclass
class Counts:
    added: int = 0
    updated: int = 0
    deleted: int = 0

    def as_dict(self) -> dict:
        return {"added": self.added, "updated": self.updated, "deleted": self.deleted}


@dataclass
class MergeResult:
    books: list[dict] = field(default_factory=list)
    here: Counts = field(default_factory=Counts)  # what changed on this device
    there: Counts = field(default_factory=Counts)  # what changes on the other device
    matched_duplicates: int = 0


def _match_duplicates(local: dict[str, Book], remote: dict[str, dict]) -> int:
    """Give a remote book the uid of the same book here, when they were typed in twice.

    Used on the first sync of a pair of devices that both already had books.
    Matches by ISBN, else by title + author; each local book matches once.
    """
    local_only = [b for uid, b in local.items() if uid not in remote and b.deleted_at is None]
    by_isbn: dict[str, Book] = {}
    by_title: dict[tuple[str, str], Book] = {}
    for b in local_only:
        if isbn := _valid_isbn(b.isbn):
            by_isbn.setdefault(isbn, b)
        by_title.setdefault((_fold(b.title), _fold(b.author)), b)

    used: set[str] = set()
    renames: dict[str, str] = {}
    for uid, wire in remote.items():
        if uid in local or wire.get("deleted_at"):
            continue
        match = None
        if isbn := _valid_isbn(wire.get("isbn")):
            match = by_isbn.get(isbn)
        if match is None:
            match = by_title.get((_fold(wire.get("title")), _fold(wire.get("author"))))
        if match is not None and match.uid not in used:
            used.add(match.uid)
            renames[uid] = match.uid
    for old, new in renames.items():
        wire = remote.pop(old)
        wire["uid"] = new
        remote[new] = wire
    return len(renames)


def merge_books(db: Session, remote_books: list[dict], *, match_duplicates: bool = False) -> MergeResult:
    """Merge ``remote_books`` into the database and return the merged catalogue.

    Commits. ``here`` counts changes made to this database, ``there`` the
    changes the other device will get when it saves the returned books.
    """
    result = MergeResult()
    local = {b.uid: b for b in db.query(Book).all()}
    remote = {w["uid"]: dict(w) for w in remote_books if w.get("uid")}

    if match_duplicates:
        result.matched_duplicates = _match_duplicates(local, remote)

    for uid, wire in remote.items():
        mine = local.get(uid)
        theirs_ts = parse_ts(wire.get("updated_at")) or datetime.min
        if mine is None:
            book = Book(uid=uid)
            _apply(book, wire)
            db.add(book)
            local[uid] = book
            if book.deleted_at is None:
                result.here.added += 1
            continue
        mine_ts = _ms(mine.updated_at)
        if theirs_ts > mine_ts:
            was_deleted = mine.deleted_at is not None
            _apply(mine, wire)
            if mine.deleted_at is not None and not was_deleted:
                result.here.deleted += 1
            elif mine.deleted_at is None and was_deleted:
                result.here.added += 1
            else:
                result.here.updated += 1
        elif theirs_ts < mine_ts:
            if mine.deleted_at is not None and not wire.get("deleted_at"):
                result.there.deleted += 1
            elif mine.deleted_at is None and wire.get("deleted_at"):
                result.there.added += 1
            else:
                result.there.updated += 1

    for uid, book in local.items():
        if uid not in remote and book.deleted_at is None:
            result.there.added += 1

    db.commit()
    result.books = [to_wire(b) for b in local.values()]
    return result


def referenced_covers(books: list[dict]) -> set[str]:
    """Cover names (``<sha256>.<ext>``) that live books point to."""
    names = set()
    for wire in books:
        path = wire.get("cover_image_path")
        if path and not wire.get("deleted_at") and HASHED_RE.match(path):
            names.add(path.split("/", 1)[1])
    return names
