"""The files of the optional readers of tables: installed after a click, checked, removed.

Two modes, each installed and removed by itself: ``rapide`` (PP-OCRv6 small and SLANet_plus) and
``poussee`` (PaddleOCR-VL 1.8 in 8 bits, served by llama.cpp, with the finder of tables and PP-OCRv6
small as its checker). A mode is a set of pieces (``MODES``); a piece shared by both is downloaded
once and leaves with the last mode that uses it.

Exception to the convention 3 of CLAUDE.md, given by the human on 2026-12-25: the pieces come from the
GitHub page of PurePDF, after a click only, with the signed checks of the update. The list of the
pieces (``ia.json`` and ``ia.json.sig``, beside ``latest.json``) is signed by the same key, and says
``"kind": "purepdf-ia"``, so that neither file can be taken for the other. Each piece is one zip under
the releases of the repository; the list gives its size and SHA-256, and those of every file in it.
Every address, redirections included, is checked by ``app.mise_a_jour``.

On the disk, under ``folder()``::

    <mode>.json, <mode>.json.sig      the signed list the mode was installed from, written last
    pieces/<name>-<digest>/<file>     a piece, whole or absent (made beside, then renamed)
    ia.lock                           held while a window installs or removes

A mode is installed when its list is there, signed, and each of its pieces whole. An installation cut
(network, altered file, disk full) leaves the pieces already whole for the next try, and touches
nothing of the other mode; one cancelled, or a mode removed, leaves only what the other mode uses.
Nothing here loads nor runs a file of a piece; ``check`` reads every byte again before a use.
"""

from __future__ import annotations

import contextlib
import errno
import hashlib
import hmac
import json
import os
import platform
import queue
import re
import secrets
import shutil
import sys
import threading
import time
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

from app import mise_a_jour
from app.mise_a_jour import Cancelled, Source, UpdateError

LIST_NAME = "ia.json"
FORMAT = 1
# mode -> its pieces; the lists published must hold them all
MODES = {
    "rapide": ("calcul", "mots", "grille"),
    "poussee": ("calcul", "mots", "reperage", "moteur", "lecteur"),
}
PIECES = tuple(dict.fromkeys(piece for pieces in MODES.values() for piece in pieces))
MAX_LIST = 256 * 1024
MAX_PIECE = 3 * 1024 ** 3
MAX_FILES = 64
LET_GO = 3.0           # seconds left to Windows to let go the files of a program just ended
SPARE = 200 * 1024 ** 2   # bytes left free on the disk after an installation
_NAME = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9._-]{0,98}[A-Za-z0-9])?$")
_ZIP = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}\.zip$")
_FULL = (errno.ENOSPC, errno.EDQUOT)
SOURCE = mise_a_jour.PRODUCTION   # a test of the same process replaces it


def folder() -> Path:
    """Local to this PC: more than a gigabyte never follows a roaming profile."""
    override = os.environ.get("EDITEUR_PDF_PREFERENCES")
    if override:
        return Path(override).parent / "ia"
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "EditeurPDF" / "ia"


def abi() -> str:
    """What a compiled piece is made for: this Python on this processor."""
    return f"cp{sys.version_info.major}{sys.version_info.minor}-{sys.platform}-{platform.machine().lower()}"


def reason() -> str | None:
    """Why the readers cannot be had here, or None: ``systeme`` outside Windows on a 64-bit PC."""
    if sys.platform != "win32" or platform.machine().lower() != "amd64":
        return "systeme"
    return None


# ---- the signed list -----------------------------------------------------------------------------

