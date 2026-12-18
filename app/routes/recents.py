"""Step 47, the home screen: the files opened lately, the pinned ones, and the tabs of the last session.

The store is ``recents.json`` in the folder of the preferences (the parent of the file that
``EDITEUR_PDF_PREFERENCES`` names, next to ``preferences.json``; the tests always set it). It holds
nothing but paths, dates and pins::

    {"recents": [{"path": "C:\\...\\a.pdf", "opened": "2026-11-29T10:12:00", "pinned": false}, ...],
     "session": ["C:\\...\\a.pdf", ...], "previous": ["C:\\...\\b.pdf", ...]}

``POST /open`` and ``POST /session`` answer ``{"kept"}`` only (they are told in the background,
no list is drawn from them); every other route answers the list as ``GET`` gives it.

* ``recents``: most recent first, one entry per file (compared without the case of the letters
  on Windows). ``MAX_RECENTS`` entries that are not pinned at most, plus the pinned ones, which are
  outside that bound (``MAX_PINNED`` only guards the file against a page gone wrong).
* ``session``: the paths open in the tabs of the window now, written by the host page at every
  change of its tabs (opening, closing, « Enregistrer sous »), so that a window closed by any way
  (the cross, « Fermer de force », a crash) leaves the tabs it had.
* ``previous``: the session of the launch before, offered by the home screen. ``POST /start``
  (the host page, once per load) moves ``session`` there.

Every process of the window (one child per tab, step 34) writes this one file: each reading and
each change holds ``recents.lock`` of the same folder (``msvcrt.locking``, ``fcntl.flock`` out of
Windows), released by the system if the process dies, so two tabs never write over each other
and a replacement never meets a reader. The writing goes through a temporary file of the same
folder (``.recents-*.tmp``), then a replacement; a writing removes the temporary files a process
killed while writing left (B04).

A list present but unreadable is never replaced in silence (B06): a reading refused by another
program is tried again for ``READ_WAIT``, then the route fails with ``recents_unreadable`` and
writes nothing; a byte order mark is read; a file that is no list at all is moved to
``recents.unreadable.json`` (``recents.unreadable.2.json`` and on when a copy is there, B13)
before the list starts again empty.

« Ne plus garder les fichiers récents » (``POST /keep {"keep": false}``) writes the empty marker
``recents.off`` in the folder and deletes every file of the list (``recents.json``, the
temporary copies, the copy set aside): from then on nothing is written, the session included,
until ``{"keep": true}``. The marker holds no path. A deletion another program refuses (it holds
the file open) is tried again for ``ERASE_WAIT``, then the route fails with ``recents_not_erased``;
the marker stays, and every reading or change of any process tries the deletion again, so the paths
go as soon as the file is free; meanwhile the list answers ``"left": true`` (B10).

The presence of each file is asked by probes run in parallel, all bounded by ``PROBE_WAIT``: a file
on a share that does not answer never holds the list. A probe that has not answered gives
``unreachable``, as does a path whose volume or share is absent; ``missing`` is a file absent from a
volume that answers. One probe per path runs at a time, so a share that hangs costs one thread
per path, never one per reading. ``probe`` is the function the tests replace.

This module never opens nor reads a file of the list, and never writes a path to a log or to a
message of error.
"""

from __future__ import annotations

import contextlib
import json
import ntpath
import os
import tempfile
import threading
import time
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Body, Depends

from app import icone_recents
from app.engine.document import DocumentError, replace_flushed
from app.routes.preferences import preferences_path

router = APIRouter(prefix="/api/recents", dependencies=[Depends(icone_recents.after_change)])  # step 54

MAX_RECENTS = 20
MAX_PINNED = 100
MAX_SESSION = 30
MAX_PATH = 4096
PROBE_WAIT = 0.8   # seconds a reading waits for the probes of its paths, all together
LOCK_WAIT = 5.0    # seconds a change waits for the other processes of the window
READ_LOCK_WAIT = 0.5   # seconds the home screen waits for them (GET, /start): the page asks again (B11)

