"""Cover files, named by the SHA-256 of their content.

``covers/<sha256>.<ext>`` means the same picture has the same name on every
device: a sync copies a cover only if the other side lacks that name, and two
books that share a picture share one file.
"""

from __future__ import annotations

import hashlib
import re
import shutil
from pathlib import Path

from sqlalchemy import text

COVERS_DIRNAME = "covers"
LEGACY_DIRNAME = "_legacy_covers"
CONTENT_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
EXTENSIONS = {"jpg", "jpeg", "png", "webp"}
NAME_RE = re.compile(r"^[0-9a-f]{64}\.(jpg|png|webp)$")
HASHED_RE = re.compile(r"^covers/[0-9a-f]{64}\.(jpg|png|webp)$")


def is_hashed(path: str | None) -> bool:
    return bool(path and HASHED_RE.match(path))


def _ext(ext: str) -> str:
    ext = ext.lower().lstrip(".")
    return "jpg" if ext == "jpeg" else ext


def sniff_ext(data: bytes) -> str:
    """Pick the file extension from the image's first bytes (jpg when unknown)."""
    if data.startswith(b"\x89PNG"):
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return "jpg"


def store_cover(upload_dir: Path, data: bytes, ext: str | None = None) -> str:
    """Write ``data`` under its hash name and return the path to store on the book."""
    ext = _ext(ext) if ext else sniff_ext(data)
    if ext not in {"jpg", "png", "webp"}:
        ext = sniff_ext(data)
    name = f"{hashlib.sha256(data).hexdigest()}.{ext}"
    covers = upload_dir / COVERS_DIRNAME
    covers.mkdir(parents=True, exist_ok=True)
    dest = covers / name
    if not dest.exists():
        dest.write_bytes(data)
    return f"{COVERS_DIRNAME}/{name}"


def migrate_covers_to_hash_names(engine, upload_dir: Path) -> int:
    """Rename every cover that still has a per-book name (``covers/12.jpg``).

    The old files are moved to ``_legacy_covers/`` rather than deleted, so the
    pre-sync database backup keeps working. Returns how many books changed.
    """
    changed = 0
    moved: set[Path] = set()
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT id, cover_image_path FROM books WHERE cover_image_path IS NOT NULL")
        ).fetchall()
        for book_id, path in rows:
            if is_hashed(path):
                continue
            src = upload_dir / path
            if not src.is_file():
                continue
            new_path = store_cover(upload_dir, src.read_bytes(), src.suffix)
            conn.execute(
                text("UPDATE books SET cover_image_path = :p WHERE id = :id"),
                {"p": new_path, "id": book_id},
            )
            moved.add(src)
            changed += 1
        conn.commit()
    if moved:
        legacy = upload_dir / LEGACY_DIRNAME
        legacy.mkdir(exist_ok=True)
        for src in moved:
            if src.exists():
                shutil.move(str(src), legacy / src.name)
    return changed
