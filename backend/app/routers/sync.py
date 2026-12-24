"""Sync with the phone over a USB cable.

Two audiences:
- the desktop UI starts and watches a sync (``/phone/...``);
- the phone app, opened by the "babel://sync" link, talks to the rest of
  the endpoints through ``adb reverse``. They need the session's token.
"""

from __future__ import annotations

import base64
import hashlib

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..database import UPLOAD_DIR, get_db
from ..errors import api_error
from ..services.covers import COVERS_DIRNAME, NAME_RE
from ..sync import adb as adb_tool
from ..sync import session as sync_session
from ..sync.merge import merge_books, referenced_covers
from ..sync.meta import backup_database, get_meta, record_sync

router = APIRouter(prefix="/api/sync", tags=["sync"])

def _cover_name_ok(name: str) -> bool:
    return NAME_RE.match(name) is not None


def _covers_dir():
    return UPLOAD_DIR / COVERS_DIRNAME


# ----------- the desktop UI -----------

def _close(session: sync_session.SyncSession, *, error: str | None = None) -> None:
    """End a session: take the cable tunnel down and record how it ended."""
    adb_tool.remove_reverse(session.adb, session.serial, session.port)
    if error:
        session.state, session.error = "error", error
    elif session.state != "done":
        session.state = "done"


def _status_payload(db: Session) -> dict:
    session = sync_session.current()
    if session and session.state in ("waiting", "syncing") and session.expired:
        _close(session, error="sync_timeout")
    return {
        "adb_available": adb_tool.find_adb() is not None,
        "state": session.state if session else "idle",
        "summary": session.summary if session else None,
        "error": session.error if session else None,
        "last_sync_at": get_meta(db, "last_sync_at"),
    }


@router.get("/phone/status")
def phone_status(db: Session = Depends(get_db)):
    return _status_payload(db)


@router.post("/phone/start")
def phone_start(request: Request, db: Session = Depends(get_db)):
    adb = adb_tool.find_adb()
    if adb is None:
        raise api_error(409, "sync_adb_missing")
    current = sync_session.current()
    if current and current.state in ("waiting", "syncing") and not current.expired:
        raise api_error(409, "sync_busy")
    try:
        serial = adb_tool.pick_device(adb)
    except adb_tool.AdbError as e:
        raise api_error(409, e.code)

    # The port this very server listens on: the phone reaches it through the cable.
    port = request.scope["server"][1]
    backup_database()
    session = sync_session.start(port, serial, adb)
    try:
        adb_tool.reverse(adb, serial, port)
        adb_tool.open_sync_link(adb, serial, port, session.token)
    except adb_tool.AdbError as e:
        _close(session, error=e.code)
        raise api_error(409, e.code)
    return _status_payload(db)


@router.post("/phone/cancel")
def phone_cancel(db: Session = Depends(get_db)):
    session = sync_session.current()
    if session and session.state in ("waiting", "syncing"):
        _close(session, error="sync_cancelled")
    return _status_payload(db)


# ----------- the phone -----------

def require_session(x_sync_token: str | None = Header(default=None)) -> sync_session.SyncSession:
    session = sync_session.check_token(x_sync_token)
    if session is None:
        raise api_error(401, "sync_bad_token")
    return session


class ExchangeRequest(BaseModel):
    device_id: str
    books: list[dict]
    covers: list[str] = []


@router.post("/exchange")
def exchange(
    body: ExchangeRequest,
    db: Session = Depends(get_db),
    session: sync_session.SyncSession = Depends(require_session),
):
    """Merge the phone's catalogue into this one; answer with the merged catalogue.

    ``upload_covers`` are covers the phone must send here, ``download_covers``
    covers it must fetch from here.
    """
    session.state = "syncing"
    first_time = get_meta(db, f"peer:{body.device_id}") is None
    result = merge_books(db, body.books, match_duplicates=first_time)

    phone_has = {c for c in body.covers if _cover_name_ok(c)}
    wanted = referenced_covers(result.books)
    folder = _covers_dir()
    on_disk = {p.name for p in folder.iterdir() if p.is_file()} if folder.is_dir() else set()
    upload = sorted((wanted & phone_has) - on_disk)
    download = sorted((wanted & on_disk) - phone_has)

    session.summary = {
        "here": result.here.as_dict(),
        "there": result.there.as_dict(),
        "matched": result.matched_duplicates,
        "covers_up": len(upload),
        "covers_down": len(download),
    }
    return {
        "books": result.books,
        "upload_covers": upload,
        "download_covers": download,
        "summary": session.summary,
    }


class CoverBody(BaseModel):
    data: str  # the picture, base64: JSON is the one body type the phone's HTTP client sends reliably


@router.get("/covers/{name}")
def get_cover(name: str, session: sync_session.SyncSession = Depends(require_session)):
    path = _covers_dir() / name
    if not _cover_name_ok(name) or not path.is_file():
        raise api_error(404, "cover_not_found")
    return {"data": base64.b64encode(path.read_bytes()).decode("ascii")}


@router.put("/covers/{name}", status_code=204)
def put_cover(
    name: str, body: CoverBody, session: sync_session.SyncSession = Depends(require_session)
):
    if not _cover_name_ok(name):
        raise api_error(400, "sync_bad_cover")
    try:
        data = base64.b64decode(body.data, validate=True)
    except ValueError:
        raise api_error(400, "sync_bad_cover")
    # The name is the hash of the content: a damaged transfer cannot be stored.
    if hashlib.sha256(data).hexdigest() != name.split(".")[0]:
        raise api_error(400, "sync_bad_cover")
    folder = _covers_dir()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(data)
    return Response(status_code=204)


class FinishRequest(BaseModel):
    device_id: str


@router.post("/finish")
def finish(
    body: FinishRequest,
    db: Session = Depends(get_db),
    session: sync_session.SyncSession = Depends(require_session),
):
    record_sync(db, body.device_id)
    session.state = "done"
    _close(session)
    return {"ok": True}


class FailRequest(BaseModel):
    message: str = ""


@router.post("/fail")
def fail(body: FailRequest, session: sync_session.SyncSession = Depends(require_session)):
    _close(session, error="sync_phone_failed")
    return {"ok": True}
