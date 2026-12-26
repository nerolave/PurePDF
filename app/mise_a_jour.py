"""Update of PurePDF from GitHub (step 77): read, check, download, install at the closing.

Not an operation on a PDF, so not in ``app.engine``; standard library only (the window process
imports this module at its end, and it must stay light). The exception to the convention 3 of
CLAUDE.md, given by the human on 2026-12-16: read once a day, or on demand, the last version on
github.com/nerolave/PurePDF, and download the installer after a click; switched off in the
options; no data of the documents sent.

What is read, and from where (``Source``, the values of production by default):

* ``latest.json`` and ``latest.json.sig`` under ``BASE_URL`` (raw.githubusercontent.com, the
  branch ``main`` of the repository). ``latest.json`` holds ``version``, ``release_date``,
  ``download_url``, ``sha256``, ``size`` (bytes) and ``notes`` (a text, or a list of texts);
  ``latest.json.sig`` holds, in base64 on one line, the signature RSASSA-PKCS1-v1_5 SHA-256
  (RSA 3072) of the exact bytes of ``latest.json``, made by ``packaging/signer_mise_a_jour.py``
  with the private key of the human, which never leaves his PC. ``PUBLIC_KEY`` below is the
  public half. The signature is checked here in pure Python: ``pow(s, e, n)``, then the whole
  block expected (``00 01 FF..FF 00 DigestInfo SHA-256``) compared byte for byte, never a
  lenient reading of the padding.
* The installer at ``download_url``, read from ``latest.json`` and never made from a name: it
  must be under ``https://github.com/nerolave/PurePDF/releases/download/``.

Every hop, redirections included, is checked by ``allowed_url``: ``https`` only, a host of the
closed list ``HOSTS`` (github.com and raw.githubusercontent.com under ``/nerolave/PurePDF/``,
and the download servers of GitHub), no user, no other port. A hop refused stops everything.
Short timeouts, no cookie, nothing in the request but its address and the ``User-Agent``
« PurePDF ». The opener has no handler for ``http``, ``ftp``, ``file`` nor ``data``.

Before an installation, all of these hold, else nothing is installed, the partial file is
removed and the version in place stays usable: the signature of ``latest.json`` is valid; its
version is strictly higher than ``app.__version__`` (numbers compared, ``1.10 > 1.9``); the file
downloaded has the exact size and SHA-256 of ``latest.json``. It is written as ``<name>.part``
and renamed only after these checks, and checked again just before the installer starts.

The state lives in ``mise_a_jour.json`` of the folder of the preferences (``%APPDATA%\\EditeurPDF``,
or the folder of ``EDITEUR_PDF_PREFERENCES``), written through a temporary file then replaced.
Every tab of the window is its own process: each reading, change and writing of the state holds
``mise_a_jour.lock`` beside it (``_held``), across processes; a state that cannot be read is
never taken for an empty one (``StateBusy``, nothing written), and an option unknown in a file
that exists reads as off, so that the automatic reading never comes back by itself. It holds
the option, the day of the last automatic reading, the version ignored, « Plus tard », the last
``latest.json`` checked with its signature (checked again at every reading), the installer
ready, the installation asked, the documents to open again. The installer goes to the folder
``mise-a-jour`` beside it. The other files of that folder (preferences, options, signatures
kept, mentions, recent files) are never read nor written here.

The update exists in the Windows executable installed by its installer (``sys.frozen``, Windows,
``unins000.exe`` of Inno Setup beside the executable) and, asked by the human on 2026-12-24, in the
Mac kit run from its own folder (``app.mise_a_jour_mac.kit_folder``): ``update_available``. The
Python kit, a run from the repository or a folder of the executable copied by hand make no network
call, show neither point nor box, and tell the page (``available`` false); no variable of the
environment changes that.

On a Mac, the files read are ``latest-mac.json`` and ``latest-mac.json.sig``: same place, same
fields, same key, but the address is the one of a kit, a ``.zip``. Neither edition takes the file of
the other: the end of the name of the download is checked (``_file_name``). The zip is installed by
``PurePDF.command`` of the kit (see ``app/mise_a_jour_mac.py``).

Tests: every function takes the source; the routes use ``SOURCE``, which a test in the same
process replaces, and a source other than ``PRODUCTION`` has the whole path in any edition. With
the source of production, no network call is ever made while ``EDITEUR_PDF_PREFERENCES`` is set
(the tests set it always; the application never does), so that no test reads GitHub.
"""

from __future__ import annotations

import base64
import contextlib
import datetime
import hashlib
import hmac
import http.client
import json
import os
import queue
import re
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from app import __version__, mise_a_jour_mac

try:  # the lock across processes: msvcrt on Windows, fcntl elsewhere
    import msvcrt
except ImportError:  # pragma: no cover - not Windows
    msvcrt = None
    import fcntl

