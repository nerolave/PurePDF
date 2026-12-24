"""Step 48, « Signature gardée »: the signatures the user chose to keep, proposed the next time
(one at step 48, several since step 79), and a date written by hand (step 96).

Stored in the folder of the preferences of the user (the folder of
``preferences.preferences_path()``: ``%APPDATA%\\EditeurPDF``, or the folder of
``EDITEUR_PDF_PREFERENCES``, which the tests always set), never anywhere else:

* ``signature_gardee.json``: ``kind`` (``draw``, ``image`` or ``typed``), ``format`` (``png`` or
  ``jpeg``), ``width`` and ``height`` (its last size on the page, in points) and, for a typed
  name, ``text``, ``font`` and ``color``;
* ``signature_gardee.png`` or ``signature_gardee.jpg``: its image (the drawing, the image
  file chosen, or the picture of the typed name);
* ``signatures_gardees.json`` (``{"signatures": [...]}``, each one described as above) and one
  image ``signatures_gardees-<id>.png`` or ``.jpg`` each (step 79): the signatures kept besides
  the first one, only when there are several.

The first signature keeps the place and the format of step 48, so that a version before step 79
still reads, resizes, replaces or forgets it. Three more keys, absent from a signature alone and
never renamed: ``id`` (eight random hexadecimal digits; ``premiere`` when absent), ``name`` (one
line, 40 characters; « Signature N » when absent) and ``used`` (a counter, never a clock: the
highest is the last used; 0 when absent). The first one forgotten while others stay, its files go,
then the last used of the others takes its place, then leaves the list: a stop leaves that one in the
list alone, or in both places, where the reading drops the one of the list.

Nothing is kept unless the page asks for it: the check box « Garder cette signature » of the
window is never stored, so it is never ticked for a new signature (one made for someone else is
never kept by default).

Routes, all under ``/api/signature-gardee`` (token and local Host checked by the server):

* ``GET``: ``{"signature": null | {kind, format, width, height, image, ...}}``, the last used,
  ``image`` a data URL, with its ``id`` and ``name`` unless it is alone and never renamed; a missing,
  empty, unreadable or incomplete store gives ``null``, never an error.
* ``GET /liste``: ``{"signatures": [{id, name, kind, ...}]}``, the last used first; a damaged one is
  left out alone.
* ``POST`` ``{kind, width, height, png | image, text, font, color, name}`` (``name`` optional): adds a
  signature, answered as ``{"signature": ...}``; no more than MAX_KEPT.
  ``png`` is the data URL of a drawing, checked as a drawn signature is
  (``overlay.load_drawing``); ``image`` the id of an image file held by ``/api/overlay/image-file``
  (already checked by ``overlay.load_image``).
* ``POST /taille`` ``{width, height, id}``: the last size on the page of the signature ``id`` (absent:
  the last used), which becomes the last used.
* ``PUT /{id}/nom`` ``{name}``: renames it. ``DELETE /{id}``: forgets it, its image removed at once.
* ``DELETE``: forgets them all, and the date written by hand; every file is removed at once.
* ``GET /date``, ``POST /date`` ``{day, width, height, png}``, ``POST /date/taille`` ``{width, height}``,
  ``DELETE /date``: the date written by hand (step 96), answered as ``{"date": null | {day, width, height,
  image}}``. One only: a new one replaces it. ``day`` is the day it was written, ``YYYY-MM-DD``.
* ``POST /date/poser`` ``{page, rect, png}``: writes a date written by hand on the page, one operation.

The date written by hand has its own files, ``date_manuscrite.json`` (``format``, ``width``, ``height``,
``day``) and ``date_manuscrite.png``, which no version before step 96 reads: it can never be taken for a
signature there. « Oublier » of all the signatures (``DELETE``) removes it too.

Keeping a signature is all or nothing: the image and the description are first written under
temporary names, and replace the old ones only once both are written; a refused replacement puts
the old image back, so a failure leaves the old kept signature whole. A write refuses (``signature_gardee_write_failed``)
as long as a description cannot be read for a reason that passes (held by an antivirus, a backup):
it would lose what it did not read. Every read, change and
write of these files holds ``mentions.held`` on the description (``_LOCK`` and the file
``signature_gardee.json.lock``, across the processes of the tabs, B16). Every value read from the store or a body passes the one
strict check of ``mentions`` (``one_line`` for every text, ``number``, ``color``: a signature with a
refused value reads as not kept).

No error detail, address or log carries the content of a signature (its name, a name typed, an image).
"""

