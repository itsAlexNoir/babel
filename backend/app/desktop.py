"""Babel as a macOS desktop app.

Starts the FastAPI backend on a free local port in a background thread and
shows the frontend in a native window (pywebview / WKWebView). FastAPI also
serves the static frontend build (BABEL_FRONTEND_DIR, see main.py).

Data lives in ~/Library/Application Support/Babel (db/ and uploads/), logs
in ~/Library/Logs/Babel. The packaged app is built by desktop/build-macos-app.sh;
from a checkout (after building the frontend with BABEL_TARGET=desktop) run:

    uv run --group desktop python -m app.desktop
"""

from __future__ import annotations

import fcntl
import json
import logging
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from email.message import Message
from logging.handlers import RotatingFileHandler
from pathlib import Path

APP_NAME = "Babel"
SUPPORT_DIR = Path.home() / "Library" / "Application Support" / APP_NAME
LOG_DIR = Path.home() / "Library" / "Logs" / APP_NAME
DB_DIR = SUPPORT_DIR / "db"
UPLOAD_DIR = SUPPORT_DIR / "uploads"

# Homebrew's prefixes. An app opened from Finder does not get them on PATH.
HOMEBREW_BIN_DIRS = ["/opt/homebrew/bin", "/usr/local/bin"]

log = logging.getLogger("babel.desktop")


def _bundle_dir() -> Path:
    """Folder that holds the bundled resources (PyInstaller) or this checkout's root."""
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parents[2]


def _frontend_dir() -> Path:
    if getattr(sys, "frozen", False):
        return _bundle_dir() / "frontend"
    return _bundle_dir() / "frontend" / "build"


def _legacy_data_dir() -> str | None:
    """The repo's data_library/ folder that Docker and dev runs use.

    The build script records its path in the bundle (babel_build.json);
    from a checkout it is next to this file.
    """
    if env := os.environ.get("BABEL_LEGACY_DATA_DIR"):
        return env
    if not getattr(sys, "frozen", False):
        return str(_bundle_dir() / "data_library")
    info = _bundle_dir() / "babel_build.json"
    if info.is_file():
        return json.loads(info.read_text()).get("legacy_data_dir")
    return None


def _setup_logging() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(LOG_DIR / "babel.log", maxBytes=2_000_000, backupCount=3)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    # A windowed app has no terminal: anything printed would be lost or fail.
    if sys.stdout is None or not sys.stdout.isatty():
        stream = open(LOG_DIR / "babel.log", "a", buffering=1)
        sys.stdout = sys.stderr = stream


# Alert texts, Spanish when the system language is Spanish. The keys are the
# English texts, so a missing translation falls back to English.
_ES = {
    "Babel is already open.": "Babel ya está abierto.",
    "Switch to the open Babel window instead.": "Cambia a la ventana de Babel que ya está abierta.",
    "Tesseract is not installed.": "Tesseract no está instalado.",
    "Babel works, but scanning book photos needs it. Install it with: brew install tesseract": (
        "Babel funciona, pero escanear fotos de libros lo necesita. "
        "Instálalo con: brew install tesseract"
    ),
    "Babel could not start.": "Babel no pudo iniciarse.",
}


def _system_is_spanish() -> bool:
    try:
        out = subprocess.run(
            ["defaults", "read", "-g", "AppleLanguages"],
            capture_output=True, text=True, timeout=5, check=False,
        ).stdout
    except Exception:
        return False
    langs = [l.strip(' ",()') for l in out.splitlines() if l.strip(' ,()')]
    return bool(langs) and langs[0].lower().startswith("es")


def _tr(text: str) -> str:
    return _ES.get(text, text) if _system_is_spanish() else text


def _alert(message: str, detail: str = "") -> None:
    """Show a native alert before (or without) a window."""
    message, detail = _tr(message), _tr(detail)
    script = f"display alert {json.dumps(message)} message {json.dumps(detail)} as critical"
    subprocess.run(["osascript", "-e", script], check=False)


def _acquire_single_instance_lock():
    """Hold an exclusive lock for the life of the process; None if another Babel runs."""
    SUPPORT_DIR.mkdir(parents=True, exist_ok=True)
    lock_file = open(SUPPORT_DIR / "babel.lock", "w")
    try:
        fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lock_file.close()
        return None
    return lock_file


