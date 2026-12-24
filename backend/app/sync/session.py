"""The one sync that can be running: a token for the phone, and its progress."""

from __future__ import annotations

import secrets
import threading
import time
from dataclasses import dataclass, field

# A sync that sees no phone activity for this long is abandoned.
IDLE_TIMEOUT_SECONDS = 300


@dataclass
class SyncSession:
    token: str
    port: int
    serial: str
    adb: str
    state: str = "waiting"  # waiting -> syncing -> done | error
    summary: dict | None = None
    error: str | None = None
    last_activity: float = field(default_factory=time.monotonic)

    def touch(self) -> None:
        self.last_activity = time.monotonic()

    @property
    def expired(self) -> bool:
        return time.monotonic() - self.last_activity > IDLE_TIMEOUT_SECONDS


_lock = threading.Lock()
_current: SyncSession | None = None


def current() -> SyncSession | None:
    return _current


def start(port: int, serial: str, adb: str) -> SyncSession:
    global _current
    with _lock:
        _current = SyncSession(token=secrets.token_urlsafe(24), port=port, serial=serial, adb=adb)
        return _current


def check_token(token: str | None) -> SyncSession | None:
    """The running session if ``token`` is its token and it is still alive."""
    session = _current
    if session is None or not token or session.state in ("done", "error"):
        return None
    if not secrets.compare_digest(token, session.token) or session.expired:
        return None
    session.touch()
    return session