from __future__ import annotations

import base64
import datetime
import json
import os
import re
import secrets
import tempfile
import threading
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Body

from app.engine import document, overlay
from app.engine.document import DocumentError, replace_flushed
from app.routes import mentions, preferences

router = APIRouter(prefix="/api/signature-gardee")

KINDS = ("draw", "image", "typed")
SUFFIX = {"png": ".png", "jpeg": ".jpg"}
MIN_SIDE, MAX_SIDE = 1.0, 14400.0  # points: the largest side of a PDF page
MAX_FONT = 200
MAX_KEPT = 30
MAX_LABEL = 40
MAX_USED = 2 ** 53  # past it, a counter is a damaged one
FIRST = "premiere"  # the id of the first signature as long as none is stored
_ID = re.compile(r"[0-9a-f]{8}")
_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")  # not \d (any script); fullmatch, not $
_LOCK = threading.Lock()  # every read, change and write of the kept signatures, through held()
LABEL_DATE = "Ajout d'une date manuscrite"


def folder() -> Path:
    return preferences.preferences_path().parent


def json_path() -> Path:
    return folder() / "signature_gardee.json"


def image_path(fmt: str) -> Path:
    return folder() / ("signature_gardee" + SUFFIX[fmt])


def others_path() -> Path:
    return folder() / "signatures_gardees.json"


def other_image_path(signature_id: str, fmt: str) -> Path:
    return folder() / ("signatures_gardees-" + signature_id + SUFFIX[fmt])


def date_json_path() -> Path:
    return folder() / "date_manuscrite.json"


def date_image_path() -> Path:
    return folder() / "date_manuscrite.png"


def _held(read: bool = False):
    """The one lock of every kept signature, of this process and of the other tabs (mentions.held)."""
    return mentions.held(json_path(), _LOCK, read=read, failed="signature_gardee_write_failed")


def _failed(error: OSError) -> DocumentError:
    return DocumentError("signature_gardee_write_failed", f"cannot write the kept signature: {error.strerror}",
                         status=422)


def _temp(folder_: Path, data: bytes) -> str:
    """``data`` written whole in a temporary file of ``folder_``; its name."""
    folder_.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".signature-", suffix=".tmp", dir=folder_)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise
    return temp


def _write(path: Path, data: bytes) -> None:
    """Through a temporary file of the same folder, then replaced: never half a file."""
    try:
        temp = _temp(path.parent, data)
        try:
            replace_flushed(temp, path)
        except BaseException:
            Path(temp).unlink(missing_ok=True)
            raise
    except OSError as error:
        raise _failed(error) from error


def _write_both(image: Path, raw: bytes, description: bytes, described: Path | None = None) -> None:
    """The image and the description (``described``, by default the one of the first signature), all or nothing: both written under
    temporary names first, then put in place; when the description cannot replace the old one,
    the old image is put back (or the new one removed when there was none)."""
    temps: list[str] = []
    try:
        try:
            old_image = image.read_bytes()
        except FileNotFoundError:
            old_image = None
        temps.append(_temp(image.parent, raw))
        temps.append(_temp(image.parent, description))
        replace_flushed(temps[0], image)
        try:
            replace_flushed(temps[1], described or json_path())
        except OSError:
            try:
                if old_image is None:
                    image.unlink(missing_ok=True)
                else:
                    _write(image, old_image)
            except (OSError, DocumentError):
                pass  # the first error is the one told
            raise
    except OSError as error:
        raise _failed(error) from error
    finally:
        for temp in temps:
            Path(temp).unlink(missing_ok=True)


def _side(value: Any) -> float | None:
    return mentions.number(value, MIN_SIDE, MAX_SIDE)


def _json(path: Path, strict: bool) -> Any:
    """The content of ``path``, None when it is missing or damaged. One that cannot be read now
    (held by another program) reads as missing too, but for a write (``strict``), refused."""
    try:
        return json.loads(path.read_bytes().decode("utf-8-sig"))  # the mark of the Notepad too (79/B12)
    except FileNotFoundError:
        return None
    except OSError as error:
        if strict:
            raise _failed(error) from error
        return None
    except (ValueError, RecursionError):  # empty, not UTF-8, not JSON, nested too deep
        return None


