"""Step 92: the indexes of « Biffer le document », one per client folder.

An index keeps what each value became, so that all the documents biffed with it carry the same
replacements, and so that step 93 can put the true values back.

Where
    ``<folder of the preferences>/biffage/<id>.index`` (``%APPDATA%\\EditeurPDF``, or the folder of
    ``EDITEUR_PDF_PREFERENCES``), ``id`` 16 random hexadecimal digits: the name of a file says
    nothing. Never beside a document, never in it.

The file (what step 93 reads: call ``read`` rather than reading it again)
    ``MAGIC | protected envelope``. The envelope is protected for the Windows session of the user
    (DPAPI, ``CryptProtectData``): another account, another PC, or this one installed again cannot
    open it. Elsewhere than on Windows, where the application is only developed: AES-256-GCM by the
    key of the file ``biffage/cle``, readable by the user alone.

    Envelope, JSON in UTF-8::

        {"format": 1, "id": str, "name": str, "created": ISO time, "used": ISO time, "turn": int,
         "content": {...}}                                     without a password
         "sealed": {"salt": b64, "nonce": b64, "data": b64}}   with one

    ``turn`` rises at each write. ``sealed``: the content in JSON, AES-256-GCM (additional data:
    ``MAGIC``) by the key scrypt draws from the password, as the private notes do
    (``annoter._derive``). The name stays readable without the password, so that the list can be
    shown; the content does not. A password forgotten is an index lost.

    Content::

        {"entries": [{"family", "genre", "key", "value", "out"}],
         "values":  [{"genre", "key", "value", "out"}]}

    ``entries`` is what ``biffage.Book`` holds: ``family`` is ``word`` (a word of a name, ``key``
    folded, ``out`` capitalised), ``whole`` (a name replaced as one), ``code``, ``text``, ``date``
    (ISO) or ``amount``; ``out`` is the replacement. An ``out`` is unique in an index, and is never
    a ``key``. ``values`` are the rows ticked in the documents biffed, each as the window showed it.
    A row of ``values`` whose ``key`` is empty is a former replacement, that the user changed since: it
    stands in copies already given, so it is never given to another value.

    A ``format`` higher than FORMAT is refused (``biffage_index_newer``), never written over.

Nothing here logs, and no error says a name of index, a value nor a replacement.
"""

from __future__ import annotations

import base64
import contextlib
import datetime
import json
import os
import re
import secrets
import sys
import tempfile
import threading
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.engine import annoter, document
from app.engine.document import DocumentError

MAGIC = b"PPBI1\n"
FORMAT = 1
MAX_NAME = 80
MAX_INDEXES = 500
MAX_FILE = 32_000_000
_ID = re.compile(r"[0-9a-f]{16}")
_LOCK = threading.Lock()
_FAMILIES = ("word", "whole", "code", "text", "date", "amount")


def _refuse(code: str, detail: str, status: int = 409) -> DocumentError:
    return DocumentError(code, detail, status=status)


# ---- the protection of the session ------------------------------------------------------------

def _dpapi(data: bytes, protect: bool) -> bytes:
    """``CryptProtectData`` or ``CryptUnprotectData``, for this user, without a window."""
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]

    def blob(raw: bytes) -> Blob:
        return Blob(len(raw), (ctypes.c_ubyte * max(1, len(raw))).from_buffer_copy(raw or b"\0"))

    crypt, kernel = ctypes.WinDLL("crypt32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    call = crypt.CryptProtectData if protect else crypt.CryptUnprotectData
    call.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p,
                     wintypes.DWORD, ctypes.POINTER(Blob)]
    call.restype = wintypes.BOOL
    kernel.LocalFree.argtypes, kernel.LocalFree.restype = [ctypes.c_void_p], ctypes.c_void_p
    given, extra, out = blob(data), blob(MAGIC), Blob()
    no_window = 1
    if not call(ctypes.byref(given), None, ctypes.byref(extra), None, None, no_window, ctypes.byref(out)):
        raise OSError(ctypes.get_last_error(), "the protection of Windows refused")
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        kernel.LocalFree(out.data)


def _own_key() -> bytes:
    path = folder() / "cle"
    with contextlib.suppress(FileNotFoundError):
        return path.read_bytes()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    key = secrets.token_bytes(32)
    with os.fdopen(fd, "wb") as fh:
        fh.write(key)
    return key


