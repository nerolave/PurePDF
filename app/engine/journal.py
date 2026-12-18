"""Step 52: the journal, a local text file of the unexpected errors.

``journal.txt`` lives in the folder of the preferences (the parent of the file that
``EDITEUR_PDF_PREFERENCES`` names; the tests always set it), next to ``journal.1.txt``, the
previous one: once ``journal.txt`` would pass ``MAX_FILE`` bytes it becomes ``journal.1.txt``
(the older one is dropped), so both together never weigh more than 1 MiB.

One line per error, tab separated: the local date and time, the type of the exception (and of
its cause for an ``OperationFailed`` or a failed save), the method and path of the request
(never its query string: it carries the token of the page images), and where it was raised in
the code (file and line of the frames of ``app/``, innermost first). Never the message of an
exception (the text of an ``OperationFailed`` quotes its cause, which may quote a content), a
body of request, a content of PDF, a value of field, a password nor the token.

Every process of the window (one child per tab) writes this one file: each writing, each
rotation and the clearing hold ``journal.lock`` of the same folder (``msvcrt.locking``,
``fcntl.flock`` out of Windows), released by the system if the process dies. A failure of the
journal itself (disk full, access refused, lock held too long) is dropped: it never makes a
request fail.

``open_journal`` creates an empty journal when there is none yet, then gives it to
``open_with_system`` (``os.startfile``: the program Windows associates with ``.txt``), which
the tests replace. ``clear`` removes both files; nothing to remove is no error.
"""

from __future__ import annotations

import contextlib
import os
import re
import threading
import time
import traceback
from datetime import datetime
from pathlib import Path

MAX_FILE = 512 * 1024        # bytes of one file; two files: 1 MiB at most
LOCK_WAIT = 1.0              # seconds a writing waits for the other processes
NAME = "journal.txt"
OLD_NAME = "journal.1.txt"
LOCK_NAME = "journal.lock"
MAX_FRAMES = 6
MAX_ROUTE = 200

_APP_DIR = Path(__file__).resolve().parents[1]   # the folder app/
_THREAD_LOCK = threading.Lock()
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def folder() -> Path:
    from app.routes.preferences import preferences_path

    return preferences_path().parent


def path() -> Path:
    return folder() / NAME


# ---- the lock shared by the processes -------------------------------------------------------

def lock_fd(fd: int) -> None:
    """Take the lock of ``fd`` without waiting; OSError when another process holds it."""
    if os.name == "nt":
        import msvcrt

        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


def unlock_fd(fd: int) -> None:
    with contextlib.suppress(OSError):
        if os.name == "nt":
            import msvcrt

            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_UN)


@contextlib.contextmanager
def _locked():
    """Hold the journal for this thread and every other process. OSError when it cannot."""
    with _THREAD_LOCK:
        where = folder()
        where.mkdir(parents=True, exist_ok=True)
        fd = os.open(where / LOCK_NAME, os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0), 0o600)
        try:
            deadline = time.monotonic() + LOCK_WAIT
            while True:
                try:
                    lock_fd(fd)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(0.01)
            try:
                yield where
            finally:
                unlock_fd(fd)
        finally:
            os.close(fd)


# ---- the line ----------------------------------------------------------------------------------

def _clean(text: str, bound: int) -> str:
    return _CONTROL.sub(" ", text)[:bound]


def _frames(exc: BaseException) -> str:
    """``app/engine/x.py:12 < app/routes/x.py:40``: the frames of ``app/``, innermost first."""
    places = []
    for frame in traceback.extract_tb(exc.__traceback__):
        try:
            rel = Path(frame.filename).resolve().relative_to(_APP_DIR.parent)
        except (ValueError, OSError):
            continue
        if rel.parts and rel.parts[0] == "app":
            places.append(f"{rel.as_posix()}:{frame.lineno}")
    return " < ".join(reversed(places[-MAX_FRAMES:])) or "-"


def line(exc: BaseException, method: str = "", route: str = "") -> str:
    """The line of the journal for ``exc`` (see the head): never the message of an exception."""
    kind = type(exc).__name__
    cause = exc.__cause__
    origin = exc
    if cause is not None and cause is not exc:
        kind += f"({type(cause).__name__})"
        origin = cause
    where = (method + " " + route).strip() or "-"
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return "\t".join((stamp, kind, _clean(where, MAX_ROUTE), _frames(origin))) + "\n"


def record(exc: BaseException, method: str = "", route: str = "") -> bool:
    """Write the line of ``exc``; False when the journal could not be written (never raises)."""
    try:
        data = line(exc, method, route).encode("utf-8")
        with _locked() as where:
            current = where / NAME
            try:
                size = current.stat().st_size
            except FileNotFoundError:
                size = 0
            if size and size + len(data) > MAX_FILE:
                os.replace(current, where / OLD_NAME)
            fd = os.open(current, os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_BINARY", 0), 0o600)
            try:
                os.write(fd, data)
            finally:
                os.close(fd)
        return True
    except Exception:  # noqa: BLE001  the journal never makes a request fail
        return False


# ---- the two buttons of « À Propos » ------------------------------------------------------------

def open_with_system(target: str) -> None:
    """Show ``target`` in the program of the system for text files (replaced by the tests)."""
    os.startfile(target)  # type: ignore[attr-defined]  # Windows only, as the application


def open_journal() -> dict:
    """Open the journal; an empty one is created first when there is none yet."""
    with _locked() as where:
        current = where / NAME
        if not current.exists():
            current.touch()
    open_with_system(str(current))
    return {"opened": True}


def clear() -> dict:
    """Remove both files of the journal (nothing to remove is no error)."""
    with _locked() as where:
        for name in (NAME, OLD_NAME):
            with contextlib.suppress(FileNotFoundError):
                (where / name).unlink()
    return {"cleared": True}