STORE_NAME = "recents.json"
LOCK_NAME = "recents.lock"
OFF_NAME = "recents.off"
TEMP_PREFIX, TEMP_SUFFIX = ".recents-", ".tmp"   # the copies _save writes before the replacement
ASIDE_NAME = "recents.unreadable.json"   # a store that was no list at all, set aside (B06)
READ_WAIT = 1.0    # seconds a reading refused by another program is tried again
ERASE_WAIT = 0.5   # seconds a deletion refused by another program is tried again (B10)

_THREAD_LOCK = threading.RLock()


def folder() -> Path:
    return preferences_path().parent


def store_path() -> Path:
    return folder() / STORE_NAME


def kept() -> bool:
    """False once « Ne plus garder les fichiers récents » was asked (the marker exists)."""
    return not (folder() / OFF_NAME).exists()


# ---- the lock shared by the processes ----------------------------------------------------------

def _lock_fd(fd: int) -> None:
    if os.name == "nt":
        import msvcrt

        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock_fd(fd: int) -> None:
    with contextlib.suppress(OSError):
        if os.name == "nt":
            import msvcrt

            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_UN)


def open_lock(path: Path, read: bool = False) -> int | None:
    """The lock file ``path`` open to be locked by ``_lock_fd``. Step 65 (B16, B22), the rule of a
    read: it neither creates the lock nor opens it for writing; it opens it for reading when it is
    there, and gets None when it cannot (missing, a folder, read only to another program, held
    without share): the read then goes on without it, so that a damaged lock blocks only the
    writes. A write opens or creates it, and its OSError goes up (refused with its own code)."""
    flags = getattr(os, "O_BINARY", 0)
    if read:
        try:
            return os.open(path, os.O_RDONLY | flags)
        except OSError:
            return None
    return os.open(path, os.O_RDWR | os.O_CREAT | flags, 0o600)


def _busy() -> DocumentError:
    return DocumentError("recents_busy", "the list of recent files stays held by another window",
                         status=503)


@contextlib.contextmanager
def _locked(create: bool = True, wait: float | None = None):
    """Hold the store for this thread and every other process, within ``wait`` seconds (LOCK_WAIT
    when None), else ``recents_busy``; yields False when there is no folder yet and ``create`` is
    false (a reading then has nothing to read)."""
    # a change waits for the other threads as long as they take; a reading only ``wait`` seconds
    if not _THREAD_LOCK.acquire(timeout=-1 if wait is None else wait):
        raise _busy()
    deadline = time.monotonic() + (LOCK_WAIT if wait is None else wait)
    try:
        where = folder()
        if not where.is_dir():
            if not create:
                yield False
                return
            try:
                where.mkdir(parents=True, exist_ok=True)
            except OSError as error:
                raise _write_error(error) from error
        try:
            fd = os.open(where / LOCK_NAME, os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0), 0o600)
        except OSError as error:
            raise _write_error(error) from error
        try:
            while True:
                try:
                    _lock_fd(fd)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise _busy() from None
                    time.sleep(0.01)
            try:
                yield True
            finally:
                _unlock_fd(fd)
        finally:
            os.close(fd)
    finally:
        _THREAD_LOCK.release()


def _write_error(error: OSError) -> DocumentError:
    # the text of an OSError names the path: only its number goes out
    return DocumentError("recents_write_failed", "the list of recent files could not be written "
                         f"(error {getattr(error, 'errno', None)})", status=422)


# ---- the store ---------------------------------------------------------------------------------

def _key(path: str) -> str:
    """What two spellings of one path share (separators, case of the letters on Windows)."""
    return os.path.normcase(os.path.normpath(path))


def _valid_path(path: Any) -> bool:
    """An absolute path that can name a file: no control character (Windows refuses them in a
    name), nothing that UTF-8 cannot write (half a character, B14). Every control character is
    refused, C0, DEL and C1 alike (Unicode category Cc, 65 B20)."""
    if not (isinstance(path, str) and 0 < len(path) <= MAX_PATH and (os.path.isabs(path) or ntpath.isabs(path))):
        return False
    try:
        path.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return not any(unicodedata.category(c) == "Cc" for c in path)


def _valid_date(text: Any) -> bool:
    if not isinstance(text, str):
        return False
    try:
        datetime.fromisoformat(text)
    except ValueError:
        return False
    return True


