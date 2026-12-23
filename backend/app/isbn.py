"""ISBN helpers: normalize to bare digits and validate the check digit."""

import re

ISBN_TEXT_RE = re.compile(r"\bI\.?S\.?B\.?N\.?(?:-1[03])?\s*:?\s*([0-9Xx][0-9Xx\s\-‐–]{8,20}[0-9Xx])", re.IGNORECASE)


def normalize_isbn(value: str) -> str:
    """Strip hyphens and spaces; keep digits and a final X (uppercased)."""
    return re.sub(r"[^0-9X]", "", value.upper())


def is_valid_isbn(isbn: str) -> bool:
    """Check an already-normalized ISBN-10 or ISBN-13."""
    if len(isbn) == 10 and re.fullmatch(r"\d{9}[\dX]", isbn):
        total = sum((10 - i) * (10 if c == "X" else int(c)) for i, c in enumerate(isbn))
        return total % 11 == 0
    if len(isbn) == 13 and isbn.isdigit():
        total = sum((1 if i % 2 == 0 else 3) * int(c) for i, c in enumerate(isbn))
        return total % 10 == 0
    return False


def clean_isbn(value: str | None) -> str | None:
    """Normalize and validate user input. Empty -> None; invalid -> ValueError."""
    if value is None or not value.strip():
        return None
    isbn = normalize_isbn(value)
    if not is_valid_isbn(isbn):
        raise ValueError(f"'{value}' is not a valid ISBN-10 or ISBN-13")
    return isbn


def find_isbn(text: str) -> str | None:
    """Return the first valid ISBN that follows an 'ISBN' label in free text."""
    for match in ISBN_TEXT_RE.finditer(text):
        candidate = normalize_isbn(match.group(1))
        # A label can be followed by both ISBN-13 and more digits; try 13 then 10.
        for length in (13, 10):
            if is_valid_isbn(candidate[:length]):
                return candidate[:length]
    return None


def isbn_search_term(search: str) -> str | None:
    """If a search query looks like (part of) an ISBN, return it normalized."""
    term = re.sub(r"^ISBN(?:-1[03])?\s*:?\s*", "", search.strip(), flags=re.IGNORECASE)
    if re.fullmatch(r"[\d\s\-Xx]{5,}", term):
        return normalize_isbn(term)
    return None