def _signature(data: dict) -> dict | None:
    """A kept signature as the store describes it, None when anything is missing or wrong; its
    ``font`` is None when this PC has no handwriting font (not damaged, but not to be shown)."""
    # every text through the one check of mentions; an unhashable value never reaches ``in SUFFIX``
    kind, fmt = mentions.one_line(data.get("kind"), 8), mentions.one_line(data.get("format"), 8)
    width, height = _side(data.get("width")), _side(data.get("height"))
    if kind not in KINDS or fmt not in SUFFIX or width is None or height is None:
        return None
    out = {"kind": kind, "format": fmt, "width": width, "height": height}
    if kind == "typed":
        text = mentions.one_line(data.get("text"), overlay.MAX_NAME)  # no lone surrogate (B13)
        font = mentions.one_line(data.get("font"), MAX_FONT)
        color = mentions.color(data.get("color"))
        if not text or not font or color is None:
            return None
        # a font not (or no more) a handwriting font of the list is read as the first of them (66 B13)
        offered = overlay.handwriting_fonts()
        font = mentions.font_id(font, offered) or (offered[0]["id"] if offered else None)
        out.update(text=text, font=font, color=color)
    return out


def _picture(path: Path, fmt: str) -> bytes | None:
    """The image of a kept signature, None when it is missing or not one; OSError when it cannot
    be read now."""
    try:
        # step 65, B14: never more than the bound in memory, whatever size the file has
        with open(path, "rb") as handle:
            if os.fstat(handle.fileno()).st_size > overlay.MAX_IMAGE_BYTES:
                return None
            raw = handle.read(overlay.MAX_IMAGE_BYTES + 1)
    except FileNotFoundError:
        return None
    return raw if len(raw) <= overlay.MAX_IMAGE_BYTES and overlay._sniff(raw) == fmt else None


def _entry(data: dict, signature_id: str, first: bool) -> dict:
    """One signature of the store: ``data`` its description as stored, ``signature`` the checked
    one, ``raw`` its image. ``damaged``: nothing to show nor to lose. Neither damaged nor
    ``shown``: kept, but its image cannot be read now or no handwriting font is installed."""
    used = data.get("used")
    entry = {"id": signature_id, "first": first, "data": data, "signature": _signature(data), "raw": None,
             "name": mentions.one_line(data.get("name"), MAX_LABEL),
             "used": used if type(used) is int and 0 <= used < MAX_USED else 0, "damaged": True, "shown": False}
    signature = entry["signature"]
    if signature is not None:
        fmt = signature["format"]
        try:
            entry["raw"] = _picture(image_path(fmt) if first else other_image_path(signature_id, fmt), fmt)
            entry["damaged"] = entry["raw"] is None
        except OSError:
            entry["damaged"] = False
        entry["shown"] = entry["raw"] is not None and signature.get("font", "") is not None
    return entry


def _free_name(entries: list[dict]) -> str:
    taken, n = {e["name"] for e in entries if not e["damaged"]}, 1
    while f"Signature {n}" in taken:
        n += 1
    return f"Signature {n}"


def _stored_id(item: Any) -> str | None:
    value = item.get("id") if isinstance(item, dict) else None
    return value if isinstance(value, str) and _ID.fullmatch(value) else None


def _items(strict: bool) -> list:
    data = _json(others_path(), strict)
    items = data.get("signatures") if isinstance(data, dict) else None
    return items if isinstance(items, list) else []


def _read(strict: bool = False) -> list[dict]:
    """Every signature of the store, damaged ones included, the last used first (the first one of
    the store before the others when they are equal); the caller holds the lock."""
    data = _json(json_path(), strict)
    entries = [_entry(data, _stored_id(data) or FIRST, True)] if isinstance(data, dict) and data else []
    seen = {e["id"] for e in entries if not e["damaged"]}
    for item in _items(strict):
        signature_id = _stored_id(item)
        if signature_id and signature_id not in seen:
            seen.add(signature_id)
            entries.append(_entry(item, signature_id, False))
    for entry in entries:
        entry["name"] = entry["name"] or ("Signature 1" if entry["first"] else _free_name(entries))
    return sorted(entries, key=lambda e: -e["used"])