def _trim(entries: list[dict], keep: str | None = None) -> list[dict]:
    """One entry per file (the first of the order given wins), every pinned entry kept (outside
    the bound), MAX_RECENTS entries that are not pinned. The order is the order of the openings.
    ``keep`` (a key) is an entry that is never cut: the bound then cuts the oldest of the others."""
    seen = set()
    unique = []
    for entry in entries:
        key = _key(entry["path"])
        if key not in seen:
            seen.add(key)
            unique.append(entry)
    held = keep is not None and any(not e["pinned"] and _key(e["path"]) == keep for e in unique)
    kept_entries = []
    pinned = others = 0
    for entry in unique:
        if entry["pinned"]:
            if pinned < MAX_PINNED:
                pinned += 1
                kept_entries.append(entry)
        elif held and _key(entry["path"]) == keep:
            kept_entries.append(entry)
        elif others < MAX_RECENTS - (1 if held else 0):
            others += 1
            kept_entries.append(entry)
    return kept_entries


def _paths(items: Any) -> list[str]:
    paths: list[str] = []
    keys = set()
    for path in items if isinstance(items, list) else []:
        # a tab holds a PDF: anything else in a session is no tab of the window (B07)
        if _valid_path(path) and path.lower().endswith(".pdf") and _key(path) not in keys:
            keys.add(_key(path))
            paths.append(path)
    return paths[:MAX_SESSION]


def _empty() -> dict:
    return {"recents": [], "session": [], "previous": []}


def _unreadable(error: OSError) -> DocumentError:
    # the text of an OSError names the path: only its number goes out
    return DocumentError("recents_unreadable", "the list of recent files could not be read, another "
                         f"program may hold it (error {getattr(error, 'errno', None)})", status=503)


def _read_store() -> bytes | None:
    """The bytes of the store, None when there is none. A reading refused (another program holds
    the file: an antivirus, a backup, an editor) is tried again for READ_WAIT seconds, then raises
    ``recents_unreadable``: a list present is never taken for an empty one."""
    path = store_path()
    deadline = time.monotonic() + READ_WAIT
    while True:
        try:
            return path.read_bytes()
        except FileNotFoundError:
            return None
        except OSError as error:
            if time.monotonic() >= deadline:
                raise _unreadable(error) from None
            time.sleep(0.05)


def _asides() -> list[Path]:
    """The copies set aside: ASIDE_NAME, then ``recents.unreadable.2.json`` and on."""
    stem, suffix = ASIDE_NAME.rsplit(".", 1)
    try:
        return [p for p in folder().iterdir() if p.name == ASIDE_NAME
                or (p.name.startswith(stem + ".") and p.name.endswith("." + suffix)
                    and p.name[len(stem) + 1:-len(suffix) - 1].isdigit())]
    except OSError:
        return []


def _set_aside() -> None:
    """A store that is no list at all is moved to ASIDE_NAME of the same folder, or to the first
    free ``recents.unreadable.N.json`` when a copy is there already (B13): no copy ever replaces
    another, so the list that starts again empty never replaces one in silence."""
    target, number = folder() / ASIDE_NAME, 1
    stem, suffix = ASIDE_NAME.rsplit(".", 1)
    while target.exists():
        number += 1
        target = folder() / f"{stem}.{number}.{suffix}"
    try:
        os.replace(store_path(), target)
    except FileNotFoundError:
        pass
    except OSError as error:
        raise _write_error(error) from error


def _load(aside: bool = False) -> dict:
    """The store, every unknown or invalid part dropped; a missing file is empty. A byte order
    mark (the Notepad of Windows) is read. A file that is no list at all is empty, set aside
    first when ``aside`` (before a writing). Called with the lock held."""
    raw = _read_store()
    if raw is None or not raw.strip():
        return _empty()
    # UTF-16 with its byte order mark (an editor saved it so, B12), else UTF-8 with or without one
    utf16 = raw[:2] in (b"\xff\xfe", b"\xfe\xff")
    try:
        data = json.loads(raw.decode("utf-16" if utf16 else "utf-8-sig"))
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        if aside:
            _set_aside()
        return _empty()
    entries = []
    for item in data.get("recents") if isinstance(data.get("recents"), list) else []:
        if isinstance(item, dict) and _valid_path(item.get("path")) and _valid_date(item.get("opened")):
            entries.append({"path": item["path"], "opened": item["opened"], "pinned": item.get("pinned") is True})
    return {"recents": _trim(entries), "session": _paths(data.get("session")),
            "previous": _paths(data.get("previous"))}