def _protected(data: bytes) -> bytes:
    if sys.platform == "win32":
        return _dpapi(data, True)
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    nonce = os.urandom(12)
    return nonce + AESGCM(_own_key()).encrypt(nonce, data, MAGIC)


def _unprotected(data: bytes) -> bytes:
    if sys.platform == "win32":
        return _dpapi(data, False)
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    try:
        return AESGCM(_own_key()).decrypt(data[:12], data[12:], MAGIC)
    except InvalidTag:
        raise OSError("not protected for this user") from None


# ---- the files --------------------------------------------------------------------------------

def folder() -> Path:
    from app.routes.preferences import preferences_path

    return preferences_path().parent / "biffage"


def _path(ident: Any) -> Path:
    if not isinstance(ident, str) or not _ID.fullmatch(ident):
        raise _refuse("biffage_index_missing", "no such index", 404)
    return folder() / f"{ident}.index"


def _held(read: bool = False):
    """One lock for all the indexes: their names are compared, and the writes are short."""
    from app.routes import mentions

    return mentions.held(folder() / "index", _LOCK, read=read, failed="biffage_index_failed")


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="microseconds")


def _load(path: Path) -> dict:
    """The envelope of a file. Refusals: missing, unreadable here, of a later version."""
    try:
        if path.stat().st_size > MAX_FILE:
            raise ValueError
        data = path.read_bytes()
        if not data.startswith(MAGIC):
            raise ValueError
        got = json.loads(_unprotected(data[len(MAGIC):]).decode("utf-8"))
        if not isinstance(got, dict) or not isinstance(got.get("format"), int):
            raise ValueError
    except FileNotFoundError:
        raise _refuse("biffage_index_missing", "no such index", 404) from None
    except (OSError, ValueError, RecursionError):
        raise _refuse("biffage_index_unreadable", "this index cannot be read by this session") from None
    if got["format"] > FORMAT:
        raise _refuse("biffage_index_newer", "this index comes from a later version")
    if got.get("id") != path.stem or not isinstance(got.get("name"), str) or not isinstance(got.get("turn"), int) \
            or not isinstance(got.get("content", got.get("sealed")), dict):
        raise _refuse("biffage_index_unreadable", "this index is damaged")
    return got


