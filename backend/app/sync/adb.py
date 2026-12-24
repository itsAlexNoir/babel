"""Talk to the phone over USB with Android's ``adb`` tool.

An app opened from Finder does not get Homebrew's or the user's PATH, so the
usual install places are tried by path as well.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

APP_PACKAGE = "app.babel.library"


class AdbError(Exception):
    """An adb command failed; ``code`` is an API error code."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(detail or code)
        self.code = code
        self.detail = detail


def find_adb() -> str | None:
    if found := shutil.which("adb"):
        return found
    candidates = []
    for var in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        if root := os.environ.get(var):
            candidates.append(Path(root) / "platform-tools" / "adb")
    candidates += [
        Path.home() / "Library" / "Android" / "sdk" / "platform-tools" / "adb",
        Path("/opt/homebrew/bin/adb"),
        Path("/usr/local/bin/adb"),
    ]
    for path in candidates:
        if path.is_file() and os.access(path, os.X_OK):
            return str(path)
    return None


def _run(adb: str, *args: str, serial: str | None = None, timeout: int = 20) -> str:
    cmd = [adb, *(["-s", serial] if serial else []), *args]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        raise AdbError("sync_adb_failed", "adb timed out")
    except OSError as e:  # adb was removed or cannot run
        raise AdbError("sync_adb_missing", str(e))
    if proc.returncode != 0:
        raise AdbError("sync_adb_failed", (proc.stderr or proc.stdout).strip())
    return proc.stdout


def list_devices(adb: str) -> list[tuple[str, str]]:
    """``[(serial, state)]`` as adb reports them; state is e.g. device, unauthorized, offline."""
    out = _run(adb, "devices")
    devices = []
    for line in out.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2:
            devices.append((parts[0], parts[1]))
    return devices


def pick_device(adb: str) -> str:
    """Serial of the one usable phone, or raise AdbError explaining why not.

    With several devices attached, BABEL_ADB_SERIAL names the one to use.
    """
    devices = list_devices(adb)
    if wanted := os.environ.get("BABEL_ADB_SERIAL"):
        states = dict(devices)
        if states.get(wanted) == "device":
            return wanted
        raise AdbError("sync_unauthorized" if states.get(wanted) == "unauthorized" else "sync_no_device")
    ready = [serial for serial, state in devices if state == "device"]
    if len(ready) == 1:
        return ready[0]
    if len(ready) > 1:
        raise AdbError("sync_multiple_devices")
    if any(state == "unauthorized" for _, state in devices):
        raise AdbError("sync_unauthorized")
    raise AdbError("sync_no_device")


def reverse(adb: str, serial: str, port: int) -> None:
    """Make the phone's localhost:<port> reach this computer's localhost:<port>."""
    _run(adb, "reverse", f"tcp:{port}", f"tcp:{port}", serial=serial)


def remove_reverse(adb: str, serial: str, port: int) -> None:
    try:
        _run(adb, "reverse", "--remove", f"tcp:{port}", serial=serial)
    except AdbError:
        pass  # the phone was unplugged: nothing left to remove


def open_sync_link(adb: str, serial: str, port: int, token: str) -> None:
    """Start Babel on the phone at its sync screen."""
    url = f"babel://sync?port={port}&token={token}"
    # adb joins its arguments into one shell command on the phone, so the URL
    # (it holds "&") must be quoted for that shell.
    out = _run(
        adb, "shell", "am", "start", "-a", "android.intent.action.VIEW",
        "-d", f"'{url}'", "-p", APP_PACKAGE, serial=serial,
    )
    if "Error" in out or "unable to resolve" in out:
        raise AdbError("sync_app_missing", out.strip())

