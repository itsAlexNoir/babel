
from fastapi import APIRouter, Depends, Query, UploadFile
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..database import UPLOAD_DIR, get_db
from ..isbn import isbn_search_term
from ..errors import api_error
from ..models import Book, BookStatus, utcnow
from ..schemas import BookCreate, BookResponse, BookStats, BookUpdate, BorrowRequest, CountItem, LibraryStats, StatusUpdate
from ..services.cover_service import fetch_cover_from_openlibrary
from ..services.covers import CONTENT_TYPES, store_cover

router = APIRouter(prefix="/api/books", tags=["books"])



def live(db: Session):
    """Query over the books that are not deleted (deleted ones stay as tombstones for sync)."""
    return db.query(Book).filter(Book.deleted_at.is_(None))


def get_live(db: Session, book_id: int) -> Book:
    book = db.get(Book, book_id)
    if not book or book.deleted_at is not None:
        raise api_error(404, "book_not_found")
    return book


@router.get("/stats", response_model=BookStats)
def get_stats(db: Session = Depends(get_db)):
    total = live(db).count()
    available = live(db).filter(Book.status == BookStatus.available).count()
    borrowed = live(db).filter(Book.status == BookStatus.borrowed).count()
    archived = live(db).filter(Book.status == BookStatus.archived).count()
    return BookStats(total=total, available=available, borrowed=borrowed, archived=archived)


@router.get("/library-stats", response_model=LibraryStats)
def get_library_stats(db: Session = Depends(get_db)):
    total = live(db).count()
    available = live(db).filter(Book.status == BookStatus.available).count()
    borrowed = live(db).filter(Book.status == BookStatus.borrowed).count()
    archived = live(db).filter(Book.status == BookStatus.archived).count()

    top_authors = [
        CountItem(name=name, count=c)
        for name, c in db.query(Book.author, func.count()).filter(Book.deleted_at.is_(None)).group_by(Book.author).order_by(func.count().desc()).limit(15).all()
    ]

    top_publishers = [
        CountItem(name=name, count=c)
        for name, c in db.query(Book.publisher, func.count())
        .filter(Book.publisher.isnot(None), Book.deleted_at.is_(None))
        .group_by(Book.publisher)
        .order_by(func.count().desc())
        .limit(15)
        .all()
    ]

    languages = [
        CountItem(name=name or "Unknown", count=c)
        for name, c in db.query(Book.language, func.count()).filter(Book.deleted_at.is_(None)).group_by(Book.language).order_by(func.count().desc()).all()
    ]

    # Books by decade using publishing_date (fall back to edition_date)
    books = db.query(Book.publishing_date, Book.edition_date).filter(Book.deleted_at.is_(None)).all()
    decade_counts: dict[str, int] = {}
    for pub, ed in books:
        year_str = pub or ed
        if not year_str:
            continue
        try:
            year = int(year_str[:4])
            decade = f"{(year // 10) * 10}s"
            decade_counts[decade] = decade_counts.get(decade, 0) + 1
        except (ValueError, IndexError):
            continue
    books_by_decade = [
        CountItem(name=d, count=c)
        for d, c in sorted(decade_counts.items())
    ]

    return LibraryStats(
        total=total,
        available=available,
        borrowed=borrowed,
        archived=archived,
        top_authors=top_authors,
        top_publishers=top_publishers,
        languages=languages,
        books_by_decade=books_by_decade,
    )


@router.get("", response_model=list[BookResponse])
def list_books(
    status: BookStatus | None = None,
    search: str | None = Query(None, description="Search by title, author or ISBN"),
    db: Session = Depends(get_db),
):
    query = live(db)
    if status is not None:
        query = query.filter(Book.status == status)
    if search:
        term = f"%{search}%"
        conditions = [Book.title.ilike(term), Book.author.ilike(term)]
        if isbn_term := isbn_search_term(search):
            conditions.append(Book.isbn.like(f"%{isbn_term}%"))
        query = query.filter(or_(*conditions))
    return query.order_by(Book.updated_at.desc()).all()


@router.get("/{book_id}", response_model=BookResponse)
def get_book(book_id: int, db: Session = Depends(get_db)):
    book = get_live(db, book_id)
    return book


@router.post("", response_model=BookResponse, status_code=201)
def create_book(data: BookCreate, db: Session = Depends(get_db)):
    book = Book(**data.model_dump())
    db.add(book)
    db.commit()
    db.refresh(book)
    return book


@router.put("/{book_id}", response_model=BookResponse)
def update_book(book_id: int, data: BookUpdate, db: Session = Depends(get_db)):
    book = get_live(db, book_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(book, field, value)
    db.commit()
    db.refresh(book)
    return book


@router.delete("/{book_id}", status_code=204)
def delete_book(book_id: int, db: Session = Depends(get_db)):
    book = get_live(db, book_id)
    # Soft delete: the row is kept as a tombstone so a sync deletes the book on
    # the other device too. The cover file stays; another book may share it.
    book.deleted_at = utcnow()
    book.updated_at = book.deleted_at
    db.commit()


@router.patch("/{book_id}/status", response_model=BookResponse)
def update_status(book_id: int, data: StatusUpdate, db: Session = Depends(get_db)):
    book = get_live(db, book_id)
    book.status = data.status
    if data.status != BookStatus.borrowed:
        book.borrower_name = None
        book.borrowed_at = None
    if data.status == BookStatus.archived:
        book.archived_at = utcnow()
    elif data.status != BookStatus.archived:
        book.archived_at = None
    db.commit()
    db.refresh(book)
    return book


@router.post("/{book_id}/borrow", response_model=BookResponse)
def borrow_book(book_id: int, data: BorrowRequest, db: Session = Depends(get_db)):
    book = get_live(db, book_id)
    book.status = BookStatus.borrowed
    book.borrower_name = data.borrower_name
    book.borrowed_at = utcnow()
    db.commit()
    db.refresh(book)
    return book


@router.post("/{book_id}/cover", response_model=BookResponse)
async def upload_cover(book_id: int, file: UploadFile, db: Session = Depends(get_db)):
    book = get_live(db, book_id)

    if file.content_type not in CONTENT_TYPES:
        raise api_error(400, "image_type_unsupported")

    book.cover_image_path = store_cover(UPLOAD_DIR, await file.read(), CONTENT_TYPES[file.content_type])
    db.commit()
    db.refresh(book)
    return book


@router.post("/{book_id}/fetch-cover", response_model=BookResponse)
async def fetch_cover(book_id: int, db: Session = Depends(get_db)):
    book = get_live(db, book_id)

    data = await fetch_cover_from_openlibrary(book.title, book.author, isbn=book.isbn)
    if not data:
        raise api_error(404, "cover_not_found")

    book.cover_image_path = store_cover(UPLOAD_DIR, data)
    db.commit()
    db.refresh(book)
    return book
