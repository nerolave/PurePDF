"""Step 48, « Mes mentions »: the short texts the user lays again and again with the tool « Texte »,
and the last style of that tool.

Two files of the folder of the preferences of the user (the folder of
``preferences.preferences_path()``; ``EDITEUR_PDF_PREFERENCES`` moves it, the tests always set
it), apart so that a damaged or removed one never touches the other:

* ``mentions.json``: ``{"mentions": [{"id", "text"}], "place": "..."}``; ``place`` is the town of
  « Fait à …, le … »;
* ``style_texte.json``: ``{"font", "size", "color"}``, the style of the last case of « Texte »
  validated, given back at the next launch; removed by « Réinitialiser le style ».

A missing, empty or damaged file reads as empty (every wrong part dropped), never an error.
No text of a mention goes into a log, an error detail or an address: the ids are random.

Routes, all under ``/api/mentions`` (token and local Host checked by the server). Those of the
mentions answer the whole state ``{mentions, place, computed}``; ``computed`` holds the two
entries that are always there, their text computed at each answer: « Date du jour » (today,
``29/11/2026``) and « Fait à …, le … » (``text`` is null while no place is set).

* ``GET``;
* ``POST`` ``{"text"}``: adds a mention; ``PUT /{id}`` ``{"text"}`` changes it; ``DELETE /{id}``;
* ``POST /{id}/monter`` and ``POST /{id}/descendre``: one rank up or down;
* ``PUT /lieu`` ``{"place"}`` (empty: no place);
* ``GET /style``, ``PUT /style`` ``{"font", "size", "color"}``, ``DELETE /style``: the style kept,
  answered as ``{"style": null | {font, size, color}}``.

Every read, change and write of a file holds the one lock of that file through ``held()``: the
lock of the threads of this process (``_MENTIONS_LOCK``, ``_STYLE_LOCK``) and the lock of the file
``<name>.lock`` beside it, across processes, since each tab of the window is its own child on the
same folder (B16). Two calls in flight, of one tab or of two, never lose one of their changes; a
call that waits past ``LOCK_WAIT`` is refused (409 ``preferences_busy``) and writes nothing. The state also carries ``revision``, raised at each write of mentions.json in this
process, so that the page keeps the newest answer whatever order the answers come back in.

Every value read from a file or a body passes one strict check (``one_line`` for every text,
``re.fullmatch``, a number converted under ``try``); a value refused in a file reads as absent.
"""

from __future__ import annotations

import contextlib
import datetime
import json
import math
import os
import re
import secrets
import tempfile
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any, Iterator

try:  # the lock across processes: msvcrt on Windows, fcntl elsewhere
    import msvcrt
except ImportError:  # pragma: no cover - not Windows
    msvcrt = None
    import fcntl

from fastapi import APIRouter, Body

from app.engine import overlay
from app.engine.document import DocumentError, replace_flushed
from app.routes import preferences
from app.routes.recents import open_lock

router = APIRouter(prefix="/api/mentions")

MAX_MENTIONS = 50
MAX_TEXT = 200
MAX_PLACE = 80
MAX_FONT = 200
# matched whole by fullmatch: ``$`` would admit a final line break (B21 of overlay, B06 here)
_COLOR = re.compile(r"#[0-9a-fA-F]{6}")
_ID = re.compile(r"[0-9a-f]{8}")
_MENTIONS_LOCK = threading.Lock()  # every read, change and write of mentions.json, through held()
_STYLE_LOCK = threading.Lock()  # every read, write and removal of style_texte.json, through held()
DEFAULT_STYLE = {"font": "helv", "size": 12.0, "color": "#000000"}  # « Texte » at a first launch
LOCK_WAIT = 5.0  # seconds a call waits for another tab before it is refused, nothing written
# raised at each write of mentions.json, under _MENTIONS_LOCK; it starts from the clock so that
# a page that outlives a server (its tests) never takes the answers of a new one for old ones
_revision = time.time_ns() // 1000


