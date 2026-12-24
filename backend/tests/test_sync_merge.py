"""The merge rules, on in-memory databases."""

from datetime import datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import Book, utcnow
from app.sync.merge import format_ts, merge_books, parse_ts, referenced_covers, to_wire


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


def make(db, uid, title="T", author="A", updated="2026-01-01T00:00:00.000Z", **kw):
    book = Book(uid=uid, title=title, author=author, created_at=parse_ts(updated), updated_at=parse_ts(updated), **kw)
    db.add(book)
    db.commit()
    return book


def wire(uid, title="T", author="A", updated="2026-01-01T00:00:00.000Z", **kw):
    base = {
        "uid": uid, "title": title, "author": author, "status": "available",
        "created_at": updated, "updated_at": updated,
    }
    base.update(kw)
    return base


def by_uid(result):
    return {b["uid"]: b for b in result.books}


def test_timestamp_round_trip():
    ts = parse_ts("2026-12-24T14:07:28.570Z")
    assert ts == datetime(2026, 12, 24, 14, 7, 28, 570000)
    assert format_ts(ts) == "2026-12-24T14:07:28.570Z"
    assert parse_ts("2026-12-24 14:07:28") == datetime(2026, 12, 24, 14, 7, 28)
    assert parse_ts("2026-12-24T16:07:28+02:00") == datetime(2026, 12, 24, 14, 7, 28)
    assert parse_ts(None) is None


def test_new_books_from_the_phone_are_added(db):
    result = merge_books(db, [wire("p1", title="Phone book")])
    assert db.query(Book).filter_by(uid="p1").one().title == "Phone book"
    assert result.here.added == 1 and result.there.added == 0


def test_books_only_here_go_to_the_phone(db):
    make(db, "m1")
    result = merge_books(db, [])
    assert "m1" in by_uid(result)
    assert result.there.added == 1


def test_newer_edit_wins_both_ways(db):
    make(db, "a", title="mac old", updated="2026-01-01T00:00:00.000Z")
    make(db, "b", title="mac new", updated="2026-03-01T00:00:00.000Z")
    result = merge_books(db, [
        wire("a", title="phone new", updated="2026-02-01T00:00:00.000Z"),
        wire("b", title="phone old", updated="2026-02-01T00:00:00.000Z"),
    ])
    merged = by_uid(result)
    assert merged["a"]["title"] == "phone new"
    assert merged["b"]["title"] == "mac new"
    assert (result.here.updated, result.there.updated) == (1, 1)


def test_equal_timestamps_keep_this_device(db):
    make(db, "a", title="mac")
    result = merge_books(db, [wire("a", title="phone")])
    assert by_uid(result)["a"]["title"] == "mac"


def test_deletion_propagates_and_is_not_resurrected(db):
    make(db, "a", updated="2026-01-01T00:00:00.000Z")
    deleted = wire("a", updated="2026-02-01T00:00:00.000Z", deleted_at="2026-02-01T00:00:00.000Z")
    result = merge_books(db, [deleted])
    assert result.here.deleted == 1
    assert db.query(Book).filter_by(uid="a").one().deleted_at is not None
    # the old live copy comes back from the phone later: the deletion is newer, so it stays deleted
    again = merge_books(db, [wire("a", updated="2026-01-15T00:00:00.000Z")])
    assert by_uid(again)["a"]["deleted_at"] is not None
    assert again.there.deleted == 1


def test_edit_after_deletion_brings_the_book_back(db):
    make(db, "a", updated="2026-01-01T00:00:00.000Z", deleted_at=parse_ts("2026-01-01T00:00:00.000Z"))
    result = merge_books(db, [wire("a", title="back", updated="2026-02-01T00:00:00.000Z")])
    assert by_uid(result)["a"]["deleted_at"] is None
    assert result.here.added == 1


def test_updated_at_of_the_winner_is_kept(db):
    make(db, "a", updated="2026-01-01T00:00:00.000Z")
    merge_books(db, [wire("a", title="x", updated="2026-02-01T12:30:00.250Z")])
    assert format_ts(db.query(Book).filter_by(uid="a").one().updated_at) == "2026-02-01T12:30:00.250Z"


def test_first_sync_matches_the_same_book_typed_twice(db):
    make(db, "mac-1", title="Cien años de soledad", author="García Márquez", isbn="9780307474728")
    make(db, "mac-2", title="El Aleph", author="Borges")
    result = merge_books(
        db,
        [
            wire("ph-1", title="otro título", author="x", isbn="978-0-307-47472-8"),  # by ISBN
            wire("ph-2", title="EL ALEPH ", author="borges"),  # by title + author
            wire("ph-3", title="Only phone"),
        ],
        match_duplicates=True,
    )
    uids = set(by_uid(result))
    assert uids == {"mac-1", "mac-2", "ph-3"}
    assert result.matched_duplicates == 2
    assert db.query(Book).count() == 3


def test_no_duplicate_matching_after_the_first_sync(db):
    make(db, "mac-1", title="El Aleph", author="Borges")
    result = merge_books(db, [wire("ph-1", title="El Aleph", author="Borges")], match_duplicates=False)
    assert db.query(Book).count() == 2 and result.matched_duplicates == 0


def test_tombstone_for_an_unknown_book_is_kept_but_not_counted(db):
    result = merge_books(db, [wire("gone", deleted_at="2026-01-01T00:00:00.000Z")])
    assert result.here.added == 0
    assert by_uid(result)["gone"]["deleted_at"] is not None


def test_bad_remote_values_do_not_break_the_merge(db):
    merge_books(db, [wire("x", title=None, author=None, status="nonsense")])
    book = db.query(Book).filter_by(uid="x").one()
    assert (book.title, book.author, book.status.value) == ("", "", "available")


def test_referenced_covers_only_counts_live_hashed_books():
    h = "a" * 64
    books = [
        {"cover_image_path": f"covers/{h}.jpg"},
        {"cover_image_path": f"covers/{'b' * 64}.png", "deleted_at": "2026-01-01T00:00:00.000Z"},
        {"cover_image_path": "covers/12.jpg"},
        {"cover_image_path": None},
    ]
    assert referenced_covers(books) == {f"{h}.jpg"}


def test_to_wire_round_trip(db):
    book = make(db, "w", title="Ω", status="borrowed" if False else "available")
    w = to_wire(book)
    assert w["updated_at"].endswith("Z") and w["uid"] == "w"
    result = merge_books(db, [w])
    assert by_uid(result)["w"] == w


def test_microseconds_from_older_rows_do_not_look_like_changes(db):
    """A row edited before sub-second times were trimmed must not be re-sent forever."""
    book = make(db, "a", updated="2026-01-01T00:00:00.000Z")
    book.updated_at = datetime(2026, 5, 5, 10, 0, 0, 123456)
    db.commit()
    first = merge_books(db, [])
    echoed = by_uid(first)["a"]  # what the phone stores: the wire form, to the millisecond
    assert echoed["updated_at"] == "2026-05-05T10:00:00.123Z"
    second = merge_books(db, [echoed])
    assert (second.here.updated, second.there.updated) == (0, 0)


def test_new_timestamps_are_whole_milliseconds():
    from app.models import utcnow

    assert utcnow().microsecond % 1000 == 0