def _is_size(value, limit: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 0 < value <= limit


def _is_digest(value) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def parse(raw: bytes, signature: bytes, source: Source) -> dict:
    """The pieces of a list, once its signature and every field are checked."""
    if not mise_a_jour.signature_valid(raw, signature, source.public_key):
        raise UpdateError("signature", "the list is not signed by the key of the application")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        raise UpdateError("manifest", "not JSON") from None
    if not isinstance(data, dict) or data.get("kind") != "purepdf-ia":
        raise UpdateError("manifest", "not a list of pieces")
    if data.get("format") != FORMAT:
        raise UpdateError("version", "a list for another version of PurePDF")
    pieces = data.get("pieces")
    if not isinstance(pieces, dict) or set(pieces) != set(PIECES):
        raise UpdateError("manifest", "pieces")
    for piece in pieces.values():
        if not isinstance(piece, dict) or not _is_digest(piece.get("sha256")) or not _is_size(piece.get("size"), MAX_PIECE):
            raise UpdateError("manifest", "piece")
        url = piece.get("url")
        if not (isinstance(url, str) and mise_a_jour.allowed_url(url, source.hosts)
                and urlsplit(url).path.startswith(source.download_prefix)
                and _ZIP.match(urlsplit(url).path.rsplit("/", 1)[-1])):
            raise UpdateError("address", "piece")
        files = piece.get("files")
        if not isinstance(files, list) or not 0 < len(files) <= MAX_FILES:
            raise UpdateError("manifest", "files")
        for one in files:
            if not (isinstance(one, dict) and isinstance(one.get("name"), str) and _NAME.match(one["name"])
                    and _is_digest(one.get("sha256")) and _is_size(one.get("size"), MAX_PIECE)):
                raise UpdateError("manifest", "file")
        if len({one["name"].lower() for one in files}) != len(files):
            raise UpdateError("manifest", "the same file twice")
        if piece.get("abi") not in (None, abi()):
            raise UpdateError("version", "a piece made for another version of PurePDF")
    return pieces


def piece_folder(name: str, piece: dict) -> Path:
    return folder() / "pieces" / f"{name}-{piece['sha256'][:24]}"


def whole(name: str, piece: dict) -> bool:
    """Whether every file of the piece is there, with its size."""
    try:
        return all((piece_folder(name, piece) / one["name"]).stat().st_size == one["size"] for one in piece["files"])
    except OSError:
        return False


def _record(mode: str) -> dict | None:
    """The pieces of the list a mode was installed from, or None."""
    try:
        raw = (folder() / f"{mode}.json").read_bytes()
        return parse(raw, (folder() / f"{mode}.json.sig").read_bytes(), SOURCE)
    except (OSError, UpdateError):
        return None


def installed(mode: str) -> dict | None:
    """``{piece: (folder, its entry in the list)}`` of an installed mode, or None."""
    pieces = _record(mode) if reason() is None else None
    if pieces is None or not all(whole(name, pieces[name]) for name in MODES[mode]):
        return None
    return {name: (piece_folder(name, pieces[name]), pieces[name]) for name in MODES[mode]}


def check(mode: str, names=None) -> dict[str, str]:
    """``{piece: folder}`` of an installed mode, every byte read again: what a use starts from.
    ``UpdateError`` ``absent`` or ``checksum``."""
    found = installed(mode)
    if found is None:
        raise UpdateError("absent", mode)
    out = {}
    for name in names or MODES[mode]:
        place, piece = found[name]
        listed = {one["name"].lower() for one in piece["files"]}
        try:   # a library left beside the others could be loaded in the place of one of Windows
            strangers = {p.name.lower() for p in place.iterdir()} - listed
        except OSError:
            strangers = {name}
        if strangers or not all(mise_a_jour.file_matches(place / one["name"], one["size"], one["sha256"])
                                for one in piece["files"]):
            with contextlib.suppress(OSError):   # no longer whole: « Installer » brings it back
                place.rename(place.with_name(f"vieux-{secrets.token_hex(8)}"))
            raise UpdateError("checksum", name)
        out[name] = str(place)
    return out


# ---- one window at a time ------------------------------------------------------------------------

@contextlib.contextmanager
def _alone():
    """The folder for this window alone; ``UpdateError`` ``busy`` when another one holds it."""
    folder().mkdir(parents=True, exist_ok=True)
    fd = os.open(folder() / "ia.lock", os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0), 0o600)
    if not mise_a_jour._try_lock(fd):
        os.close(fd)
        raise UpdateError("busy", "another window installs or removes")
    try:
        yield
    finally:
        mise_a_jour._unlock(fd)


def _held_elsewhere() -> bool:
    if JOB.mode is not None or not (folder() / "ia.lock").exists():
        return False
    try:
        with _alone():
            return False
    except UpdateError:
        return True
    except OSError:
        return False


_HALVES = ("neuf-", "vieux-")   # a piece being written, a piece set aside


def _tidy() -> None:
    """What an editor closed in the middle left goes at the first look at the state, once: a download
    ends with its process, and up to a gigabyte would stay without a second try."""
    try:
        if any(p.name.startswith(_HALVES) for p in (folder() / "pieces").iterdir()):
            with _alone():
                _sweep(halves=True)
        JOB.tidied = True
    except FileNotFoundError:
        JOB.tidied = True
    except (OSError, UpdateError):
        pass   # another window works there


def _sweep(halves: bool = False) -> None:
    """Under ``_alone``: every folder of ``pieces`` that no installed mode uses goes. ``halves``: only
    the pieces unfinished or set aside; the whole ones serve the next try."""
    kept = set()
    for mode, names in MODES.items():
        pieces = _record(mode)
        if pieces is not None:
            kept |= {piece_folder(name, pieces[name]).name for name in names}
    with contextlib.suppress(OSError):
        for place in (folder() / "pieces").iterdir():
            if place.name in kept or (halves and not place.name.startswith(_HALVES)):
                continue
            if place.is_dir() and not place.is_junction() and not place.is_symlink():
                shutil.rmtree(place, ignore_errors=True)
            else:
                with contextlib.suppress(OSError):
                    place.unlink()