def path() -> Path:
    return preferences.preferences_path().parent / "mentions.json"


def style_path() -> Path:
    return preferences.preferences_path().parent / "style_texte.json"


def _busy() -> DocumentError:
    return DocumentError("preferences_busy", "another tab is writing this file of the preferences", status=409)


def _lock_file(fd: int) -> bool:
    """One try at the lock of the file ``fd`` across processes; False when another holds it."""
    try:
        if msvcrt is not None:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def _unlock_file(fd: int) -> None:
    if msvcrt is not None:
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    else:
        fcntl.flock(fd, fcntl.LOCK_UN)


@contextlib.contextmanager
def held(target: Path, lock: threading.Lock, *, read: bool = False,
         failed: str = "mentions_write_failed") -> Iterator[None]:
    """``target`` held by this call alone, across the threads of this process (``lock``) and
    across processes: each tab of the window is its own child on the same folder (B16). The
    second lock is the file ``<target>.lock`` beside it, never removed, never read for data.
    Past ``LOCK_WAIT`` seconds the call is refused (``preferences_busy``) before anything is
    written. A ``read`` neither creates the lock file nor opens it for writing (step 65, B16): it
    takes it when it can open it for reading, else it reads under ``lock`` alone, so that a lock
    file read only, made a folder or held by another program blocks only the writes. A write
    whose lock file cannot be opened is refused with the code ``failed``."""
    deadline = time.monotonic() + LOCK_WAIT
    if not lock.acquire(timeout=LOCK_WAIT):
        raise _busy()
    try:
        lock_path = target.with_name(target.name + ".lock")
        if read:
            fd = open_lock(lock_path, read=True)
            if fd is None:
                yield
                return
        else:
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                fd = open_lock(lock_path)
            except OSError as error:
                raise DocumentError(failed, f"cannot open the lock of {target.name}: {error.strerror}",
                                    status=422) from error
        try:
            while not _lock_file(fd):
                if time.monotonic() >= deadline:
                    raise _busy()
                time.sleep(0.02)
            try:
                yield
            finally:
                _unlock_file(fd)
        finally:
            os.close(fd)
    finally:
        lock.release()


def today() -> datetime.date:
    return datetime.date.today()


def one_line(value: Any, limit: int) -> str | None:
    """A short text of one line, its ends trimmed; None when it is not one. The one check of
    every text of the two routes (this one and signature_gardee), read from a body or a file."""
    if not isinstance(value, str):
        return None
    value = value.strip()
    # no control or invisible character, no line break (a no-break space is a letter like another)
    if len(value) > limit or any(unicodedata.category(ch) in ("Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp")
                                 for ch in value):
        return None
    try:
        value.encode("utf-8")  # a lone surrogate cannot be written
    except UnicodeEncodeError:
        return None
    return value


def number(value: Any, low: float, high: float) -> float | None:
    """``value`` as a float within ``low`` and ``high``, None when it is not one. JSON integers
    have no bound: float() of one past 1e308 raises OverflowError (B07)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        value = float(value)
    except (OverflowError, ValueError, TypeError):
        return None
    return value if math.isfinite(value) and low <= value <= high else None


def color(value: Any) -> str | None:
    """``#rrggbb`` in lower case, None when ``value`` is not exactly that."""
    return value.lower() if isinstance(value, str) and _COLOR.fullmatch(value) else None


def font_id(value: Any, fonts: list[dict]) -> str | None:
    """``value`` when it is the id of one of ``fonts``, None otherwise: the one check of a font
    kept by the two routes (this one and signature_gardee). A body naming another font is
    refused; a file kept before step 66 with a font gone since falls back on a default (66 B13)."""
    return value if isinstance(value, str) and any(f["id"] == value for f in fonts) else None