BASE_URL = "https://raw.githubusercontent.com/nerolave/PurePDF/main/"
MANIFEST_NAME = "latest.json"
SIGNATURE_NAME = "latest.json.sig"
MAC_MANIFEST_NAME = "latest-mac.json"
REPOSITORY = "/nerolave/PurePDF/"
DOWNLOAD_PREFIX = REPOSITORY + "releases/download/"
HOSTS = {
    "github.com": REPOSITORY,
    "raw.githubusercontent.com": REPOSITORY,
    "objects.githubusercontent.com": "/",
    "release-assets.githubusercontent.com": "/",
}
USER_AGENT = "PurePDF"
TIMEOUT = 10.0            # seconds of one connection or one reading of the network
DOWNLOAD_TIMEOUT = 30.0
MAX_MANIFEST = 64 * 1024
MAX_SIGNATURE = 4096
MAX_INSTALLER = 1024 ** 3
MAX_REDIRECTS = 5
MAX_NOTES = 20
CHUNK = 256 * 1024
CANCEL_POLL = 0.2         # seconds between two looks at a cancel while a reading may be stalled
LEFT_INSTALLER = 3600.0   # seconds after which an installer no state names is a leftover
STALE_PART = 60.0         # seconds without growth after which a .part is the leftover of a process gone
KEY_BITS = 3072
INSTALLER_ARGS = ("/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/MISEAJOUR=1")

# RSA 3072, made on the PC of the human by packaging/signer_mise_a_jour.py cle (2026-12-17); the
# private key is in %APPDATA%\PurePDF-signature, never in the repository.
PUBLIC_KEY = (int(
    "c9f94cfcdd88faea4fed825bbc1a3e9cf8e4e059aa5152b907bb0155e6c4e5fb"
    "69135f30aa995231236717c48fbae7569ea5378d2e6c94afff3b7f703f5f1fa7"
    "c57cbe755ad37d0f1825968b7c2a1aa5ba70beb82d7f0dbc5368e4f88c3d1e75"
    "e130bba39de84985fcf0133ce48ab0d308ac97b93f65354a19c4aeba7a0373af"
    "19e7d95b8a3fe706e9026a2db7c3e4338dbd515ea76ff67e116889fbd55c6637"
    "77f0cf825a6636ad6d82f4acfceb4b991bb913371e279477e3bb4a2a4df36a20"
    "11a74fb2d9a46d92bb1fb394a22ad8c149b52ae33fbc7e8ed38f9fce0250dee2"
    "1c243887b844d5059edb0e3a050f329c6be3f49e345a26f3fa611fe768162e03"
    "d17d514a471f406adbcd39805e62169fa9fa1d96a4e77bb4322c95dd8ae7c7d4"
    "9e190063862e039fe01a8177e096bae086d2305dea877aaa8ff917e7417d60f1"
    "958d71ce93a58b2935c4b06804752b8a2887c089e93946559681550769f1d397"
    "93444ed7ccb29b5ebe1c2dbc47a25ec6aba6aca91d5f381a8da26c5dab0b15b7",
    16), 65537)

# DigestInfo of SHA-256 (RFC 8017, section 9.2, note 1)
SHA256_PREFIX = bytes.fromhex("3031300d060960864801650304020105000420")
_VERSION = re.compile(r"^\d{1,4}(?:\.\d{1,4}){1,3}$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SHA256 = re.compile(r"^[0-9a-fA-F]{64}$")
_FILE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}\.exe$")
_KIT_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}\.zip$")   # on a Mac


class UpdateError(Exception):
    """A refusal or a failure, by a code the page translates (``signature``, ``version``, ...)."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


class Cancelled(Exception):
    """The download was cancelled by the user."""


@dataclass(frozen=True)
class Source:
    """Where and how the update is read; the defaults are those of production."""

    base_url: str = BASE_URL
    public_key: tuple = PUBLIC_KEY
    hosts: dict = field(default_factory=lambda: dict(HOSTS))
    download_prefix: str = DOWNLOAD_PREFIX
    context: ssl.SSLContext | None = None   # None: ssl.create_default_context(), the store of Windows
    proxies: dict | None = None             # None: the proxies of the system
    timeout: float = TIMEOUT


PRODUCTION = Source()
SOURCE = PRODUCTION   # the routes read it; a test of the same process replaces it


def update_available(source: Source | None = None) -> bool:
    """Whether the update exists here: with the source of production, only in the Windows
    executable installed by its installer and in the Mac kit; with a source put in place by a
    test of the same process, always."""
    source = SOURCE if source is None else source
    if source is not PRODUCTION:
        return True
    kit = mise_a_jour_mac.kit_folder()
    if kit is not None:
        return mise_a_jour_mac.writable(kit)
    if not getattr(sys, "frozen", False) or sys.platform != "win32":
        return False
    return (Path(sys.executable).resolve().parent / "unins000.exe").is_file()


def network_allowed(source: Source) -> bool:
    """No network outside the installed executable and the Mac kit, nor with the source of production while the
    tests' preferences are in place."""
    if source is not PRODUCTION:
        return True
    return update_available(source) and not os.environ.get("EDITEUR_PDF_PREFERENCES")


# ---- signature ---------------------------------------------------------------------------------

def expected_block(message: bytes, size: int) -> bytes:
    """EMSA-PKCS1-v1_5 of ``message`` with SHA-256, on ``size`` bytes."""
    digest = SHA256_PREFIX + hashlib.sha256(message).digest()
    return b"\x00\x01" + b"\xff" * (size - len(digest) - 3) + b"\x00" + digest


