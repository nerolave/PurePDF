"""Step 48, « Signature gardée »: the signature the user chose to keep, proposed the next time.

Stored in the folder of the preferences of the user (the folder of
``preferences.preferences_path()``: ``%APPDATA%\\EditeurPDF``, or the folder of
``EDITEUR_PDF_PREFERENCES``, which the tests always set), never anywhere else:

* ``signature_gardee.json``: ``kind`` (``draw``, ``image`` or ``typed``), ``format`` (``png`` or
  ``jpeg``), ``width`` and ``height`` (its last size on the page, in points) and, for a typed
  name, ``text``, ``font`` and ``color``;
* ``signature_gardee.png`` or ``signature_gardee.jpg``: its image (the drawing, the image
  file chosen, or the picture of the typed name).

Nothing is kept unless the page asks for it: the check box « Garder cette signature » of the
window is never stored, so it is never ticked for a new signature (one made for someone else is
never kept by default).

Routes, all under ``/api/signature-gardee`` (token and local Host checked by the server):

* ``GET``: ``{"signature": null | {kind, format, width, height, image, ...}}``, ``image`` a data
  URL; a missing, empty, unreadable or incomplete store gives ``null``, never an error.
* ``POST`` ``{kind, width, height, png | image, text, font, color}``: keeps a signature.
  ``png`` is the data URL of a drawing, checked as a drawn signature is
  (``overlay.load_drawing``); ``image`` the id of an image file held by ``/api/overlay/image-file``
  (already checked by ``overlay.load_image``).
* ``POST /taille`` ``{width, height}``: the last size of the kept signature on the page.
* ``DELETE``: forgets it; both files are removed at once.
* ``POST /signer-et-dater`` ``{page, signature, date}``: « Signer et dater », the signature and,
  under it, the date of the day written as ONE operation of the document (one « Annuler »).
  ``signature`` is ``{kind: "image", rect, image}``, ``{kind: "draw", rect, png}`` or
  ``{kind: "typed", x, y, text, font, size, color}`` (the bodies of /api/overlay/image,
  /signature-drawing and /signature-text); ``date`` is ``{x, y, size, text}``, ``text`` a date
  ``DD/MM/YYYY`` written in Helvetica, black.

Keeping a signature is all or nothing: the image and the description are first written under
temporary names, and replace the old ones only once both are written; a refused replacement puts
the old image back, so a failure leaves the old kept signature whole. Every read, change and
write of the two files holds ``mentions.held`` on the description (``_LOCK`` and the file
``signature_gardee.json.lock``, across the processes of the tabs, B16). Every value read from the store or a body passes the one
strict check of ``mentions`` (``one_line`` for every text, ``number``, ``color``: a refused value
of the store reads as no signature kept).

No error detail carries the content of a signature (a name typed, an image): the checks of the
engine that would quote it are given back with their code only.
"""

from __future__ import annotations

import base64
import datetime
import json
import os
import re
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
_DATE = re.compile(r"([0-9]{2})/([0-9]{2})/([0-9]{4})")  # not \d (any script); fullmatch, not $
_LOCK = threading.Lock()  # every read, change and write of signature_gardee.json and its image, through held()
DATE_FONT, DATE_COLOR = "helv", "#000000"
LABEL_SIGN_AND_DATE = "Signature et date"


def folder() -> Path:
    return preferences.preferences_path().parent


def json_path() -> Path:
    return folder() / "signature_gardee.json"


def image_path(fmt: str) -> Path:
    return folder() / ("signature_gardee" + SUFFIX[fmt])


def _held(read: bool = False):
    """The lock of the kept signature, of this process and of the other tabs (mentions.held)."""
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


