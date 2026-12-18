"""Step 52: the copy of rescue of the open document, the name proposed, the sweep of temporaries.

The copy of rescue
------------------

A document modified and not saved is copied, at most ``delay()`` seconds after its first change
not copied yet (``DELAY``, 30 s; ``EDITEUR_PDF_SECOURS_DELAI`` gives it in seconds to a process
of the tests; both bounded to ``MIN_DELAY`` .. ``MAX_DELAY``, 1 to 60 s), into the folder
``secours`` of the folder of the preferences (the parent of the file ``EDITEUR_PDF_PREFERENCES``
names), never next to the PDF. When that folder is on a share (``\\\\server\\...`` or a network
drive, ``GetDriveTypeW`` = ``DRIVE_REMOTE``), nothing is written and nothing fails.

Step 58: ``configure(settings)`` gives the engine a function that answers the settings the user
changed in the view « Options » (app/routes/secours.py passes ``options.stored_reglages``; this
module never imports the routes). ``secours`` false stops the copies: the next tick removes the
copy of this process and writes none. ``secours_intervalle`` (one of ``INTERVALS``, seconds)
replaces ``DELAY`` while ``EDITEUR_PDF_SECOURS_DELAI`` is not set (the variable of the tests wins).
Without a function, or with nothing stored, the behaviour is the one of step 52.

* A thread of the process (``start``) looks every ``TICK`` seconds. The snapshot is taken under
  the lock of the document without waiting for it (a computation holds it: tried again at the
  next tick), by ``document._snapshot`` (the encryption of the file kept: a copy of a protected
  PDF is never in clear, its password is never written); the writing to the disk is done out of
  that lock. Neither ``state_id``, ``saved_id``, the undo stacks nor the file of origin move. A
  copy is written again only when the state of the document changed since the previous one.
* Every process (one per tab) owns its files, ``<id>.pdf`` (the bytes), ``<id>.json`` (name of
  the document, path of origin, time, whether it needs a password: never the password) and
  ``<id>.lock``, held locked (``msvcrt.locking``, ``fcntl.flock``) as long as the copy exists. A
  copy is « left » (its process was killed) only when its lock can be taken: never on a number
  of process. The writing goes through a temporary file ``.<id>-*.tmp`` of the same folder, then
  ``document.replace_flushed``.
* ``forget`` removes the copy of the process, its lock file included: on every ``document.close``
  (« Fermer » accepted, the opening of another document, the normal end of a tab), after a
  « Enregistrer » (route of the save), and once the document is no more modified.
* ``orphans`` lists the copies left by other processes, ``take`` opens one as the open document,
  modified and attached to its path of origin (the file of origin is not read nor touched;
  ``document.source()`` then holds the bytes of the copy, encrypted like the file), ``throw``
  removes one. Both hold its lock while they work: two tabs never take the same copy. A copy
  left disappears only once its content is safe elsewhere: ``take`` writes its bytes at once as
  the copy of this process (``_adopt``), and removes the copy left only after; a refused taking
  (password, ``unsaved_changes``, unreadable) or a failed writing leaves it in place.

The name proposed
-----------------

``suggested_name``: a document without a file (no path, and a name the application gives by
default, ``DEFAULT_NAMES``) gets « AAAA-MM-JJ <titre>.pdf », the title of its metadata, else its
first line of text, cleaned of what Windows refuses (forbidden characters, reserved names such
as CON or COM1, even with an extension) and bounded to ``MAX_TITLE`` characters, cut on a word
(a single longer word is cut at the bound), with no final space or dot; without a readable title,
« Sans titre.pdf », with no date. Any other document keeps its name.

The sweep
---------

``sweep(folder)`` removes, in that folder only, the regular files whose name starts with ``.~`` and
ends with ``.tmp`` (the temporaries of ``document.save``) older than ``SWEEP_AGE`` seconds; never a
folder, a link or a reparse point, and a refusal of the system leaves the file. ``sweep_soon``
runs it in a thread of its own (a share may be slow).
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import re
import secrets
import stat
import tempfile
import threading
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable

import pymupdf

from app.engine import document
from app.engine.document import DocumentError
from app.engine.journal import lock_fd, unlock_fd

log = logging.getLogger(__name__)

DELAY = 30.0
MIN_DELAY = 1.0
MAX_DELAY = 60.0
ENV_DELAY = "EDITEUR_PDF_SECOURS_DELAI"
INTERVALS = (30, 60, 120, 300)  # step 58: the intervals the view « Options » offers, seconds
TICK = 0.5
FOLDER_NAME = "secours"
SWEEP_AGE = 24 * 3600
MAX_TITLE = 60  # characters of the title in a name proposed, cut on a word
UNTITLED = "Sans titre.pdf"  # the name proposed without a readable title
DEFAULT_NAMES = {"sans titre.pdf", "document.pdf", "copie de secours.pdf"}
FILE_ATTRIBUTE_REPARSE_POINT = 0x400

OWN = secrets.token_hex(8)
_ID = re.compile(r"^[0-9a-f]{16}$")
_FILE = re.compile(r"^\.?([0-9a-f]{16})(?:\.(?:pdf|json|lock)|-[^/\\]*\.tmp)$")

_files_lock = threading.Lock()
_start_lock = threading.Lock()
_gen = 0                       # moved by forget: a copy taken before it is never written after
_own_fd: int | None = None     # the lock held on <OWN>.lock while the copy exists
_where: Path | None = None     # the folder the copy of this process is written to
_written: tuple | None = None  # the state copied last
_pending_since: float | None = None
_thread: threading.Thread | None = None
_settings: Callable[[], dict] | None = None   # step 58: see configure()


def folder() -> Path:
    from app.routes.preferences import preferences_path

    return preferences_path().parent / FOLDER_NAME


def configure(settings: Callable[[], dict] | None) -> None:
    """The function that answers the settings stored by the view « Options » (step 58)."""
    global _settings
    _settings = settings


def _stored() -> dict:
    if _settings is None:
        return {}
    try:
        got = _settings()
    except Exception as exc:  # noqa: BLE001  a setting never stops the copies
        log.warning("settings of the copies not read: %s", type(exc).__name__)
        return {}
    return got if isinstance(got, dict) else {}


def enabled() -> bool:
    """False once the user turned the copies of rescue off (step 58)."""
    return _stored().get("secours") is not False


def delay() -> float:
    value = DELAY
    raw = os.environ.get(ENV_DELAY, "").strip()
    if not raw:
        chosen = _stored().get("secours_intervalle")
        if type(chosen) is int and chosen in INTERVALS:
            return float(chosen)
    if raw:
        with contextlib.suppress(ValueError):
            value = float(raw)
    if value != value:  # NaN
        value = DELAY
    return min(max(value, MIN_DELAY), MAX_DELAY)


def remote(path: Path) -> bool:
    """Whether ``path`` is on a share: a UNC path, or a drive Windows says remote."""
    text = str(path)
    if text.startswith("\\\\?\\UNC\\") or (text.startswith(("\\\\", "//")) and not text.startswith("\\\\?\\")):
        return True
    if os.name != "nt":
        return False
    drive = os.path.splitdrive(os.path.abspath(text.removeprefix("\\\\?\\")))[0]
    if not drive:
        return False
    import ctypes

    try:
        return ctypes.windll.kernel32.GetDriveTypeW(drive + "\\") == 4  # DRIVE_REMOTE
    except (AttributeError, OSError):
        return False


# ---- the files of one copy ------------------------------------------------------------------

def _claim(cid: str, where: Path) -> int | None:
    """The lock of the copy ``cid`` taken without waiting, or None when its owner holds it."""
    try:
        fd = os.open(where / f"{cid}.lock", os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0), 0o600)
    except OSError:
        return None
    try:
        lock_fd(fd)
    except OSError:
        os.close(fd)
        return None
    return fd


def _remove(where: Path, cid: str) -> None:
    """The bytes, the metadata and the temporaries of the copy ``cid`` (never its lock)."""
    for name in (f"{cid}.pdf", f"{cid}.json"):
        with contextlib.suppress(FileNotFoundError, OSError):
            (where / name).unlink()
    with contextlib.suppress(OSError):
        for entry in where.glob(f".{cid}-*.tmp"):
            with contextlib.suppress(OSError):
                entry.unlink()


def _release(fd: int, where: Path, cid: str) -> None:
    """Let go of the lock; its file goes too when nothing of the copy is left."""
    unlock_fd(fd)
    with contextlib.suppress(OSError):
        os.close(fd)
    if not (where / f"{cid}.pdf").exists() and not (where / f"{cid}.json").exists():
        with contextlib.suppress(OSError):
            (where / f"{cid}.lock").unlink()


def _write_file(where: Path, final: str, data: bytes) -> None:
    fd, tmp = tempfile.mkstemp(prefix=f".{OWN}-", suffix=".tmp", dir=where)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        document.replace_flushed(tmp, where / final)
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(tmp)
        raise


def forget() -> None:
    """Remove the copy of this process (see the head)."""
    global _gen, _own_fd, _where, _written, _pending_since
    with _files_lock:
        _gen += 1
        _written = None
        _pending_since = None
        where, fd = _where, _own_fd
        _where = _own_fd = None
        if where is not None:
            _remove(where, OWN)
        if fd is not None:
            _release(fd, where, OWN)


def _modified(s) -> bool:
    return s.doc is not None and s.state_id != s.saved_id


def tick(now: float | None = None) -> bool:
    """One look of the thread: True when a copy was written."""
    global _pending_since
    now = time.monotonic() if now is None else now
    s = document._s
    if not _modified(s) or not enabled():   # step 58: turned off, no copy is kept
        if _where is not None or _written is not None:
            forget()
        _pending_since = None
        return False
    marker = (id(s), s.state_id)
    if marker == _written:
        return False
    if _pending_since is None:
        _pending_since = now
    if now - _pending_since < delay():
        return False
    return _write_copy(marker)


def _write_copy(marker: tuple) -> bool:
    global _own_fd, _where, _written, _pending_since
    gen = _gen
    if not document._lock.acquire(blocking=False):
        return False  # a computation holds the document: the next tick tries again
    try:
        s = document._s
        if not _modified(s) or (id(s), s.state_id) != marker:
            return False
        data = document._snapshot(s.doc)
        meta = {"name": s.name, "path": s.path,
                "saved": datetime.now().isoformat(timespec="seconds"),
                "encrypted": s.password is not None}
    finally:
        document._lock.release()
    where = folder()
    if remote(where):
        _written = marker  # never on a share; nothing fails
        return False
    try:
        where.mkdir(parents=True, exist_ok=True)
        with _files_lock:
            if gen != _gen:
                return False
            if _own_fd is None:
                fd = _claim(OWN, where)
                if fd is None:
                    return False
                _own_fd, _where = fd, where
            where = _where
        _write_file(where, f"{OWN}.pdf", data)
        with _files_lock:
            if gen != _gen:  # forgotten meanwhile (saved, closed): nothing of it is left
                _remove(where, OWN)
                return False
            _write_file(where, f"{OWN}.json", json.dumps(meta, ensure_ascii=False).encode("utf-8"))
            _written = marker
            _pending_since = None
        return True
    except OSError as exc:
        log.warning("copy of rescue not written: %s", type(exc).__name__)
        return False


def _adopt(where: Path, data: bytes, meta: dict, marker: tuple, gen: int) -> bool:
    """Write ``data`` at once as the copy of this process, for the state ``marker`` (a copy left
    just taken): True once it is on the disk, under the lock of this process. False (nothing
    written, the copy left to be kept) when the document was closed meanwhile or the writing
    failed."""
    global _own_fd, _where, _written, _pending_since
    try:
        with _files_lock:
            if gen != _gen:
                return False
            if _own_fd is None:
                fd = _claim(OWN, where)
                if fd is None:
                    return False
                _own_fd, _where = fd, where
            mine = _where
            _write_file(mine, f"{OWN}.pdf", data)
            _write_file(mine, f"{OWN}.json", json.dumps(meta, ensure_ascii=False).encode("utf-8"))
            _written = marker
            _pending_since = None
        return True
    except OSError as exc:
        log.warning("copy of rescue not adopted: %s", type(exc).__name__)
        return False


def _run() -> None:
    while True:
        time.sleep(TICK)
        try:
            tick()
        except Exception as exc:  # noqa: BLE001  the thread never ends
            log.warning("copy of rescue failed: %s", type(exc).__name__)


def start() -> None:
    """Start the thread of the copies and register ``forget`` on every close (once)."""
    global _thread
    with _start_lock:
        if _thread is not None:
            return
        document.on_close(forget)
        _thread = threading.Thread(target=_run, name="secours", daemon=True)
        _thread.start()


# ---- the copies left -----------------------------------------------------------------------

def _check_id(cid: Any) -> str:
    if not isinstance(cid, str) or not _ID.match(cid) or cid == OWN:
        raise DocumentError("secours_gone", "no such copy of rescue", status=404)
    return cid


def _meta(where: Path, cid: str) -> dict | None:
    try:
        meta = json.loads((where / f"{cid}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(meta, dict) or not isinstance(meta.get("name"), str):
        return None
    return meta


def _readable(data: bytes) -> bool:
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception:  # noqa: BLE001
        return False
    try:
        return bool(doc.is_pdf and (doc.needs_pass or doc.page_count >= 1))
    except Exception:  # noqa: BLE001
        return False
    finally:
        doc.close()


def _entry(where: Path, cid: str) -> dict | None:
    pdf = where / f"{cid}.pdf"
    meta = _meta(where, cid)
    if not pdf.exists() and not (where / f"{cid}.json").exists():
        return None
    try:
        data = pdf.read_bytes()
        stamp = datetime.fromtimestamp(pdf.stat().st_mtime).isoformat(timespec="seconds")
    except OSError:
        data, stamp = b"", None
    saved = meta.get("saved") if meta else None
    return {"id": cid,
            "name": meta["name"] if meta else None,
            "time": saved if isinstance(saved, str) else stamp,
            "encrypted": bool(meta and meta.get("encrypted")),
            "readable": meta is not None and _readable(data)}


def orphans() -> list[dict]:
    """The copies of other processes whose lock is free (their process ended)."""
    where = folder()
    if not where.is_dir():
        return []
    ids = set()
    with contextlib.suppress(OSError):
        for item in where.iterdir():
            found = _FILE.match(item.name)
            if found:
                ids.add(found.group(1))
    out = []
    for cid in sorted(ids - {OWN}):
        fd = _claim(cid, where)
        if fd is None:
            continue  # alive: another tab
        try:
            entry = _entry(where, cid)
            if entry is None:
                _remove(where, cid)  # temporaries of a process killed while it wrote
            else:
                out.append(entry)
        finally:
            _release(fd, where, cid)
    out.sort(key=lambda e: e["time"] or "", reverse=True)
    return out


def _held(cid: str) -> tuple[Path, int]:
    where = folder()
    if not (where / f"{cid}.pdf").exists() and not (where / f"{cid}.json").exists():
        raise DocumentError("secours_gone", "the copy of rescue was already taken or thrown",
                            status=404)
    fd = _claim(cid, where)
    if fd is None:
        raise DocumentError("secours_taken", "the copy of rescue is held by another tab", status=409)
    return where, fd


def take(cid: Any, password: str | None = None, discard: bool = False) -> dict:
    """Open the copy ``cid`` as the open document, modified, attached to its path of origin."""
    cid = _check_id(cid)
    where, fd = _held(cid)
    try:
        meta = _meta(where, cid)
        try:
            data = (where / f"{cid}.pdf").read_bytes()
        except FileNotFoundError:
            raise DocumentError("secours_gone", "the copy of rescue was already taken or thrown",
                                status=404) from None
        except OSError:
            raise DocumentError("secours_unreadable", "the copy of rescue cannot be read",
                                status=422) from None
        if meta is None:
            raise DocumentError("secours_unreadable", "the copy of rescue cannot be read", status=422)
        origin = meta.get("path")
        origin = origin if isinstance(origin, str) and origin and "\x00" not in origin \
            and os.path.isabs(origin) else None
        with document._lock:
            try:
                document.open_bytes(data, name=meta["name"] or "Copie de secours.pdf", path=origin,
                                    password=password, discard=discard)
            except DocumentError as error:
                if error.code == "not_pdf":
                    raise DocumentError("secours_unreadable", "the copy of rescue cannot be read",
                                        status=422) from None
                raise
            # never saved since: modified whatever the history, as convert.py does for its images
            document._s.saved_id = -1
            info = document.info()
            s = document._s
            marker = (id(s), s.state_id)
            gen = _gen
            own_meta = {"name": s.name, "path": s.path,
                        "saved": datetime.now().isoformat(timespec="seconds"),
                        "encrypted": s.password is not None}
        # the copy left goes only once its bytes are the copy of this process (B02)
        if _adopt(where, data, own_meta, marker, gen):
            _remove(where, cid)
        return info
    finally:
        _release(fd, where, cid)


def throw(cid: Any) -> list[dict]:
    """Remove the copy ``cid``; the copies left then."""
    cid = _check_id(cid)
    where, fd = _held(cid)
    try:
        _remove(where, cid)
    finally:
        _release(fd, where, cid)
    return orphans()


# ---- the name proposed -------------------------------------------------------------------

_FORBIDDEN = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]')
_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
             *(f"LPT{i}" for i in range(1, 10))}


def clean_title(text: Any) -> str:
    """``text`` as a part of a file name Windows accepts, at most MAX_TITLE characters cut on a
    word (one word longer than the bound is cut at it), no final space or dot; "" when nothing
    readable is left or when what is left is a reserved name of Windows."""
    if not isinstance(text, str):
        return ""
    title = " ".join(_FORBIDDEN.sub(" ", text).split())
    if len(title) > MAX_TITLE:
        space = title.rfind(" ", 0, MAX_TITLE + 1)
        title = title[:space] if space > 0 else title[:MAX_TITLE]
    title = title.rstrip(" .")
    if title.split(".")[0].strip().upper() in _RESERVED:
        return ""
    return title if re.search(r"\w", title) else ""


def file_name(title: str, today: date) -> str:
    if not title:
        return UNTITLED
    return f"{today.isoformat()} {title}.pdf"


def suggested_name(today: date | None = None) -> str:
    with document._lock:
        doc = document._require()
        s = document._s
        if s.path:
            return os.path.basename(s.path)
        if (s.name or "").casefold() not in DEFAULT_NAMES:
            return s.name
        title = clean_title((doc.metadata or {}).get("title"))
        if not title:
            for page in doc.pages(0, min(doc.page_count, 3)):
                for text in page.get_text("text").splitlines():
                    title = clean_title(text)
                    if title:
                        break
                if title:
                    break
    return file_name(title, today or date.today())


# ---- the temporaries left next to a PDF -------------------------------------------------------

def sweep(where: str, now: float | None = None) -> list[str]:
    """Remove the old ``.~*.tmp`` regular files of ``where`` (see the head); the names removed."""
    now = time.time() if now is None else now
    removed = []
    try:
        entries = os.scandir(where)
    except OSError:
        return removed
    with entries:
        for entry in entries:
            name = entry.name
            if not (name.startswith(".~") and name.endswith(".tmp")):
                continue
            try:
                st = entry.stat(follow_symlinks=False)
                if not stat.S_ISREG(st.st_mode) or entry.is_symlink():
                    continue
                if getattr(st, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT:
                    continue
                if now - st.st_mtime <= SWEEP_AGE:
                    continue
                os.remove(entry.path)
                removed.append(name)
            except OSError:
                continue  # held by another program, access refused: left in place
    return removed


def sweep_soon(pdf_path: str | None) -> None:
    """``sweep`` of the folder of ``pdf_path``, in a thread of its own; never raises."""
    if not isinstance(pdf_path, str) or not pdf_path:
        return
    with contextlib.suppress(Exception):
        where = os.path.dirname(os.path.abspath(pdf_path))
        threading.Thread(target=sweep, args=(where,), name="sweep", daemon=True).start()