def verify(message: bytes, signature: bytes, public_key: tuple) -> bool:
    """Whether ``signature`` is the RSASSA-PKCS1-v1_5 SHA-256 signature of ``message``."""
    try:
        n, e = int(public_key[0]), int(public_key[1])
    except (TypeError, ValueError, IndexError):
        return False
    if n.bit_length() < KEY_BITS or e < 3 or e % 2 == 0:
        return False
    size = (n.bit_length() + 7) // 8
    if not isinstance(signature, (bytes, bytearray)) or len(signature) != size:
        return False
    s = int.from_bytes(signature, "big")
    if s >= n:
        return False
    block = pow(s, e, n).to_bytes(size, "big")
    return hmac.compare_digest(block, expected_block(message, size))


def decode_signature(text: bytes) -> bytes | None:
    """The bytes of ``latest.json.sig`` (base64 on one line), or None."""
    try:
        cleaned = bytes(text).strip()
        if not cleaned or len(cleaned) > MAX_SIGNATURE or b"\n" in cleaned:
            return None
        return base64.b64decode(cleaned, validate=True)
    except (ValueError, TypeError):
        return None


def signature_valid(message: bytes, signature_file: bytes, public_key: tuple = PUBLIC_KEY) -> bool:
    signature = decode_signature(signature_file)
    return signature is not None and verify(message, signature, public_key)


# ---- versions ----------------------------------------------------------------------------------

def version_key(text: str) -> tuple[int, ...] | None:
    if not isinstance(text, str) or not _VERSION.match(text):
        return None
    return tuple(int(part) for part in text.split("."))


def newer(candidate: str, current: str | None = None) -> bool:
    """Whether ``candidate`` is strictly higher than ``current`` (the version in place by default),
    number by number."""
    a, b = version_key(candidate), version_key(__version__ if current is None else current)
    if a is None or b is None:
        return False
    width = max(len(a), len(b))
    return a + (0,) * (width - len(a)) > b + (0,) * (width - len(b))


# ---- addresses ---------------------------------------------------------------------------------

def allowed_url(url: str, hosts: dict) -> bool:
    """Whether ``url`` is ``https`` on a host of ``hosts`` under its path, nothing else."""
    if not isinstance(url, str) or not url.isascii() or any(c in url for c in "\\ \t\r\n\x00"):
        return False
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return False
    if parts.scheme != "https" or parts.username is not None or parts.password is not None:
        return False
    host = (parts.hostname or "").lower()
    place = host if port in (None, 443) else f"{host}:{port}"
    prefix = hosts.get(place)
    if not host or prefix is None:
        return False
    path = parts.path or "/"
    if prefix != "/":
        lowered = path.lower()
        if "%2e" in lowered or "%2f" in lowered or "%5c" in lowered:
            return False
        if any(segment in (".", "..") for segment in path.split("/")):
            return False
    return path.startswith(prefix)


class _CheckedRedirects(urllib.request.HTTPRedirectHandler):
    """Every redirection is checked before it is followed; one refused stops everything."""

    max_redirections = MAX_REDIRECTS

    def __init__(self, hosts: dict) -> None:
        super().__init__()
        self.hosts = hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed_url(newurl, self.hosts):
            raise UpdateError("address", "redirection refused")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def opener(source: Source) -> urllib.request.OpenerDirector:
    """HTTPS only, checked redirections, no cookie, the User-Agent « PurePDF » alone."""
    built = urllib.request.OpenerDirector()
    proxy = (urllib.request.ProxyHandler(source.proxies) if source.proxies is not None
             else urllib.request.ProxyHandler())
    for handler in (proxy,
                    urllib.request.HTTPSHandler(context=source.context or ssl.create_default_context()),
                    _CheckedRedirects(source.hosts),
                    urllib.request.HTTPDefaultErrorHandler(),
                    urllib.request.HTTPErrorProcessor()):
        built.add_handler(handler)
    built.addheaders = [("User-Agent", USER_AGENT)]
    return built


def _open(url: str, source: Source, timeout: float):
    if not network_allowed(source):
        raise UpdateError("network", "no network in the tests with the source of production")
    if not allowed_url(url, source.hosts):
        raise UpdateError("address", "address refused")
    try:
        response = opener(source).open(urllib.request.Request(url, method="GET"), timeout=timeout)
    except UpdateError:
        raise
    except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException) as error:
        raise UpdateError("network", type(error).__name__) from None
    if response is None:   # a scheme without handler: never reached, every address is checked first
        raise UpdateError("address", "no handler")
    if not allowed_url(response.geturl(), source.hosts) or response.status != 200:
        response.close()
        raise UpdateError("address", "final address or status refused")
    return response


def _read_bounded(url: str, source: Source, limit: int) -> bytes:
    response = _open(url, source, source.timeout)
    try:
        data = b""
        while len(data) <= limit:
            chunk = response.read(limit + 1 - len(data))
            if not chunk:
                break
            data += chunk
    except (OSError, ValueError, http.client.HTTPException) as error:
        raise UpdateError("network", type(error).__name__) from None
    finally:
        response.close()
    if len(data) > limit:
        raise UpdateError("manifest", "too large")
    return data