def _temps() -> list[Path]:
    """The temporary copies of the list in the folder (never a file of another prefix, such as
    the ``.preferences-*.tmp`` of the preferences)."""
    try:
        return [p for p in folder().iterdir()
                if p.name.startswith(TEMP_PREFIX) and p.name.endswith(TEMP_SUFFIX) and p.is_file()]
    except OSError:
        return []


def _drop_temps(strict: bool) -> None:
    """Delete the temporary copies of the list. Called with the lock held: every writer holds it
    while its copy exists, so any copy found was left by a process that died while writing (a
    child of the window killed by « Fermer de force »). ``strict`` raises when one stays."""
    for temp in _temps():
        try:
            temp.unlink(missing_ok=True)
        except OSError as error:
            if strict:
                raise _write_error(error) from error


def _save(store: dict) -> None:
    """Write through a temporary file of the same folder, then replace: never half a file.
    Called with the lock held."""
    path = store_path()
    try:
        _drop_temps(strict=False)
        fd, temp = tempfile.mkstemp(prefix=TEMP_PREFIX, suffix=TEMP_SUFFIX, dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(store, handle, ensure_ascii=False)
            replace_flushed(temp, path)
        except BaseException:
            Path(temp).unlink(missing_ok=True)
            raise
    except OSError as error:
        raise _write_error(error) from error


def read(wait: float | None = None) -> dict:
    """The store as it is now (empty when the list is not kept); ``wait``: see _locked."""
    with _locked(create=False, wait=wait) as there:
        if not there:
            return _empty()
        if not kept():
            _erase()   # what a refused deletion left goes as soon as the file is free (B10)
            return _empty()
        return _load()


def _change(fn, wait: float | None = None) -> dict:
    """Read, change by ``fn(store)`` and write, the lock held through all three (``wait``: see
    _locked); nothing is written while the list is not kept (what a refused deletion left is
    deleted again)."""
    with _locked(wait=wait) as _there:
        if not kept():
            _erase()
            return _empty()
        store = _load(aside=True)
        fn(store)
        _save(store)
        return store


def record_open(path: str, now: datetime | None = None) -> dict:
    """The file of `path` was opened or saved: first of the list, its pin kept."""
    path = os.path.normpath(path)
    key = _key(path)

    def change(store):
        pinned = any(e["pinned"] for e in store["recents"] if _key(e["path"]) == key)
        others = [e for e in store["recents"] if _key(e["path"]) != key]
        opened = (now or datetime.now()).isoformat(timespec="seconds")
        store["recents"] = _trim([{"path": path, "opened": opened, "pinned": pinned}, *others])

    return _change(change)


def set_pinned(path: str, pinned: bool) -> dict:
    """Pin or unpin one entry; no change ever drops the entry it changes.

    An unpinned entry goes back among the recents at the place of its date of opening: when there
    were MAX_RECENTS of them already, the oldest of the others leaves, never the file unpinned.
    A pin asked once MAX_PINNED entries are pinned changes nothing (the entry stays a recent)."""
    key = _key(path)

    def change(store):
        entries = store["recents"]
        found = [e for e in entries if _key(e["path"]) == key]
        if not found or found[0]["pinned"] == pinned:
            return
        entry = found[0]
        if pinned:
            if sum(e["pinned"] for e in entries) >= MAX_PINNED:
                return
            entry["pinned"] = True
            store["recents"] = _trim(entries)
            return
        entry["pinned"] = False
        store["recents"] = _trim(entries, keep=key)

    return _change(change)


def remove(path: str) -> dict:
    def change(store):
        store["recents"] = [e for e in store["recents"] if _key(e["path"]) != _key(path)]

    return _change(change)


def clear() -> dict:
    """« Effacer la liste »: every entry that is not pinned; a pinned one leaves by its own button."""
    def change(store):
        store["recents"] = [e for e in store["recents"] if e["pinned"]]

    return _change(change)


def set_session(paths: list[str]) -> dict:
    def change(store):
        store["session"] = _paths([os.path.normpath(p) for p in paths])

    return _change(change)


def start_session(wait: float | None = None) -> dict:
    """A launch of the window: the tabs it left become the session offered; ``wait``: see _locked."""
    def change(store):
        store["previous"] = store["session"]
        store["session"] = []

    return _change(change, wait=wait)


def _erase() -> bool:
    """One try to delete every file of the list (the store, the copy set aside, the temporary
    copies; never a file of another prefix). True when none stays. Called with the lock held."""
    gone = True
    for path in (store_path(), *_asides(), *_temps()):
        try:
            path.unlink(missing_ok=True)
        except OSError:
            gone = False   # another program holds it (an antivirus, a backup): tried again later
    return gone


def _erase_for(wait: float) -> bool:
    """_erase tried again for ``wait`` seconds while another program refuses a deletion."""
    deadline = time.monotonic() + wait
    while not _erase():
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.05)
    return True