def _write_both(image: Path, raw: bytes, description: bytes) -> None:
    """The image and the description of a kept signature, all or nothing: both written under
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
            replace_flushed(temps[1], json_path())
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


def _stored() -> dict:
    try:
        data = json.loads(json_path().read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):  # missing, empty, not JSON, nested too deep
        return {}
    return data if isinstance(data, dict) else {}


def _signature(data: dict) -> dict | None:
    """The kept signature as the store describes it, None when anything is missing or wrong."""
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
        if font is None:
            return None
        out.update(text=text, font=font, color=color)
    return out


def state() -> dict:
    with _held(read=True):
        return _state()


def _state() -> dict:
    signature = _signature(_stored())
    if signature is not None:
        try:
            # step 65, B14: never more than the bound in memory, whatever size the file has
            with open(image_path(signature["format"]), "rb") as handle:
                too_large = os.fstat(handle.fileno()).st_size > overlay.MAX_IMAGE_BYTES
                raw = b"" if too_large else handle.read(overlay.MAX_IMAGE_BYTES + 1)
        except OSError:
            signature = None
        else:
            if too_large or overlay._sniff(raw) != signature["format"] or len(raw) > overlay.MAX_IMAGE_BYTES:
                signature = None
            else:
                signature["image"] = ("data:image/" + signature["format"] + ";base64,"
                                      + base64.b64encode(raw).decode("ascii"))
    return {"signature": signature}


def _save(data: dict) -> None:
    _write(json_path(), json.dumps(data, ensure_ascii=False).encode("utf-8"))


def _unlink(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError as error:
        raise DocumentError("signature_gardee_write_failed", f"cannot remove the kept signature: {error.strerror}",
                            status=422) from error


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


def _quiet(error: DocumentError) -> DocumentError:
    """The refusal ``error`` of the engine without its detail nor extras, which may quote the
    name typed (``unsupported_chars``, given back as ``signature_gardee_unwritable``): its code
    alone, which the page translates."""
    code = "signature_gardee_unwritable" if error.code == "unsupported_chars" else error.code
    return DocumentError(code, code.replace("_", " "), status=error.status)


@router.get("")
def get_kept() -> dict:
    return state()


@router.post("")
def keep(body: Any = Body(None)) -> dict:
    b = _body(body)
    kind = mentions.one_line(b.get("kind"), 8)
    if kind not in KINDS:
        raise DocumentError("signature_gardee_bad_request", "kind must be draw, image or typed", status=422)
    width, height = _size(b)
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
        _write_both(image_path(entry["format"]), raw, json.dumps(entry, ensure_ascii=False).encode("utf-8"))
        for fmt in SUFFIX:
            if fmt != entry["format"]:
                try:  # kept already: an image of the other format left behind is never read
                    image_path(fmt).unlink(missing_ok=True)
                except OSError:
                    pass
        return _state()


@router.post("/taille")
def set_size(body: Any = Body(None)) -> dict:
    width, height = _size(_body(body))
    with _held():
        data = _stored()
        if _signature(data) is None:
            raise DocumentError("signature_gardee_none", "no signature is kept", status=404)
        _save({**data, "width": width, "height": height})
        return _state()


@router.delete("")
def forget() -> dict:
    with _held():
        for fmt in SUFFIX:
            _unlink(image_path(fmt))
        _unlink(json_path())
        return _state()


def _date_text(value: Any) -> str:
    value = mentions.one_line(value, 10)
    match = _DATE.fullmatch(value) if value else None
    try:
        if match:
            day, month, year = (int(g) for g in match.groups())
            datetime.date(year, month, day)
            return value
    except ValueError:
        pass
    raise DocumentError("signature_gardee_bad_request", "the date must be a real date DD/MM/YYYY", status=422)


def _signing(doc, page: Any, sig: dict):
    """The checked signature of « Signer et dater »: the function that writes it, and the id of
    the image held to release once written (None for a drawing or a name)."""
    kind = sig.get("kind")
    try:
        if kind == "image":
            args = overlay.check_image(doc, page, sig.get("rect"), sig.get("image"))
            return (lambda d: overlay.insert_image(d, **args)), args["image"]
        if kind == "draw":
            args = overlay.check_drawing(doc, page, sig.get("rect"), sig.get("png"))
            return (lambda d: overlay.insert_drawing(d, **args)), None
        if kind == "typed":
            args = overlay.check_signature_text(doc, page, sig.get("x"), sig.get("y"), sig.get("text"),
                                                sig.get("font"), sig.get("size"), sig.get("color"))
            return (lambda d: overlay.insert_text(d, **args)), None
    except DocumentError as error:
        raise _quiet(error) from None
    raise DocumentError("signature_gardee_bad_request", "kind must be draw, image or typed", status=422)


@router.post("/signer-et-dater")
def sign_and_date(body: Any = Body(None)) -> dict:
    b = _body(body)
    sig, date = b.get("signature"), b.get("date")
    if not isinstance(sig, dict) or not isinstance(date, dict):
        raise DocumentError("signature_gardee_bad_request", "signature and date must be JSON objects", status=422)
    text = _date_text(date.get("text"))
    with document.locked() as doc:
        write_signature, held = _signing(doc, b.get("page"), sig)
        dated = overlay.check_text(doc, b.get("page"), date.get("x"), date.get("y"), text, DATE_FONT,
                                   date.get("size"), DATE_COLOR)

        def run(d):
            write_signature(d)
            overlay.insert_text(d, **dated)

        document.apply("sign_and_date", run, label=LABEL_SIGN_AND_DATE,
                       pages=document.own_pages(doc, [dated["page"]]))
    if held:
        overlay.release_image(held)
    return document.info()