# ---- latest.json ---------------------------------------------------------------------------------

@dataclass(frozen=True)
class Release:
    version: str
    release_date: str
    download_url: str
    sha256: str
    size: int
    notes: tuple

    def public(self) -> dict:
        """What the page shows."""
        return {"version": self.version, "release_date": self.release_date,
                "notes": list(self.notes), "size": self.size}


def _file_name() -> re.Pattern:
    """The names of the file this edition downloads: a kit on a Mac, an installer on Windows."""
    return _KIT_NAME if mise_a_jour_mac.kit_folder() is not None else _FILE_NAME


def parse_manifest(raw: bytes, signature_file: bytes, source: Source = PRODUCTION) -> Release:
    """The release of ``latest.json``, once its signature and every field are checked."""
    if not signature_valid(raw, signature_file, source.public_key):
        raise UpdateError("signature", "latest.json is not signed by the key of the application")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        raise UpdateError("manifest", "not JSON") from None
    if not isinstance(data, dict):
        raise UpdateError("manifest", "not an object")
    version, date, url = data.get("version"), data.get("release_date"), data.get("download_url")
    digest, size, notes = data.get("sha256"), data.get("size"), data.get("notes", [])
    if version_key(version) is None:
        raise UpdateError("manifest", "version")
    if not isinstance(date, str) or not _DATE.match(date):
        raise UpdateError("manifest", "release_date")
    if not isinstance(digest, str) or not _SHA256.match(digest):
        raise UpdateError("manifest", "sha256")
    if not isinstance(size, int) or isinstance(size, bool) or not 0 < size <= MAX_INSTALLER:
        raise UpdateError("manifest", "size")
    if not (isinstance(url, str) and allowed_url(url, source.hosts)
            and urlsplit(url).path.startswith(source.download_prefix)
            and _file_name().match(urlsplit(url).path.rsplit("/", 1)[-1])):
        raise UpdateError("address", "download_url")
    if isinstance(notes, str):
        notes = [notes]
    if not isinstance(notes, list) or len(notes) > MAX_NOTES or \
            not all(isinstance(n, str) and 0 < len(n.strip()) <= 500 for n in notes):
        raise UpdateError("manifest", "notes")
    return Release(version, date, url, digest.lower(), size, tuple(n.strip() for n in notes))


def fetch_release(source: Source = PRODUCTION) -> tuple[Release, bytes, bytes]:
    """Read ``latest.json`` and its signature, check them; the release and both raw files."""
    name, signed = MANIFEST_NAME, SIGNATURE_NAME
    if mise_a_jour_mac.kit_folder() is not None:
        name, signed = MAC_MANIFEST_NAME, MAC_MANIFEST_NAME + ".sig"
    raw = _read_bounded(source.base_url + name, source, MAX_MANIFEST)
    signature = _read_bounded(source.base_url + signed, source, MAX_SIGNATURE)
    return parse_manifest(raw, signature, source), raw, signature


# ---- the state -----------------------------------------------------------------------------------

def folder() -> Path:
    override = os.environ.get("EDITEUR_PDF_PREFERENCES")
    if override:
        return Path(override).parent
    base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(base) / "EditeurPDF"


def state_path() -> Path:
    return folder() / "mise_a_jour.json"


def download_folder() -> Path:
    return folder() / "mise-a-jour"


_STATE_LOCK = threading.RLock()   # this process; _held adds the lock across processes
_held_depth = 0                   # how many _held of the thread holding _STATE_LOCK are open
_lock_fd: int | None = None
LOCK_NAME = "mise_a_jour.lock"
LOCK_WAIT = 5.0      # seconds a change waits for another tab before it is refused, nothing written
READ_WAIT = 2.0      # seconds a reading waits for a file another tab is replacing


class StateBusy(OSError):
    """The state could not be read or locked: nothing is written (the routes answer 422)."""


def _try_lock(fd: int) -> bool:
    try:
        if msvcrt is not None:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def _unlock(fd: int) -> None:
    try:
        if msvcrt is not None:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        else:
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


@contextlib.contextmanager
def _held():
    """The state for this thread alone, across threads and processes (re-entrant)."""
    global _held_depth, _lock_fd
    with _STATE_LOCK:
        if _held_depth == 0:
            lock = folder() / LOCK_NAME
            lock.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(lock, os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0), 0o600)
            end = time.monotonic() + LOCK_WAIT
            while not _try_lock(fd):
                if time.monotonic() >= end:
                    os.close(fd)
                    raise StateBusy("another tab holds the state of the update")
                time.sleep(0.01)
            _lock_fd = fd
        _held_depth += 1
        try:
            yield
        finally:
            _held_depth -= 1
            if _held_depth == 0:
                fd, _lock_fd = _lock_fd, None
                _unlock(fd)


def _clean_paths(items) -> list[str]:
    if not isinstance(items, list):
        return []
    return [p for p in items if isinstance(p, str) and 0 < len(p) < 4096 and "\x00" not in p][:100]