def _not_erased() -> DocumentError:
    return DocumentError("recents_not_erased", "the list of recent files could not be erased, another "
                         "program holds its file; it is erased as soon as the file is free", status=503)


def _sweep() -> bool:
    """While the list is not kept, every reading and every change of any process tries again to
    delete what stays of it (B10). True when no file of the list stays."""
    with _locked(create=False, wait=READ_LOCK_WAIT) as there:
        return not there or kept() or _erase()


def set_kept(keep: bool) -> None:
    """« Ne plus garder les fichiers récents » (False): the marker, then every file of the list
    deleted (the store, the copy set aside, the temporary copies a killed process left). A deletion
    another program refuses is tried again for ERASE_WAIT, then raises ``recents_not_erased``: the
    marker stays (nothing more is written) and every later reading or change tries again (B10).
    True takes the marker away, once nothing of the old list stays (else the list stopped would
    come back): it raises ``recents_not_erased`` too, the marker kept. The marker is empty."""
    with _locked():
        marker = folder() / OFF_NAME
        if keep and not marker.exists():
            return
        if not keep:
            try:
                marker.touch()
            except OSError as error:
                raise _write_error(error) from error
        if not _erase_for(ERASE_WAIT):
            raise _not_erased()
        if keep:
            try:
                marker.unlink(missing_ok=True)
            except OSError as error:
                raise _write_error(error) from error


# ---- the probes ---------------------------------------------------------------------------------

def probe(path: str) -> str:
    """``ok``, ``missing`` or ``unreachable`` (the volume or the share of the path is absent).
    Asks the system about the path only: the file is never opened."""
    try:
        if os.path.isfile(path):
            return "ok"
        drive = ntpath.splitdrive(path)[0] if os.name == "nt" or "\\" in path else ""
        if drive and not os.path.isdir(drive + "\\"):
            return "unreachable"
        # the share may have come back between the two questions: asked once more (step 73)
        if drive and os.path.isfile(path):
            return "ok"
    except (OSError, ValueError):
        return "missing"
    return "missing"


class _Probe:
    def __init__(self, path: str) -> None:
        self.done = threading.Event()
        self.state = "unreachable"
        self.path = path

    def run(self, key: str) -> None:
        try:
            self.state = probe(self.path)
        except Exception:  # noqa: BLE001 - a probe that fails says only that the file is not there
            self.state = "missing"
        finally:
            self.done.set()
            with _PROBES_LOCK:
                if _PROBES.get(key) is self:
                    del _PROBES[key]


_PROBES: dict[str, _Probe] = {}
_PROBES_LOCK = threading.Lock()