def _migrate_legacy_data() -> None:
    """On first run, copy the catalogue from the repo's data_library/ folder.

    Runs only while ~/Library/Application Support/Babel/db/babel.db does not
    exist, so it never overwrites the app's own data.
    """
    target_db = DB_DIR / "babel.db"
    if target_db.exists():
        return
    legacy = _legacy_data_dir()
    if not legacy:
        return
    legacy_dir = Path(legacy)
    legacy_db = legacy_dir / "db" / "babel.db"
    if not legacy_db.is_file():
        return

    log.info("First run: copying catalogue from %s", legacy_dir)
    DB_DIR.mkdir(parents=True, exist_ok=True)
    # SQLite's backup API copies a consistent snapshot even if Docker or a dev
    # server has the old database open.
    src = sqlite3.connect(f"file:{legacy_db}?mode=ro", uri=True)
    dst = sqlite3.connect(target_db)
    try:
        src.backup(dst)
    finally:
        src.close()
        dst.close()
    legacy_uploads = legacy_dir / "uploads"
    if legacy_uploads.is_dir():
        shutil.copytree(legacy_uploads, UPLOAD_DIR, dirs_exist_ok=True)
    log.info("Copied database and covers to %s", SUPPORT_DIR)


def _configure_tesseract() -> str | None:
    """Point pytesseract at Homebrew's tesseract; return its path or None."""
    os.environ["PATH"] = os.pathsep.join(
        [*HOMEBREW_BIN_DIRS, os.environ.get("PATH", "/usr/bin:/bin")]
    )
    path = shutil.which("tesseract")
    if path:
        import pytesseract

        pytesseract.pytesseract.tesseract_cmd = path
    return path


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wait_until_healthy(base_url: str, timeout: float = 20.0) -> bool:
    import httpx

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if httpx.get(f"{base_url}/api/health", timeout=1).status_code == 200:
                return True
        except httpx.HTTPError:
            pass
        time.sleep(0.1)
    return False


class DesktopApi:
    """Functions the page can call as window.pywebview.api.* (see frontend/src/lib/download.ts)."""

    def __init__(self, base_url: str):
        self._base_url = base_url
        self.window = None  # set after the window exists

    def save_download(self, path: str) -> str | None:
        """Fetch a backend attachment, ask where to save it, and write it there."""
        import httpx
        import webview

        if not path.startswith("/api/"):
            raise ValueError("Only backend downloads can be saved")
        response = httpx.get(f"{self._base_url}{path}", timeout=120)
        response.raise_for_status()

        header = Message()
        header["content-disposition"] = response.headers.get("content-disposition", "")
        filename = header.get_filename() or Path(path.split("?")[0]).name

        chosen = self.window.create_file_dialog(
            webview.FileDialog.SAVE,
            directory=str(Path.home() / "Downloads"),
            save_filename=filename,
        )
        if not chosen:
            return None
        target = chosen if isinstance(chosen, str) else chosen[0]
        Path(target).write_bytes(response.content)
        log.info("Saved %s to %s", path, target)
        return target


def main() -> None:
    _setup_logging()

    lock = _acquire_single_instance_lock()
    if lock is None:
        _alert("Babel is already open.", "Switch to the open Babel window instead.")
        return

    try:
        _migrate_legacy_data()
    except Exception:
        log.exception("Could not copy the old catalogue")
        _alert(
            "Could not copy your existing catalogue.",
            f"Babel will start with the data in {SUPPORT_DIR}. Details are in {LOG_DIR}/babel.log.",
        )

    # database.py reads these when it is imported, so set them first.
    os.environ["BABEL_DATA_DIR"] = str(DB_DIR)
    os.environ["BABEL_UPLOAD_DIR"] = str(UPLOAD_DIR)
    os.environ.setdefault("BABEL_FRONTEND_DIR", str(_frontend_dir()))

    if not _configure_tesseract():
        log.warning("tesseract not found; photo scanning will not work")
        _alert(
            "Tesseract is not installed.",
            "Babel works, but scanning book photos needs it. Install it with: brew install tesseract",
        )

    import uvicorn
    import webview

    from .main import app

    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_config=None, access_log=False)
    )
    thread = threading.Thread(target=server.run, name="uvicorn", daemon=True)
    thread.start()

    if not _wait_until_healthy(base_url):
        log.error("Backend did not start on %s", base_url)
        _alert(
            "Babel could not start.",
            (f"Los detalles están en {LOG_DIR}/babel.log." if _system_is_spanish()
             else f"Details are in {LOG_DIR}/babel.log."),
        )
        server.should_exit = True
        return

    log.info("Backend ready on %s; data in %s", base_url, SUPPORT_DIR)
    api = DesktopApi(base_url)
    api.window = webview.create_window(
        APP_NAME,
        f"{base_url}/books",
        js_api=api,
        width=1280,
        height=840,
        min_size=(900, 600),
        text_select=True,
    )

    def stop_backend() -> None:
        """Let in-flight requests finish, then stop the server (once)."""
        if server.should_exit:
            return
        log.info("Stopping backend")
        server.should_exit = True
        thread.join(timeout=10)
        lock.close()

    # Both closing the window and Quit (⌘Q) fire `closing`. After Quit,
    # AppKit ends the process with exit() and webview.start() never returns.
    api.window.events.closing += stop_backend
    webview.start()
    stop_backend()


if __name__ == "__main__":
    main()