def _read_text() -> str | None:
    """The text of the state file, None when there is no file; ``StateBusy`` when it exists but
    cannot be read (another tab replacing it) for ``READ_WAIT`` seconds."""
    end = time.monotonic() + READ_WAIT
    while True:
        try:
            return state_path().read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        except (OSError, UnicodeDecodeError):
            if time.monotonic() >= end:
                raise StateBusy("the state of the update cannot be read") from None
            time.sleep(0.01)


def read_state() -> dict:
    """The state, every unknown or invalid value dropped. No file reads empty (the option is then
    on by default); a file that exists but cannot be read raises ``StateBusy``, never reads empty;
    a damaged file, or one without a valid option, reads with the option off."""
    text = _read_text()
    if text is None:
        return {}
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        return {"auto": False}
    state: dict = {"auto": data["auto"] if isinstance(data.get("auto"), bool) else False}
    for key in ("last_auto", "later"):
        if isinstance(data.get(key), str) and _DATE.match(data[key]):
            state[key] = data[key]
    for key in ("ignored", "later_version"):
        if version_key(data.get(key)) is not None:
            state[key] = data[key]
    for key in ("manifest", "signature"):
        if isinstance(data.get(key), str) and len(data[key]) < 2 * MAX_MANIFEST:
            state[key] = data[key]
    ready = data.get("ready")
    if isinstance(ready, dict) and version_key(ready.get("version")) is not None \
            and isinstance(ready.get("file"), str) and _file_name().match(ready["file"]) \
            and isinstance(ready.get("sha256"), str) and _SHA256.match(ready["sha256"]) \
            and isinstance(ready.get("size"), int) and not isinstance(ready.get("size"), bool):
        state["ready"] = {k: ready[k] for k in ("version", "file", "sha256", "size")}
    if data.get("install") in ("fermeture", "maintenant"):
        state["install"] = data["install"]
    if "documents" in data:
        state["documents"] = _clean_paths(data.get("documents"))
    reopen = data.get("reopen")
    if isinstance(reopen, dict) and version_key(reopen.get("version")) is not None:
        state["reopen"] = {"version": reopen["version"], "paths": _clean_paths(reopen.get("paths"))}
    return state


def write_state(state: dict) -> None:
    """Through a temporary file of the same folder, then replaced: never half a file."""
    path = state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".mise_a_jour-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(state, handle, ensure_ascii=False)
            handle.flush()
            os.fsync(handle.fileno())
        for attempt in range(40):   # another tab may be reading it: Windows refuses the replace
            try:
                os.replace(temp, path)
                break
            except PermissionError:
                if attempt == 39:
                    raise
                time.sleep(0.05)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


def change_state(fn) -> dict:
    """Read, change by ``fn(state)`` (in place), write; under the lock across processes. The
    option is always written, on by default when there was no file."""
    with _held():
        state = read_state()
        state.setdefault("auto", True)
        fn(state)
        write_state(state)
        return state


def today() -> str:
    return datetime.date.today().isoformat()


def stored_release(state: dict, source: Source = PRODUCTION) -> Release | None:
    """The release kept in the state, its signature checked again; None if absent or refused."""
    try:
        raw = base64.b64decode(state.get("manifest", ""), validate=True)
        signature = base64.b64decode(state.get("signature", ""), validate=True)
        return parse_manifest(raw, signature, source) if raw else None
    except (ValueError, UpdateError):
        return None


def keep_release(raw: bytes, signature: bytes, release: Release) -> None:
    def change(state):
        ready = state.get("ready")
        if ready and (ready["version"], ready["sha256"].lower(), ready["size"]) != \
                (release.version, release.sha256, release.size):
            # its installer is never proposed again: about 115 MB that nothing removed (77/B05)
            try:
                (download_folder() / ready["file"]).unlink(missing_ok=True)
            except OSError:
                pass  # held by another program: the next reading removes it
            else:
                for key in ("ready", "install", "documents"):
                    state.pop(key, None)
        state["manifest"] = base64.b64encode(raw).decode("ascii")
        state["signature"] = base64.b64encode(signature).decode("ascii")
    change_state(change)


def auto_enabled() -> bool:
    """Whether the automatic reading is on; off whenever the state cannot be read."""
    try:
        return read_state().get("auto", True)
    except OSError:
        return False


def set_auto(on: bool) -> None:
    change_state(lambda state: state.__setitem__("auto", bool(on)))


# ---- reading, automatic and on demand --------------------------------------------------------