def states(paths: list[str], wait: float | None = None) -> dict[str, str]:
    """The state of each path, all probed at once, within ``wait`` seconds together."""
    deadline = time.monotonic() + (PROBE_WAIT if wait is None else wait)
    running: dict[str, _Probe] = {}
    for path in paths:
        key = _key(path)
        if key in running:
            continue
        with _PROBES_LOCK:
            found = _PROBES.get(key)
            if found is None:
                found = _PROBES[key] = _Probe(path)
                threading.Thread(target=found.run, args=(key,), daemon=True,
                                 name="recents-probe").start()
        running[key] = found
    answer = {}
    for path in paths:
        found = running[_key(path)]
        found.done.wait(max(0.0, deadline - time.monotonic()))
        answer[path] = found.state if found.done.is_set() else "unreachable"
    return answer


def _split(path: str) -> tuple[str, str]:
    return ntpath.split(path) if "\\" in path else os.path.split(path)


def described(store: dict | None = None) -> dict:
    """The answer of every route: the store, with the name, the folder and the state of each file."""
    on = kept()
    # ``left`` (present only when true): the list is not kept, yet a file of it stays on the disk
    # (another program holds it); the page then never says that nothing is kept any more (B10)
    left = not on and not _sweep()
    store = (read() if store is None else store) if on else _empty()
    known = states([e["path"] for e in store["recents"]] + store["previous"])
    recents = []
    for entry in store["recents"]:
        where, name = _split(entry["path"])
        recents.append({**entry, "name": name, "folder": where, "state": known[entry["path"]]})
    previous = [{"path": p, "name": _split(p)[1], "state": known[p]} for p in store["previous"]]
    answer = {"kept": on, "recents": recents, "previous": previous}
    if left:
        answer["left"] = True
    return answer


# ---- the routes ---------------------------------------------------------------------------------

def _refuse(detail: str) -> DocumentError:
    return DocumentError("recents_bad_request", detail, status=422)


def _path_of(body: Any, *others: str) -> str:
    if not isinstance(body, dict) or set(body) != {"path", *others} or not _valid_path(body["path"]):
        raise _refuse('the body must name one absolute "path"')
    return body["path"]


@router.get("")
def get_recents() -> dict:
    # the home screen is never held by a lock not given back: the page asks again (B11)
    return described(read(READ_LOCK_WAIT))


@router.post("/start")
def post_start(body: Any = Body(None)) -> dict:
    if body not in (None, {}):
        raise _refuse("the body must be empty")
    return described(start_session(READ_LOCK_WAIT))


@router.post("/open")
def post_open(body: Any = Body(None)) -> dict:
    path = _path_of(body)
    if states([path])[path] != "missing":  # never a file that is not there
        record_open(path)
    return {"kept": kept()}


@router.post("/check")
def post_check(body: Any = Body(None)) -> dict:
    path = _path_of(body)
    return {"state": states([path])[path]}


@router.post("/pin")
def post_pin(body: Any = Body(None)) -> dict:
    path = _path_of(body, "pinned")
    if not isinstance(body["pinned"], bool):
        raise _refuse('"pinned" must be true or false')
    return described(set_pinned(path, body["pinned"]))


@router.post("/remove")
def post_remove(body: Any = Body(None)) -> dict:
    return described(remove(_path_of(body)))


@router.post("/clear")
def post_clear(body: Any = Body(None)) -> dict:
    if body not in (None, {}):
        raise _refuse("the body must be empty: a pinned file leaves by its own button")
    return described(clear())


@router.post("/session")
def post_session(body: Any = Body(None)) -> dict:
    if (not isinstance(body, dict) or set(body) != {"paths"} or not isinstance(body["paths"], list)
            or len(body["paths"]) > 4 * MAX_SESSION or not all(_valid_path(p) for p in body["paths"])):
        raise _refuse('the body must be {"paths": [absolute paths]}')
    set_session(body["paths"])
    return {"kept": kept()}


@router.get("/keep")
def get_keep() -> dict:
    """Step 58: whether the recents are kept, without the probe of the files of GET (the view
    « Options » asks it)."""
    return {"kept": kept()}


@router.post("/keep")
def post_keep(body: Any = Body(None)) -> dict:
    if not isinstance(body, dict) or set(body) != {"keep"} or not isinstance(body["keep"], bool):
        raise _refuse('the body must be {"keep": true | false}')
    set_kept(body["keep"])
    return described()