def _store(path: Path, envelope: dict) -> None:
    """Written beside then put in place: a stop leaves the index as it was."""
    tmp = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = MAGIC + _protected(json.dumps(envelope, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
        fd, tmp = tempfile.mkstemp(prefix=".~", suffix=".tmp", dir=path.parent)
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        document.replace_flushed(tmp, str(path))
    except (OSError, DocumentError):
        if tmp:
            with contextlib.suppress(OSError):
                os.remove(tmp)
        raise _refuse("biffage_index_failed", "the index was not written", 500) from None


# ---- the content ------------------------------------------------------------------------------

@dataclass
class Index:
    """An index open: ``key`` and ``salt`` when it has a password (kept in memory only)."""

    ident: str
    name: str
    turn: int
    entries: list[dict] = field(default_factory=list)
    values: list[dict] = field(default_factory=list)
    key: bytes | None = None
    salt: bytes = b""


def _clean(content: Any) -> tuple[list[dict], list[dict]]:
    """The entries and the values that have the shape said above; ValueError otherwise."""
    if not isinstance(content, dict):
        raise ValueError
    out = []
    for name, keys in (("entries", ("family", "genre", "key", "value", "out")),
                       ("values", ("genre", "key", "value", "out"))):
        rows = content.get(name, [])
        if not isinstance(rows, list) or any(not isinstance(r, dict) or any(not isinstance(r.get(k), str) for k in keys)
                                             for r in rows):
            raise ValueError
        out.append([{k: r[k] for k in keys} for r in rows])
    if any(e["family"] not in _FAMILIES for e in out[0]):
        raise ValueError
    return out[0], out[1]


def _open(envelope: dict, password: str | None, key: bytes | None = None) -> Index:
    index = Index(envelope["id"], envelope["name"], envelope["turn"])
    try:
        if "sealed" in envelope:
            from cryptography.exceptions import InvalidTag
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM

            salt, nonce, data = (base64.b64decode(envelope["sealed"][k], validate=True) for k in ("salt", "nonce", "data"))
            if key is None:
                if not password:
                    raise _refuse("biffage_index_locked", "this index has a password")
                key = annoter._derive(annoter._secret(password, new=False), salt)
            try:
                content = json.loads(AESGCM(key).decrypt(nonce, data, MAGIC).decode("utf-8"))
            except InvalidTag:
                raise _refuse("biffage_index_wrong_password", "wrong password") from None
            index.key, index.salt = key, salt
        else:
            content = envelope["content"]
        index.entries, index.values = _clean(content)
    except (KeyError, TypeError, ValueError, RecursionError):
        raise _refuse("biffage_index_unreadable", "this index is damaged") from None
    return index


def _envelope(index: Index, created: str) -> dict:
    content = {"entries": index.entries, "values": index.values}
    out: dict[str, Any] = {"format": FORMAT, "id": index.ident, "name": index.name, "created": created or _now(),
                           "used": _now(), "turn": index.turn}
    if index.key is None:
        return {**out, "content": content}
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    nonce = os.urandom(12)
    data = AESGCM(index.key).encrypt(nonce, json.dumps(content, ensure_ascii=False).encode("utf-8"), MAGIC)
    return {**out, "sealed": {k: base64.b64encode(v).decode("ascii")
                              for k, v in (("salt", index.salt), ("nonce", nonce), ("data", data))}}


def _name(name: Any) -> str:
    text = " ".join(name.split()) if isinstance(name, str) else ""
    if not text or len(text) > MAX_NAME or any(unicodedata.category(c) in ("Cc", "Cf", "Cs", "Co", "Cn") for c in text):
        raise _refuse("biffage_index_name", "not a name of index", 422)
    return text


def _all() -> list[tuple[Path, dict | None]]:
    out: list[tuple[Path, dict | None]] = []
    for path in sorted(folder().glob("*.index"))[:MAX_INDEXES]:
        if _ID.fullmatch(path.stem):
            try:
                out.append((path, _load(path)))
            except DocumentError:
                out.append((path, None))
    return out


def _free_name(name: str, but: str = "") -> None:
    if any(e and e["id"] != but and e["name"].casefold() == name.casefold() for _p, e in _all()):
        raise _refuse("biffage_index_exists", "an index has this name")


# ---- what the window asks ---------------------------------------------------------------------

def listed() -> list[dict]:
    """``[{id, name, locked, readable}]``, the last used first. An index this session cannot open
    is told without its name: it is never erased by itself."""
    if not folder().is_dir():
        return []
    with _held(read=True):
        rows = [{"id": p.stem, "name": e["name"] if e else "", "locked": bool(e and "sealed" in e), "readable": bool(e),
                 "used": str(e.get("used", "")) if e else ""} for p, e in _all()]
    rows.sort(key=lambda r: r["used"], reverse=True)
    return [{k: r[k] for k in ("id", "name", "locked", "readable")} for r in rows]


def create(name: Any, password: str | None = None) -> Index:
    index = Index(secrets.token_hex(8), _name(name), 1)
    if password:
        secret = annoter._secret(password, new=True)
        index.salt = os.urandom(16)
        index.key = annoter._derive(secret, index.salt)
    path = _path(index.ident)
    with _held():
        _free_name(index.name)
        if len(_all()) >= MAX_INDEXES:
            raise _refuse("biffage_index_failed", "too many indexes")
        _store(path, _envelope(index, ""))
    return index


def read(ident: str, password: str | None = None, key: bytes | None = None) -> Index:
    """The index ``ident`` with its content. ``key``: the one of an index already open."""
    path = _path(ident)
    with _held(read=True):
        envelope = _load(path)
    return _open(envelope, password, key)


def save(index: Index) -> None:
    """Write the content of an index open. Refused (``biffage_index_changed``) when another tab
    wrote it since: its replacements would be lost, or given twice."""
    path = _path(index.ident)
    with _held():
        now = _load(path)
        if now["turn"] != index.turn:
            raise _refuse("biffage_index_changed", "another window wrote this index")
        index.name, index.turn = now["name"], now["turn"] + 1
        try:
            _store(path, _envelope(index, str(now.get("created", ""))))
        except DocumentError:
            index.turn -= 1
            raise


def rename(ident: str, name: Any) -> str:
    name, path = _name(name), _path(ident)
    with _held():
        envelope = _load(path)
        _free_name(name, ident)
        _store(path, {**envelope, "name": name})
    return name


def delete(ident: str) -> None:
    """The file goes at once; the documents biffed with it can no longer be put back."""
    path = _path(ident)
    with _held():
        try:
            os.remove(path)
        except FileNotFoundError:
            raise _refuse("biffage_index_missing", "no such index", 404) from None
        except OSError:
            raise _refuse("biffage_index_failed", "the index was not erased", 500) from None