def _style(value: Any) -> dict | None:
    if not isinstance(value, dict):
        return None
    font = one_line(value.get("font"), MAX_FONT)
    size = number(value.get("size"), overlay.MIN_SIZE, overlay.MAX_SIZE)
    shade = color(value.get("color"))
    if not font or size is None or shade is None:
        return None
    # a font not (or no more) of the list is read as the one of a first launch
    return {"font": font_id(font, overlay.list_fonts()) or DEFAULT_STYLE["font"], "size": size, "color": shade}


def _load(target: Path) -> Any:
    try:
        return json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):  # missing, empty, not JSON, nested too deep
        return None


def read() -> dict:
    """The store, every unknown or invalid part dropped."""
    data = _load(path())
    if not isinstance(data, dict):
        data = {}
    mentions, seen = [], set()
    for item in data.get("mentions") if isinstance(data.get("mentions"), list) else []:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not _ID.fullmatch(item["id"]):
            continue
        text = one_line(item.get("text"), MAX_TEXT)
        if text and item["id"] not in seen and len(mentions) < MAX_MENTIONS:
            seen.add(item["id"])
            mentions.append({"id": item["id"], "text": text})
    return {"mentions": mentions, "place": one_line(data.get("place"), MAX_PLACE) or ""}


def read_style() -> dict | None:
    # under the lock: on Windows a file open for reading can be neither replaced nor removed (B14)
    with held(style_path(), _STYLE_LOCK, read=True):
        return _style(_load(style_path()))


def write(data: dict, target: Path | None = None) -> None:
    """Through a temporary file of the same folder, then replaced: never half a file."""
    target = target or path()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(prefix=".mentions-", suffix=".tmp", dir=target.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False)
            replace_flushed(temp, target)
        except BaseException:
            Path(temp).unlink(missing_ok=True)
            raise
    except OSError as error:
        raise DocumentError("mentions_write_failed", f"cannot write {target.name}: {error.strerror}",
                            status=422) from error


def state(data: dict | None = None) -> dict:
    if data is None:
        with held(path(), _MENTIONS_LOCK, read=True):
            data, revision = read(), _revision
    else:
        revision = _revision
    date = today().strftime("%d/%m/%Y")
    place = data["place"]
    return {**data, "revision": revision, "computed": [
        {"key": "date", "label": "Date du jour", "text": date},
        {"key": "fait", "label": "Fait à …, le …", "text": f"Fait à {place}, le {date}" if place else None},
    ]}


def _bad(detail: str) -> DocumentError:
    return DocumentError("mentions_bad_request", detail, status=422)


def _refused_line(value: Any, limit: int, name: str) -> DocumentError:
    """The refusal of ``value``, which ``one_line`` did not take, with its true cause (step 65,
    B15): a text short enough refused for one of its characters (control, invisible, half a
    character) says so by ``reason`` ``character``, which the page tells apart from ``length``."""
    if isinstance(value, str) and 0 < len(value.strip()) <= limit:
        return DocumentError("mentions_bad_request", f"{name} holds a control, invisible or incomplete character",
                             status=422, reason="character")
    return DocumentError("mentions_bad_request", f"{name} must be one line of 1 to {limit} characters",
                         status=422, reason="length")


def _body(body: Any, *keys: str) -> dict:
    if not isinstance(body, dict) or set(body) != set(keys):
        raise _bad("the body must be a JSON object with " + ", ".join(keys))
    return body


def _mention_text(body: Any) -> str:
    value = _body(body, "text")["text"]
    text = one_line(value, MAX_TEXT)
    if not text:
        raise _refused_line(value, MAX_TEXT, "text")
    return text


def _index(data: dict, mention_id: str) -> int:
    for i, item in enumerate(data["mentions"]):
        if item["id"] == mention_id:
            return i
    raise DocumentError("mentions_unknown", "no mention has this id", status=404)


def _saved(data: dict) -> dict:
    """Writes ``data``; the caller holds _MENTIONS_LOCK since it read the store."""
    global _revision
    write(data)
    _revision += 1
    return state(data)