class _Process:
    """What this process does now: a reading, a download (one each at most)."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.searching = False
        self.search_result: str | None = None   # on demand: "a_jour", "disponible", "echec"
        self.shown_on_demand: str | None = None  # a version found on demand shows even if ignored
        self.download: dict | None = None        # {"version", "done", "total", "cancel": Event}
        self.error: str | None = None


PROCESS = _Process()


def check(source: Source = PRODUCTION) -> Release | None:
    """Read and check ``latest.json``, keep it in the state; the release, newer or not."""
    release, raw, signature = fetch_release(source)
    keep_release(raw, signature, release)
    return release


def auto_due() -> bool:
    try:
        state = read_state()
    except OSError:
        return False
    return state.get("auto", True) and state.get("last_auto") != today()


def start_auto(source: Source = PRODUCTION) -> bool:
    """The automatic reading, at most once a day, in a thread of its own; False when not due."""
    if not update_available(source) or not network_allowed(source):
        return False
    with PROCESS.lock:
        if PROCESS.searching or not auto_due():
            return False
        change_state(lambda state: state.__setitem__("last_auto", today()))
        PROCESS.searching = True
    threading.Thread(target=_search, args=(source, False), daemon=True, name="update-auto").start()
    return True


def start_search(source: Source = PRODUCTION) -> bool:
    """The reading asked in « À propos », in a thread of its own; never outside the installed
    executable."""
    if not update_available(source):
        return False
    with PROCESS.lock:
        if PROCESS.searching:
            return False
        PROCESS.searching = True
        PROCESS.search_result = None
    threading.Thread(target=_search, args=(source, True), daemon=True, name="update-search").start()
    return True


def _search(source: Source, asked: bool) -> None:
    result = "echec"
    try:
        release = check(source)
        result = "disponible" if newer(release.version) else "a_jour"
        if asked and result == "disponible":
            PROCESS.shown_on_demand = release.version
    except Exception:  # noqa: BLE001 - without network or on any refusal, nothing is shown
        result = "echec"
    finally:
        with PROCESS.lock:
            PROCESS.searching = False
            if asked:
                PROCESS.search_result = result


# ---- the download ---------------------------------------------------------------------------------

def installer_name(release: Release) -> str:
    return urlsplit(release.download_url).path.rsplit("/", 1)[-1]


def _cancel_marker(part: Path) -> Path:
    return part.with_name(part.name + ".annuler")


def _claim(part: Path) -> int:
    """The .part, created by this process alone; a leftover of a process gone is removed first."""
    for _ in range(2):
        try:
            return os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
        except FileExistsError:
            try:
                if time.time() - part.stat().st_mtime < STALE_PART:
                    raise UpdateError("busy", "another window downloads it") from None
                part.unlink()
            except FileNotFoundError:
                continue
            except PermissionError:
                raise UpdateError("busy", "another window downloads it") from None
    raise UpdateError("busy", "another window downloads it")


def file_matches(path: Path, size: int, sha256: str) -> bool:
    """Whether ``path`` has exactly ``size`` bytes and the SHA-256 ``sha256``."""
    try:
        if path.stat().st_size != size:
            return False
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            while chunk := handle.read(1024 * 1024):
                digest.update(chunk)
        return hmac.compare_digest(digest.hexdigest(), sha256.lower())
    except OSError:
        return False


def _put(out: queue.Queue, item, stop: threading.Event) -> bool:
    while not stop.is_set():
        try:
            out.put(item, timeout=CANCEL_POLL)
            return True
        except queue.Full:
            continue
    return False


def _reader(response, out: queue.Queue, stop: threading.Event) -> None:
    """The readings of the network, in a thread of their own: a reading stalled (up to
    ``DOWNLOAD_TIMEOUT``) never holds the download, which looks at a cancel every
    ``CANCEL_POLL``. Each block goes to ``out``, then ``b""`` at the end or the ``UpdateError`` of
    a failure; the response is closed here, once no reading runs."""
    try:
        while not stop.is_set():
            try:
                chunk = response.read(CHUNK)
            except (OSError, ValueError, http.client.HTTPException) as error:
                _put(out, UpdateError("network", type(error).__name__), stop)
                return
            if not _put(out, chunk, stop) or not chunk:
                return
    finally:
        response.close()


def download(release: Release, source: Source = PRODUCTION, target: Path | None = None,
             progress=None, cancel: threading.Event | None = None) -> Path:
    """Download the installer of ``release`` as ``<name>.part``, check it, then rename it.

    Refused before any byte when the version is not higher than ``app.__version__``. Any refusal
    or failure removes the .part and raises ``UpdateError`` (``Cancelled`` for a cancel)."""
    if not newer(release.version):
        raise UpdateError("version", "not higher than the version in place")
    target = target or download_folder()
    target.mkdir(parents=True, exist_ok=True)
    final = target / installer_name(release)
    part = final.with_name(final.name + ".part")
    marker = _cancel_marker(part)
    marker.unlink(missing_ok=True)
    fd = _claim(part)
    handle = os.fdopen(fd, "wb")

    def cancelled() -> bool:
        return (cancel is not None and cancel.is_set()) or marker.exists()

    try:
        response = _open(release.download_url, source, DOWNLOAD_TIMEOUT)
        length = response.headers.get("Content-Length")
        if length is not None and length.strip().isdigit() and int(length) != release.size:
            response.close()
            raise UpdateError("size", "announced size differs")
        stop = threading.Event()
        chunks: queue.Queue = queue.Queue(maxsize=8)
        threading.Thread(target=_reader, args=(response, chunks, stop), daemon=True,
                         name="update-read").start()
        try:
            digest = hashlib.sha256()
            done = 0
            while True:
                if cancelled():
                    raise Cancelled()
                try:
                    chunk = chunks.get(timeout=CANCEL_POLL)
                except queue.Empty:
                    continue
                if cancelled():   # a failure after a cancel is the cancel, never an error
                    raise Cancelled()
                if isinstance(chunk, UpdateError):
                    raise chunk
                if not chunk:
                    break
                done += len(chunk)
                if done > release.size:
                    raise UpdateError("size", "longer than announced")
                handle.write(chunk)
                digest.update(chunk)
                if progress is not None:
                    progress(done, release.size)
        finally:
            stop.set()   # the reader stops and closes the response once its reading returns
        handle.flush()
        os.fsync(handle.fileno())
        handle.close()
        if done != release.size:
            raise UpdateError("size", "shorter than announced")
        if not hmac.compare_digest(digest.hexdigest(), release.sha256):
            raise UpdateError("checksum", "SHA-256 differs")
        os.replace(part, final)
        return final
    except BaseException:
        handle.close()
        part.unlink(missing_ok=True)
        raise
    finally:
        marker.unlink(missing_ok=True)


def start_download(source: Source = PRODUCTION) -> bool:
    """« Mettre à jour »: the download of the release kept, in a thread of its own."""
    if not update_available(source):
        return False
    release = stored_release(read_state(), source)
    if release is None or not newer(release.version):
        return False
    with PROCESS.lock:
        if PROCESS.download is not None:
            return False
        job = {"version": release.version, "done": 0, "total": release.size, "cancel": threading.Event()}
        PROCESS.download = job
        PROCESS.error = None

    def run():
        def progress(done, total):
            job["done"] = done
        try:
            path = download(release, source, progress=progress, cancel=job["cancel"])

            def change(state):
                state["ready"] = {"version": release.version, "file": path.name,
                                  "sha256": release.sha256, "size": release.size}
            change_state(change)
        except Cancelled:
            pass
        except UpdateError as error:
            if not job["cancel"].is_set():   # a cancel is never turned into an error afterwards
                PROCESS.error = error.code
        except Exception:  # noqa: BLE001 - a failure of any kind installs nothing
            if not job["cancel"].is_set():
                PROCESS.error = "network"
        finally:
            with PROCESS.lock:
                PROCESS.download = None

    threading.Thread(target=run, daemon=True, name="update-download").start()
    return True


def cancel_download(source: Source = PRODUCTION) -> None:
    """« Annuler »: the download of this process stops; one of another tab is told by a marker."""
    job = PROCESS.download
    if job is not None:
        job["cancel"].set()
    release = stored_release(read_state(), source)
    if release is not None:
        part = download_folder() / (installer_name(release) + ".part")
        if part.exists():
            _cancel_marker(part).touch()
    PROCESS.error = None


def other_download(release: Release) -> int | None:
    """The bytes of a download of another tab in progress (a fresh .part), or None."""
    part = download_folder() / (installer_name(release) + ".part")
    try:
        info = part.stat()
    except OSError:
        return None
    if time.time() - info.st_mtime >= STALE_PART:
        return None
    return info.st_size


# ---- what the page shows ---------------------------------------------------------------------------

def tidy(state: dict) -> dict:
    """An installer of a version not higher than the one in place goes (the update is done), and so does
    any other one left in the folder: a newer version replaced it before it was installed."""
    ready = state.get("ready")
    keep = ready["file"] if ready else None
    for path in download_folder().glob("PurePDF-*"):
        if path.name == keep or path.suffix not in (".exe", ".zip"):
            continue   # a .part has its own rule (STALE_PART)
        with contextlib.suppress(OSError):
            if time.time() - path.stat().st_mtime > LEFT_INSTALLER:   # not one just finished elsewhere
                path.unlink()
    if ready and not newer(ready["version"]):
        (download_folder() / ready["file"]).unlink(missing_ok=True)
        state.pop("ready", None)
        state.pop("install", None)
        state.pop("documents", None)
    return state


def ready_file(state: dict, release: Release | None) -> Path | None:
    """The installer ready for ``release``: same version, size and SHA-256, file present."""
    ready = state.get("ready")
    if not ready or release is None or ready["version"] != release.version \
            or ready["sha256"].lower() != release.sha256 or ready["size"] != release.size \
            or not newer(release.version):
        return None
    path = download_folder() / ready["file"]
    try:
        return path if path.stat().st_size == release.size else None
    except OSError:
        return None


def status(source: Source = PRODUCTION) -> dict:
    """``{current, available, phase, release, progress, error, search, install, auto, shown}``.

    ``available`` false (not the installed Windows executable): phase ``rien``, nothing shown.

    ``phase``: ``rien``, ``disponible``, ``telechargement``, ``pret`` or ``erreur``; ``shown``
    says whether the point on « À propos » and the box are due (« Plus tard » and « Ignorer cette
    version » hide a release found by the automatic reading, not one found on demand)."""
    if not update_available(source):
        try:
            auto = read_state().get("auto", True)
        except OSError:
            auto = False
        # « dossier »: a Mac kit whose folder cannot be written, said by the page
        reason = "dossier" if mise_a_jour_mac.kit_folder() is not None else None
        return {"current": __version__, "available": False, "reason": reason, "phase": "rien", "release": None,
                "progress": None, "error": None, "searching": False, "search": None,
                "install": None, "auto": auto, "shown": False}
    with _held():
        state = read_state()
        if state.get("ready") and not newer(state["ready"]["version"]):
            state = change_state(tidy)
    release = stored_release(state, source)
    if release is not None and not newer(release.version):
        release = None
    job = PROCESS.download
    phase, progress = "rien", None
    if release is not None:
        if job is not None and job["version"] == release.version:
            phase, progress = "telechargement", {"done": job["done"], "total": job["total"]}
        elif ready_file(state, release) is not None:
            phase = "pret"
        elif (elsewhere := other_download(release)) is not None:
            phase, progress = "telechargement", {"done": elsewhere, "total": release.size}
        elif PROCESS.error:
            phase = "erreur"
        else:
            phase = "disponible"
    hidden = phase == "disponible" and release is not None and PROCESS.shown_on_demand != release.version \
        and (state.get("ignored") == release.version
             or (state.get("later") == today() and state.get("later_version") == release.version))
    return {
        "current": __version__,
        "available": True,
        "phase": phase,
        "release": release.public() if release is not None else None,
        "progress": progress,
        "error": PROCESS.error if phase == "erreur" else None,
        "searching": PROCESS.searching,
        "search": PROCESS.search_result,
        "install": state.get("install") if phase == "pret" else None,
        "auto": state.get("auto", True),
        "shown": phase != "rien" and not hidden,
    }


def later(source: Source = PRODUCTION) -> None:
    """« Plus tard »: the box and the point go until the next day."""
    release = stored_release(read_state(), source)

    def change(state):
        state["later"] = today()
        if release is not None:
            state["later_version"] = release.version
    change_state(change)
    PROCESS.shown_on_demand = None
    PROCESS.error = None


def ignore(source: Source = PRODUCTION) -> None:
    """« Ignorer cette version »: never shown again by the automatic reading."""
    release = stored_release(read_state(), source)
    if release is not None:
        change_state(lambda state: state.__setitem__("ignored", release.version))
    PROCESS.shown_on_demand = None
    PROCESS.error = None


def ask_install(when: str | None) -> bool:
    """« Installer à la fermeture » (``fermeture``), « Installer maintenant » (``maintenant``),
    or no installation (None). Only with an installer ready."""
    if when not in ("fermeture", "maintenant", None):
        return False
    if when is not None and not update_available(SOURCE):
        return False
    state = read_state()
    if when is not None:
        release = stored_release(state, SOURCE)
        path = ready_file(state, release)
        if path is None:
            return False
        if not file_matches(path, release.size, release.sha256):
            # changed on the disk since its download: said now, the window still open, never installed
            path.unlink(missing_ok=True)
            change_state(lambda s: [s.pop(k, None) for k in ("ready", "install", "documents")])
            return False

    def change(state):
        if when is None:
            state.pop("install", None)
            state.pop("documents", None)
        else:
            state["install"] = when
    change_state(change)
    return True


def tell_documents(paths: list) -> None:
    """The documents open in the window, told by the host page while an installation is asked."""
    def change(state):
        if state.get("install"):
            state["documents"] = _clean_paths(paths)
    change_state(change)


def take_reopen() -> list[str]:
    """The documents to open again after an update installed, once; nothing otherwise. On a Mac, an
    update may wait for the other windows to close: its documents wait with it."""
    with _held():
        state = read_state()
        reopen = state.pop("reopen", None)
        if reopen is None:
            return []
        if reopen["version"] != __version__ and mise_a_jour_mac.waiting() == reopen["version"]:
            return []
        write_state(state)
    return reopen["paths"] if reopen["version"] == __version__ else []


# ---- the installation, by the window process after its closing --------------------------------

def _launch(args: list[str]) -> None:
    flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen(args, close_fds=True, creationflags=flags,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def install_after_closing(source: Source | None = None, launch=None) -> bool:
    """Called once the window closed normally, by app/window.py on Windows and by the command of
    the Mac kit (``lancer.py --poser-mise-a-jour``): when an installation is asked,
    every check is made again (signature, version, size, SHA-256), the documents to open again are
    kept, and the installer starts silently (``INSTALLER_ARGS``). True when it started.

    The installer, by its CurStepChanged for ``/MISEAJOUR=1``, starts PurePDF again, whose
    host page opens the documents kept (``take_reopen``). On a Mac, the new kit is unpacked
    beside the one in place, and the command puts it in place and starts it."""
    source = SOURCE if source is None else source
    if not update_available(source):
        return False
    try:
        with _held():
            state = read_state()
            if state.get("install") not in ("fermeture", "maintenant"):
                return False
            release = stored_release(state, source)
            path = ready_file(state, release)
            if path is None or not file_matches(path, release.size, release.sha256):
                if path is not None:
                    path.unlink(missing_ok=True)
                state.pop("ready", None)
                state.pop("install", None)
                state.pop("documents", None)
                write_state(state)
                return False
            state["reopen"] = {"version": release.version, "paths": state.pop("documents", [])}
            state.pop("install", None)
            write_state(state)
        if launch is None and mise_a_jour_mac.kit_folder() is not None:
            mise_a_jour_mac.stage_and_say(path, release.version, release.sha256)
        else:
            (launch or _launch)([str(path), *INSTALLER_ARGS])
        return True
    except Exception:  # noqa: BLE001 - the closing of the window never fails for the update
        return False
