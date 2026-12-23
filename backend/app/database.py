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
    """Add new columns to existing DB without dropping data."""
    target = eng or engine
    new_cols = [
        ("translator", "VARCHAR(300)"),
        ("tags", "VARCHAR(500)"),
        ("borrower_name", "VARCHAR(300)"),
        ("borrowed_at", "DATETIME"),
        ("archived_at", "DATETIME"),
        ("isbn", "VARCHAR(17)"),
    ]
    with target.connect() as conn:
        existing = {row[1] for row in conn.execute(text("PRAGMA table_info(books)"))}
        for col, col_type in new_cols:
            if col not in existing:
                conn.execute(text(f"ALTER TABLE books ADD COLUMN {col} {col_type}"))
        conn.commit()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