@router.get("")
def get_mentions() -> dict:
    return state()


@router.post("")
def add(body: Any = Body(None)) -> dict:
    # step 57, point 1: « Annuler » of a deletion gives the place back, ``at`` (an index, kept
    # within the list); without it the mention goes at the end
    at = None
    if isinstance(body, dict) and "at" in body:
        at = body["at"]
        if isinstance(at, bool) or not isinstance(at, int):
            raise _bad("at must be an integer")
        body = {k: v for k, v in body.items() if k != "at"}
    text = _mention_text(body)
    with held(path(), _MENTIONS_LOCK):
        data = read()
        if len(data["mentions"]) >= MAX_MENTIONS:
            raise DocumentError("mentions_too_many", f"no more than {MAX_MENTIONS} mentions", status=422)
        item = {"id": secrets.token_hex(4), "text": text}
        if at is None:
            data["mentions"].append(item)
        else:
            data["mentions"].insert(min(max(at, 0), len(data["mentions"])), item)
        return _saved(data)


@router.put("/lieu")
def set_place(body: Any = Body(None)) -> dict:
    value = _body(body, "place")["place"]
    place = one_line(value, MAX_PLACE)
    if place is None:
        raise _refused_line(value, MAX_PLACE, "place")
    with held(path(), _MENTIONS_LOCK):
        return _saved({**read(), "place": place})


@router.get("/style")
def get_style() -> dict:
    return {"style": read_style()}


@router.put("/style")
def set_style(body: Any = Body(None)) -> dict:
    body = _body(body, "font", "size", "color")
    if font_id(body.get("font"), overlay.list_fonts()) is None:
        raise _bad("font must be the id of a font of the list")
    style = _style(body)
    if style is None:
        raise _bad("font, size (2 to 144) and color (#rrggbb) are wrong")
    # Every case validated sends its style: only here, under the lock, the file read now (never a
    # copy a page read earlier, which another tab may have changed or removed since, B18) may
    # spare the write, when it already holds that style, or when none was ever kept and the
    # style is the one of a first launch.
    with held(style_path(), _STYLE_LOCK):
        target = style_path()
        if target.exists():
            if _style(_load(target)) != style:
                write(style, target)
        elif style != DEFAULT_STYLE:
            write(style, target)
    return {"style": style}


@router.delete("/style")
def reset_style() -> dict:
    """« Réinitialiser le style »: the file goes, the next case starts in Helvetica 12 black."""
    try:
        with held(style_path(), _STYLE_LOCK):
            style_path().unlink(missing_ok=True)
    except OSError as error:
        raise DocumentError("mentions_write_failed", f"cannot remove style_texte.json: {error.strerror}",
                            status=422) from error
    return {"style": None}


@router.put("/{mention_id}")
def edit(mention_id: str, body: Any = Body(None)) -> dict:
    text = _mention_text(body)
    with held(path(), _MENTIONS_LOCK):
        data = read()
        data["mentions"][_index(data, mention_id)]["text"] = text
        return _saved(data)


@router.delete("/{mention_id}")
def delete(mention_id: str) -> dict:
    with held(path(), _MENTIONS_LOCK):
        data = read()
        del data["mentions"][_index(data, mention_id)]
        return _saved(data)


def _move(mention_id: str, step: int) -> dict:
    with held(path(), _MENTIONS_LOCK):
        data = read()
        i = _index(data, mention_id)
        j = i + step
        if not 0 <= j < len(data["mentions"]):
            return state(data)
        data["mentions"][i], data["mentions"][j] = data["mentions"][j], data["mentions"][i]
        return _saved(data)


@router.post("/{mention_id}/monter")
def move_up(mention_id: str) -> dict:
    return _move(mention_id, -1)


@router.post("/{mention_id}/descendre")
def move_down(mention_id: str) -> dict:
    return _move(mention_id, 1)
