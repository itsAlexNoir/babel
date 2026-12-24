from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..database import get_db
from ..isbn import isbn_search_term
from ..models import Book, BookStatus
from ..schemas import BookResponse

router = APIRouter(prefix="/api/archived", tags=["archived"])


@router.get("", response_model=list[BookResponse])
def list_archived(
    search: str | None = Query(None, description="Search by title, author or ISBN"),
    db: Session = Depends(get_db),
):
    query = db.query(Book).filter(Book.status == BookStatus.archived, Book.deleted_at.is_(None))
    if search:
        term = f"%{search}%"
        conditions = [Book.title.ilike(term), Book.author.ilike(term)]
        if isbn_term := isbn_search_term(search):
            conditions.append(Book.isbn.like(f"%{isbn_term}%"))
        query = query.filter(or_(*conditions))
    return query.order_by(Book.updated_at.desc()).all()
