import os
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

# Defaults point at the same host folders docker-compose mounts into the
# container, so local runs (uvicorn, import_csv.py, dump_db.py) and Docker
# share one database and one covers folder. Docker sets both env vars.
REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get("BABEL_DATA_DIR", REPO_ROOT / "data_library" / "db"))
UPLOAD_DIR = Path(os.environ.get("BABEL_UPLOAD_DIR", REPO_ROOT / "data_library" / "uploads"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "babel.db"

engine = create_engine(f"sqlite:///{DB_PATH}", connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


def migrate(eng=None):
    """Bring an existing database up to the current schema without losing data.

    The first time it runs on a database from before sync it also:
    - saves a copy of the file next to it (babel.db.pre-sync-<time>),
    - gives every book a ``uid``,
    - renames each cover to the hash of its content (see services/covers.py).
    """
    import shutil
    import uuid
    from datetime import datetime

    target = eng or engine
    new_cols = [
        ("translator", "VARCHAR(300)"),
        ("tags", "VARCHAR(500)"),
        ("borrower_name", "VARCHAR(300)"),
        ("borrowed_at", "DATETIME"),
        ("archived_at", "DATETIME"),
        ("isbn", "VARCHAR(17)"),
        ("uid", "VARCHAR(36)"),
        ("deleted_at", "DATETIME"),
    ]
    with target.connect() as conn:
        existing = {row[1] for row in conn.execute(text("PRAGMA table_info(books)"))}
        first_sync_migration = "uid" not in existing
        if first_sync_migration and eng is None and DB_PATH.exists():
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            shutil.copy2(DB_PATH, DB_PATH.with_name(f"{DB_PATH.name}.pre-sync-{stamp}"))
        for col, col_type in new_cols:
            if col not in existing:
                conn.execute(text(f"ALTER TABLE books ADD COLUMN {col} {col_type}"))
        missing = conn.execute(text("SELECT id FROM books WHERE uid IS NULL OR uid = ''")).fetchall()
        for (book_id,) in missing:
            conn.execute(
                text("UPDATE books SET uid = :uid WHERE id = :id"),
                {"uid": str(uuid.uuid4()), "id": book_id},
            )
        conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_books_uid ON books (uid)"))
        conn.commit()

    if eng is None:
        from .services.covers import migrate_covers_to_hash_names

        migrate_covers_to_hash_names(target, UPLOAD_DIR)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