def _view(entry: dict) -> dict:
    return {**entry["signature"], "image": "data:image/" + entry["signature"]["format"] + ";base64,"
            + base64.b64encode(entry["raw"]).decode("ascii")}


def _named(entry: dict) -> dict:
    return {"id": entry["id"], "name": entry["name"], **_view(entry)}


def state() -> dict:
    with _held(read=True):
        return _state()


def _state(signature_id: str | None = None) -> dict:
    """The signature ``signature_id``, by default the last used: the one proposed."""
    entries = [e for e in _read() if not e["damaged"]]
    entry = next((e for e in entries if e["shown"] and signature_id in (None, e["id"])), None)
    if entry is None:
        return {"signature": None}
    # alone and never renamed, the answer is the one of step 48
    bare = len(entries) == 1 and entry["id"] == FIRST and "name" not in entry["data"]
    return {"signature": _view(entry) if bare else _named(entry)}


def _dump(data: dict) -> bytes:
    # in ASCII: half a character in one entry (valid JSON) never keeps the others from being
    # written (79/B08)
    return json.dumps(data).encode("ascii")


def _save_others(items: list[dict]) -> None:
    """The list of the signatures kept besides the first one, its file removed when it is empty,
    then the images it no longer names."""
    if items:
        _write(others_path(), _dump({"signatures": items}))
    else:
        _unlink(others_path())
    named = {other_image_path(item["id"], fmt).name for item in items for fmt in SUFFIX}
    for path in _other_images():
        if path.name not in named:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass  # never read: removed by the next write


def _other_images() -> list[Path]:
    return [path for path in folder().glob("signatures_gardees-*") if path.is_file()]


def _others(entries: list[dict]) -> list[dict]:
    return [e["data"] for e in entries if not e["first"]]


def _change(entries: list[dict], entry: dict, **change: Any) -> None:
    """``change`` written in the description of ``entry``."""
    entry["data"] = {**entry["data"], **change}
    entry["name"] = change.get("name") or entry["name"]
    if entry["first"]:
        _write(json_path(), _dump(entry["data"]))
    else:
        _save_others(_others(entries))
        # a promotion refused then (79/B11); a description there but damaged is left as it is, its
        # image too: a hand can still repair them
        if not json_path().exists():
            _promote(entries)


def _promote(entries: list[dict]) -> None:
    """The last used of ``entries``, none of them the first one, put in the first place, the only
    one a version before step 79 reads."""
    heir = next((e for e in entries if e["shown"]), None)
    if heir is None:
        return
    try:
        _write_both(image_path(heir["signature"]["format"]), heir["raw"],
                    _dump({**heir["data"], "name": heir["name"]}))
        _save_others(_others([e for e in entries if e is not heir]))
    except DocumentError:
        pass  # still read in the list; in both places, the reading drops the one of the list


def _none() -> DocumentError:
    return DocumentError("signature_gardee_none", "this signature is not kept", status=404)


def _known(entries: list[dict], signature_id: Any) -> dict:
    """The signature ``signature_id`` to change, the last used when it is None."""
    for entry in entries:
        if entry["shown"] and signature_id in (None, entry["id"]):
            return entry
    if any(not e["damaged"] and signature_id in (None, e["id"]) for e in entries):
        raise DocumentError("signature_gardee_write_failed", "the kept signature cannot be read now", status=422)
    raise _none()


def _next_used(entries: list[dict]) -> int:
    return max((e["used"] for e in entries), default=0) + 1


