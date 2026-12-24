"""Small persistent settings for sync (table ``sync_meta``) and database backups."""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from ..database import DATA_DIR, DB_PATH
from ..models import SyncMeta, utcnow
from .merge import format_ts

BACKUPS_KEPT = 10


def get_meta(db: Session, key: str) -> str | None:
    row = db.get(SyncMeta, key)
    return row.value if row else None


def set_meta(db: Session, key: str, value: str) -> None:
    row = db.get(SyncMeta, key)
    if row:
        row.value = value
    else:
        db.add(SyncMeta(key=key, value=value))
    db.commit()


def device_id(db: Session) -> str:
    found = get_meta(db, "device_id")
    if found:
        return found
    new = str(uuid.uuid4())
    set_meta(db, "device_id", new)
    return new


def record_sync(db: Session, peer_id: str) -> None:
    stamp = format_ts(utcnow()) or ""
    set_meta(db, f"peer:{peer_id}", stamp)
    set_meta(db, "last_sync_at", stamp)


def backup_dir() -> Path:
    return DATA_DIR.parent / "backups"


def backup_database() -> Path:
    """Copy the database before a sync, so a bad merge can be undone. Keeps the last few."""
    folder = backup_dir()
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"babel-{datetime.now().strftime('%Y%m%d-%H%M%S-%f')}.db"
    # SQLite's own backup API gives a consistent copy even while the app writes.
    src = sqlite3.connect(DB_PATH)
    try:
        out = sqlite3.connect(dest)
        try:
            src.backup(out)
        finally:
            out.close()
    finally:
        src.close()
    for old in sorted(folder.glob("babel-*.db"))[:-BACKUPS_KEPT]:
        old.unlink()
    return dest