# ---- the installation ----------------------------------------------------------------------------

class _Job:
    """What this window does now: one installation at most, and how the last one of each mode ended."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.mode: str | None = None
        self.done = 0
        self.total = 0
        self.cancel = threading.Event()
        self.errors: dict[str, str] = {}
        self.tidied = False


JOB = _Job()


def _written(handle, data: bytes) -> None:
    try:
        handle.write(data)
    except OSError as error:
        raise UpdateError("disk" if error.errno in _FULL else "write", type(error).__name__) from None


def _fetch(piece: dict, target: Path, source: Source, job: _Job) -> None:
    """The zip of a piece in ``target``, its size and SHA-256 checked."""
    response = mise_a_jour._open(piece["url"], source, mise_a_jour.DOWNLOAD_TIMEOUT)
    stop, chunks = threading.Event(), queue.Queue(maxsize=8)
    threading.Thread(target=mise_a_jour._reader, args=(response, chunks, stop), daemon=True, name="ia-read").start()
    digest, done = hashlib.sha256(), 0
    try:
        with open(target, "wb") as handle:
            while True:
                if job.cancel.is_set():
                    raise Cancelled()
                try:
                    chunk = chunks.get(timeout=mise_a_jour.CANCEL_POLL)
                except queue.Empty:
                    continue
                if isinstance(chunk, UpdateError):
                    raise chunk
                if not chunk:
                    break
                done += len(chunk)
                if done > piece["size"]:
                    raise UpdateError("size", "longer than announced")
                _written(handle, chunk)
                digest.update(chunk)
                job.done += len(chunk)
    finally:
        stop.set()
    if done != piece["size"]:
        raise UpdateError("size", "shorter than announced")
    if not hmac.compare_digest(digest.hexdigest(), piece["sha256"]):
        raise UpdateError("checksum", "SHA-256 differs")


def _unpack(piece: dict, archive: Path, into: Path, job: _Job) -> None:
    """The files of the list, no other, each checked as it is written; no name of the zip is followed."""
    wanted = {one["name"]: one for one in piece["files"]}
    try:
        with zipfile.ZipFile(archive) as z:
            held = z.infolist()
            if sorted(x.filename for x in held) != sorted(wanted):
                raise UpdateError("checksum", "the archive does not hold the files of the list")
            for x in held:
                one, digest, done = wanted[x.filename], hashlib.sha256(), 0
                with z.open(x) as read, open(into / one["name"], "xb") as handle:
                    while chunk := read.read(1024 * 1024):
                        if job.cancel.is_set():
                            raise Cancelled()
                        done += len(chunk)
                        if done > one["size"]:
                            raise UpdateError("size", "a file longer than announced")
                        _written(handle, chunk)
                        digest.update(chunk)
                    handle.flush()
                    os.fsync(handle.fileno())
                if done != one["size"] or not hmac.compare_digest(digest.hexdigest(), one["sha256"]):
                    raise UpdateError("checksum", "a file differs from the list")
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError, ValueError):
        raise UpdateError("checksum", "not a sound archive") from None


def _free(needed: int) -> None:
    if shutil.disk_usage(folder()).free < needed + SPARE:
        raise UpdateError("disk", "not enough room")


def install(mode: str, source: Source, job: _Job) -> None:
    """The whole installation, in the thread that calls it. ``UpdateError`` or ``Cancelled``."""
    with _alone():
        raw = mise_a_jour._read_bounded(source.base_url + LIST_NAME, source, MAX_LIST)
        signature = mise_a_jour._read_bounded(source.base_url + LIST_NAME + ".sig", source, mise_a_jour.MAX_SIGNATURE)
        pieces = parse(raw, signature, source)
        missing = [name for name in MODES[mode] if not whole(name, pieces[name])]
        job.total = sum(pieces[name]["size"] for name in missing)
        _sweep(halves=True)   # left by an editor closed in the middle: it would count as room taken
        room = [sum(one["size"] for one in pieces[name]["files"]) for name in missing]
        _free(sum(room) + max((pieces[name]["size"] for name in missing), default=0))
        root = folder() / "pieces"
        root.mkdir(exist_ok=True)
        try:
            for name in missing:
                piece, final = pieces[name], piece_folder(name, pieces[name])
                work = root / f"neuf-{secrets.token_hex(8)}"
                work.mkdir()
                try:
                    archive = work / "archive"
                    _fetch(piece, archive, source, job)
                    (work / "contenu").mkdir()
                    _unpack(piece, archive, work / "contenu", job)
                    if final.exists():   # the leftover of a damaged piece
                        final.rename(root / f"vieux-{secrets.token_hex(8)}")
                    (work / "contenu").rename(final)
                finally:
                    shutil.rmtree(work, ignore_errors=True)
            if job.cancel.is_set():
                raise Cancelled()
            for name, data in ((f"{mode}.json.sig", signature), (f"{mode}.json", raw)):
                part = folder() / f"{name}.neuf"
                part.write_bytes(data)
                os.replace(part, folder() / name)
        except Cancelled:
            _sweep()   # what the user stopped leaves nothing behind
            raise
        _sweep()


def start_install(mode: str) -> bool:
    """« Installer »: the installation in a thread of its own; False when one runs, or nothing to do."""
    source = SOURCE
    if mode not in MODES or reason() is not None or installed(mode) is not None:
        return False
    with JOB.lock:
        if JOB.mode is not None:
            return False
        JOB.mode, JOB.done, JOB.total = mode, 0, 0
        JOB.cancel = threading.Event()
        JOB.errors.pop(mode, None)

    def run() -> None:
        code = None
        try:
            install(mode, source, JOB)
        except Cancelled:
            pass
        except UpdateError as error:
            code = error.code
        except OSError as error:
            code = "disk" if error.errno in _FULL else "write"
        except Exception:  # noqa: BLE001 - a failure of any kind installs nothing, and says so
            code = "write"
        finally:
            with JOB.lock:
                if code is not None and not JOB.cancel.is_set():
                    JOB.errors[mode] = code
                JOB.mode = None

    threading.Thread(target=run, daemon=True, name="ia-install").start()
    return True


def cancel_install(mode: str) -> None:
    with JOB.lock:
        if JOB.mode == mode:
            JOB.cancel.set()
        JOB.errors.pop(mode, None)


def _aside(place: Path) -> Path:
    """The folder of a piece, renamed; ``OSError`` when a program holds it for more than ``LET_GO``."""
    aside, end = place.with_name(f"vieux-{secrets.token_hex(8)}"), time.monotonic() + LET_GO
    while True:
        try:
            place.rename(aside)
            return aside
        except PermissionError:
            if time.monotonic() > end:
                raise
            time.sleep(0.1)


def remove(mode: str) -> None:
    """« Désinstaller »: the list of the mode, then the pieces no other mode uses. A piece that a
    program holds refuses to be renamed: everything is put back, and ``in_use`` is said."""
    if not folder().exists():
        return
    with _alone():
        shared: set[Path] = set()
        for other, names in MODES.items():
            pieces = _record(other) if other != mode else None
            if pieces is not None:
                shared |= {piece_folder(name, pieces[name]) for name in names}
        mine = _record(mode)
        moved: list[tuple[Path, Path]] = []
        try:
            for name in MODES[mode] if mine is not None else ():
                place = piece_folder(name, mine[name])
                if place in shared or not place.exists():
                    continue
                moved.append((place, _aside(place)))
            (folder() / f"{mode}.json").unlink(missing_ok=True)
        except OSError:
            for place, aside in moved:
                with contextlib.suppress(OSError):
                    aside.rename(place)
            raise UpdateError("in_use", mode) from None
        with contextlib.suppress(OSError):
            (folder() / f"{mode}.json.sig").unlink(missing_ok=True)
        _sweep()
    JOB.errors.pop(mode, None)


def status() -> dict:
    """``{available, reason, modes: {mode: {installed, phase, progress, error, size}}}``.

    ``phase``: ``absent``, ``installation`` (with ``progress`` ``{done, total}``, bytes),
    ``installe`` or ``ailleurs`` (another window installs or removes). ``error``: how the last try
    ended (``network``, ``signature``, ``checksum``, ``size``, ``disk``, ``write``, ``busy``,
    ``address``, ``manifest``, ``version``), ``altere`` for a mode whose files are gone or cut."""
    why = reason()
    out = {"available": why is None, "reason": why, "modes": {}}
    if why is None and JOB.mode is None and not JOB.tidied:
        _tidy()
    elsewhere = why is None and _held_elsewhere()
    for mode in MODES:
        running = JOB.mode == mode
        found = None if running else installed(mode)
        error = JOB.errors.get(mode)
        if found is None and not running and error is None and why is None and (folder() / f"{mode}.json").exists():
            error = "altere"
        out["modes"][mode] = {
            "installed": found is not None,
            "phase": "installation" if running else "installe" if found else "ailleurs" if elsewhere else "absent",
            "progress": {"done": min(JOB.done, JOB.total), "total": JOB.total} if running else None,
            "error": None if found or running else error,
            "size": sum(one["size"] for _, piece in found.values() for one in piece["files"]) if found else None,
        }
    return out