def _unlink(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError as error:
        raise DocumentError("signature_gardee_write_failed", f"cannot remove the kept signature: {error.strerror}",
                            status=422) from error


def _put_back(gone: list[tuple[Path, bytes]]) -> None:
    for path, raw in gone:
        try:
            _write(path, raw)
        except DocumentError:
            pass  # the refusal that comes is the one told


def _remove(paths: list[Path]) -> list[tuple[Path, bytes]]:
    """Every file of ``paths`` removed, or none: one refused (held by another program), those already
    gone are put back, so what was listed stays listed and can be forgotten again. Their contents."""
    gone = []
    try:
        for path in paths:
            try:
                with open(path, "rb") as handle:
                    raw = handle.read(overlay.MAX_IMAGE_BYTES + 1)
            except FileNotFoundError:
                continue
            except OSError as error:
                raise _failed(error) from error
            _unlink(path)
            if len(raw) <= overlay.MAX_IMAGE_BYTES:  # larger, it was never read: nothing to put back
                gone.append((path, raw))
    except DocumentError:
        _put_back(gone)
        raise
    return gone


def _label(value: Any) -> str:
    name = mentions.one_line(value, MAX_LABEL)
    if not name:
        raise DocumentError("signature_gardee_bad_request", f"name must be one line of 1 to {MAX_LABEL} characters",
                            status=422)
    return name


def _body(body: Any) -> dict:
    if not isinstance(body, dict):
        raise DocumentError("signature_gardee_bad_request", "the body must be a JSON object", status=422)
    return body


def _size(body: dict) -> tuple[float, float]:
    width, height = _side(body.get("width")), _side(body.get("height"))
    if width is None or height is None:
        raise DocumentError("signature_gardee_bad_size",
                            f"width and height must be within {MIN_SIDE} and {MAX_SIDE} points", status=422)
    return width, height


@router.get("")
def get_kept() -> dict:
    return state()


@router.get("/liste")
def get_list() -> dict:
    with _held(read=True):
        return {"signatures": [_named(e) for e in _read() if e["shown"]]}


@router.post("")
def keep(body: Any = Body(None)) -> dict:
    b = _body(body)
    kind = mentions.one_line(b.get("kind"), 8)
    if kind not in KINDS:
        raise DocumentError("signature_gardee_bad_request", "kind must be draw, image or typed", status=422)
    width, height = _size(b)
    name = None if b.get("name") is None else _label(b["name"])
    entry = {"kind": kind, "width": width, "height": height}
    if kind == "typed":
        if mentions.font_id(b.get("font"), overlay.handwriting_fonts()) is None:
            raise DocumentError("signature_gardee_bad_request", "font must be the id of a handwriting font of the list",
                                status=422)
        probe = _signature({**entry, "format": "png", "text": b.get("text"), "font": b.get("font"),
                            "color": b.get("color")})
        if probe is None:
            raise DocumentError("signature_gardee_bad_request", "text, font and color of the typed name are wrong",
                                status=422)
        entry.update(text=probe["text"], font=probe["font"], color=probe["color"])
    if kind == "image":
        raw = overlay.held_image(b.get("image"))  # checked by load_image when it was chosen
    else:
        raw = overlay.load_drawing(b.get("png"))  # PNG, bounded, decoded whole, transparent background
    entry["format"] = overlay._sniff(raw)
    with _held():
        entries = _read(strict=True)
        kept = [e for e in entries if not e["damaged"]]
        if len(kept) >= MAX_KEPT:
            raise DocumentError("signature_gardee_too_many", f"no more than {MAX_KEPT} signatures", status=422)
        signature_id = FIRST
        if kept:
            while signature_id == FIRST or any(e["id"] == signature_id for e in entries):
                signature_id = secrets.token_hex(4)
            entry.update(id=signature_id, name=name or _free_name(entries), used=_next_used(entries))
        elif name:
            entry["name"] = name
        if any(e["first"] for e in kept):
            image = other_image_path(signature_id, entry["format"])
            _write(image, raw)
            try:
                _save_others([*_others(entries), entry])
            except DocumentError:
                image.unlink(missing_ok=True)
                raise
        else:
            _write_both(image_path(entry["format"]), raw, _dump(entry))
            for fmt in SUFFIX:
                if fmt != entry["format"]:
                    try:  # kept already: an image of the other format left behind is never read
                        image_path(fmt).unlink(missing_ok=True)
                    except OSError:
                        pass
        return _state(signature_id)


@router.post("/taille")
def set_size(body: Any = Body(None)) -> dict:
    b = _body(body)
    width, height = _size(b)
    with _held():
        entries = _read(strict=True)
        entry = _known(entries, b.get("id"))
        change = {"width": width, "height": height}
        if sum(not e["damaged"] for e in entries) > 1:
            change["used"] = _next_used(entries)
        _change(entries, entry, **change)
        return _state(entry["id"])


@router.put("/{signature_id}/nom")
def rename(signature_id: str, body: Any = Body(None)) -> dict:
    name = _label(_body(body).get("name"))
    with _held():
        entries = _read(strict=True)
        _change(entries, _known(entries, signature_id), name=name)
        return _state(signature_id)


@router.delete("")
def forget() -> dict:
    with _held():
        _remove([*map(image_path, SUFFIX), *_other_images(), json_path(), others_path(),
                 date_image_path(), date_json_path()])
        return _state()


# ---- the date written by hand (step 96) ----


def _day(value: Any) -> str | None:
    """A real day ``YYYY-MM-DD``, None for anything else."""
    text = mentions.one_line(value, 10)
    if not text or not _DAY.fullmatch(text):
        return None
    try:
        datetime.date.fromisoformat(text)
    except ValueError:
        return None
    return text


def _date_state(strict: bool = False) -> dict:
    """The kept date, none when it is missing or damaged (or cannot be read now, but for a write,
    ``strict``, refused); the caller holds the lock."""
    data = _json(date_json_path(), strict)
    if not isinstance(data, dict):
        return {"date": None}
    day, width, height = _day(data.get("day")), _side(data.get("width")), _side(data.get("height"))
    if day is None or width is None or height is None:
        return {"date": None}
    try:
        raw = _picture(date_image_path(), "png")
    except OSError as error:
        if strict:
            raise _failed(error) from error
        raw = None
    if raw is None:
        return {"date": None}
    return {"date": {"day": day, "width": width, "height": height,
                     "image": "data:image/png;base64," + base64.b64encode(raw).decode("ascii")}}


def _date_dump(day: str, width: float, height: float) -> bytes:
    return _dump({"format": "png", "width": width, "height": height, "day": day})


@router.get("/date")
def get_date() -> dict:
    with _held(read=True):
        return _date_state()


@router.post("/date")
def keep_date(body: Any = Body(None)) -> dict:
    b = _body(body)
    width, height = _size(b)
    day = _day(b.get("day"))
    if day is None:
        raise DocumentError("signature_gardee_bad_request", "day must be a real day YYYY-MM-DD", status=422)
    raw = overlay.load_drawing(b.get("png"))
    with _held():
        _write_both(date_image_path(), raw, _date_dump(day, width, height), date_json_path())
        return _date_state()


@router.post("/date/taille")
def set_date_size(body: Any = Body(None)) -> dict:
    width, height = _size(_body(body))
    with _held():
        kept = _date_state(strict=True)["date"]
        if kept is None:
            raise _none()
        _write(date_json_path(), _date_dump(kept["day"], width, height))
        return _date_state()


@router.delete("/date")
def forget_date() -> dict:
    with _held():
        _remove([date_image_path(), date_json_path()])
        return _date_state()


@router.post("/date/poser")
def lay_date(body: Any = Body(None)) -> dict:
    b = _body(body)
    with document.locked() as doc:
        args = overlay.check_drawing(doc, b.get("page"), b.get("rect"), b.get("png"))
        document.apply("add_handwritten_date", lambda d: overlay.insert_drawing(d, **args), label=LABEL_DATE,
                       pages=document.own_pages(doc, [args["page"]]))
    return document.info()


@router.delete("/{signature_id}")
def forget_one(signature_id: str) -> dict:
    with _held():
        entries = _read(strict=True)
        mine = [e for e in entries if e["id"] == signature_id]  # a damaged one is forgotten too
        if not mine:
            raise _none()
        rest = [e for e in entries if e["id"] != signature_id]
        paths = []
        if signature_id != FIRST:
            paths += [other_image_path(signature_id, fmt) for fmt in SUFFIX]
        first = any(e["first"] for e in mine)
        # without a first one described, an image in its place was left by a stop of a promotion
        if first or not any(e["first"] for e in entries):
            paths += map(image_path, SUFFIX)
        if first:
            paths.append(json_path())
        listed = any(_stored_id(item) == signature_id for item in _items(strict=True))
        gone = _remove(paths)
        if listed:
            try:
                _save_others(_others(rest))
            except DocumentError:
                _put_back(gone)
                raise
        if first:
            _promote(rest)
        return _state()
