"""Step 88: the highlighter, the strike-out, the comments and the private notes of a PDF.

Everything written here is a standard annotation (ISO 32000, 12.5.6): Highlight, StrikeOut and
Text, with an appearance, a date (/CreationDate, /M), an author (/T) and a stable name (/NM,
``purepdf-<32 hex>``), so any other reader shows them. The « Surligné » of richtext.py paints
the page instead; the two share nothing.

What the page and the other steps call
--------------------------------------

* ``listing(revision)``: the annotations of the document, those of other software included, in
  the order of the pages then of their place. Each item::

      {"id": "purepdf-...",        # for every other call; stable while the document is open
       "page": 0,                  # 0 based
       "kind": "highlight" | "strikeout" | "underline" | "squiggly" | "note" | "other",
       "color": "#ffe066" | None,
       "tone": "yellow" | "green" | "pink" | "blue" | "other" | None,   # None: no highlight
       "text": "...",              # the comment, "" without one; "" for a private note
       "private": False,           # a private note of PurePDF: its text needs the password
       "seal": "",                 # of a private note: its salt, which changes with its text
       "comment": True,            # shown among the comments (a note, or any item with a text)
       "made_as": "comment" | "highlight" | None,   # how PurePDF made it, None: another software
       "author": "...", "created": iso | None, "modified": iso | None,
       "reply": False,             # an answer to another comment (/IRT)
       "locked": False,            # its file forbids to change it (/F Locked or ReadOnly)
       "boxes": [[x, y, w, h, angle], ...],         # of a text mark, [] for a note
       "rect": [x0, y0, x1, y1],
       "excerpt": "..."}           # the text of the page under the boxes, read now

  Boxes and rectangles are in points on the displayed page (rotation included), the space and
  the form of the words of ``selection.layer``. The excerpt is never stored in the file: a
  passage corrected or redacted later leaves no copy of its old text (recette, point 6).
* ``highlight(parts, color, revision)``, ``strike(parts, color, revision)``: ``parts`` is a list
  of ``{"page": n, "boxes": [[x, y, w, h, angle], ...]}``, one annotation per page. ``color`` is
  a name of ``TONES`` or ``#rrggbb``.
* ``comment(text, revision, parts= | point=, author=, password=)``: a comment on a passage is a
  blue highlight that carries it; on a point (``{"page", "x", "y"}``) a Text annotation. With a
  ``password`` it is a private note, always a Text annotation.
* ``change(id, revision, color=, text=, password=)``, ``remove(ids, revision, comment_only=)``.
* ``open_private(password)``: the texts of the private notes this password opens.
* ``mark()``, ``since(mark)``, ``drop(mark, revision)``: the annotations made since a moment (the
  presentation asks « Garder les annotations ? » at its end). ``drop`` gives the document back as
  it was, by undoing, when nothing else was done since; else it removes what was made since.
* ``print_png(page, zoom, revision)``: a page without the icons of its comments, for the printing.

Each change is one undoable step of ``document.apply``. A document whose permissions forbid the
annotations is refused (``annoter_forbidden``); a signed one follows the rules of ``save``.

Private notes
-------------

/Contents only says « Note privée PurePDF » and no author is written. The text is in the private
key /PurePDFNote, a string in base64 of ``MAGIC | salt (16) | nonce (12) | AES-256-GCM``. The
key comes from the password by scrypt (``SCRYPT``: the parameters belong to the version named by
``MAGIC``, never read from the file, so a hostile PDF cannot ask for gigabytes); salt and nonce
are drawn again at every writing. The clear text is padded to a multiple of ``PAD`` bytes, so
the length says little. Both primitives come from the package ``cryptography``. The password and
the clear text live in the arguments of these functions only: no log, no detail of an error, no
state of this module holds them, and the undo history holds the encrypted form.
"""

from __future__ import annotations

import base64
import binascii
import colorsys
import contextlib
import math
import os
import re
import struct
import time
import unicodedata
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pymupdf

from app.engine import document, selection, structure
from app.engine.document import DocumentError

_mu = pymupdf.mupdf

TONES = {"yellow": "#ffe066", "green": "#a6f0b4", "pink": "#ffb0d3", "blue": "#a9d3ff"}
STRIKE_COLOR = "#d92d20"
NOTE_COLOR = "#2563eb"
MAX_TEXT = 10_000        # characters of a comment
MAX_BOXES = 2_000        # lines of one passage, the words of a line joined
MAX_WORDS = 100_000      # boxes received in one call, one per word
# What is read of a file, of anyone: a mark of thousands of boxes, a page of thousands of marks
# are drawn by MuPDF as ever, but are not worth a document that no longer answers.
MAX_ITEMS = 5_000        # annotations listed
MAX_READ_BOXES = 300     # boxes of one mark given and searched; no excerpt above
MAX_EXCERPT = 300        # characters of an excerpt
READ_SECONDS = 1.5       # of the excerpts of one page, the document held meanwhile
LIST_SECONDS = 10.0      # of the excerpts of one listing
TURN_SECONDS = 0.3       # of the pages read in one hold of the document
OPEN_SECONDS = 5.0       # of one call of ``open_private``
MAX_AUTHOR = 80
MIN_PASSWORD, MAX_PASSWORD = 8, 200
NOTE_SIZE = 18.0         # points, side of the icon of a note
PRIVATE_TEXT = "Note privée PurePDF"
PRIVATE_KEY = "PurePDFNote"
MAGIC = b"PPN1"
SALT = slice(5, 27)   # of the base64 of a note: its salt, new at every writing, tells two writings apart
SCRYPT = {"length": 32, "n": 2 ** 17, "r": 8, "p": 1}   # 128 MiB, about 0.3 s
PAD = 256
MAX_BLOB = 200_000       # characters of the base64 read from a file
MAX_UNDO = 30            # steps ``drop`` undoes one by one

_KINDS = {
    pymupdf.PDF_ANNOT_HIGHLIGHT: "highlight",
    pymupdf.PDF_ANNOT_STRIKE_OUT: "strikeout",
    pymupdf.PDF_ANNOT_UNDERLINE: "underline",
    pymupdf.PDF_ANNOT_SQUIGGLY: "squiggly",
    pymupdf.PDF_ANNOT_TEXT: "note",
}
_MARKS = ("highlight", "strikeout", "underline", "squiggly")
# neither comments nor marks of a reader: what a redaction waits for, what other tasks own
_SKIPPED = (pymupdf.PDF_ANNOT_REDACT, pymupdf.PDF_ANNOT_POPUP, pymupdf.PDF_ANNOT_LINK,
            pymupdf.PDF_ANNOT_WIDGET)
_NAME = "purepdf-"
_SUBJECTS = {"highlight": "Surlignage", "strikeout": "Rature", "comment": "Commentaire"}
_HEX = re.compile(r"#[0-9a-fA-F]{6}")
_F_NOZOOM, _F_NOROTATE, _F_READONLY, _F_LOCKED = 8, 16, 64, 128


def _refuse(code: str, detail: str, status: int = 400) -> DocumentError:
    return DocumentError(code, detail, status=status)


# ---- what a call gives -----------------------------------------------------------------------

def _check(doc: pymupdf.Document, revision: Any) -> None:
    """The document may be annotated, and is still the one the caller read."""
    if revision is not None and (isinstance(revision, bool) or revision != document._s.revision):
        raise _refuse("stale_revision", "the document changed since it was read", 409)
    if not doc.permissions & pymupdf.PDF_PERM_ANNOTATE:
        raise _refuse("annoter_forbidden", "the permissions of the document forbid annotations", 403)


def _number(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) \
            or abs(value) > 1e6:
        raise _refuse("invalid_input", "a coordinate is not a finite number")
    return float(value)


def _page_no(doc: pymupdf.Document, value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise _refuse("invalid_input", "page must be an integer")
    if not 0 <= value < doc.page_count:
        raise _refuse("no_such_page", f"no page {value}", 404)
    return value


def _parts(doc: pymupdf.Document, parts: Any) -> list[tuple[int, list[list[float]]]]:
    """[(page, boxes)] of a passage, each page once, in the order of the document."""
    if not isinstance(parts, list) or not parts:
        raise _refuse("invalid_input", "parts must be a list of {page, boxes}")
    found: dict[int, list[list[float]]] = {}
    total = 0
    for part in parts:
        if not isinstance(part, dict) or not isinstance(part.get("boxes"), list) or not part["boxes"]:
            raise _refuse("invalid_input", "a part must be {page, boxes}")
        boxes = found.setdefault(_page_no(doc, part.get("page")), [])
        for box in part["boxes"]:
            if not isinstance(box, (list, tuple)) or len(box) != 5:
                raise _refuse("invalid_input", "a box must be [x, y, width, height, angle]")
            x, y, w, h, angle = (_number(v) for v in box)
            if w <= 0 or h <= 0:
                raise _refuse("invalid_input", "a box must have a width and a height")
            box = [x, y, w, h, angle]
            if not (boxes and _joined(boxes[-1], box)):
                boxes.append(box)
            total += 1
        if total > MAX_WORDS or sum(map(len, found.values())) > MAX_BOXES:
            raise _refuse("annoter_too_long", "the passage is too long")
    return sorted(found.items())


def _joined(last: list[float], box: list[float]) -> bool:
    """Extend ``last`` to ``box`` when they follow each other on one line, the space between two
    words included, so that a line is marked in one piece."""
    if abs(last[4] - box[4]) > 0.5:
        return False
    c, s = math.cos(math.radians(last[4])), math.sin(math.radians(last[4]))
    dx, dy = box[0] - last[0], box[1] - last[1]
    along, across = dx * c + dy * s, dy * c - dx * s
    h = min(last[3], box[3])
    if abs(across) > 0.2 * h or abs(last[3] - box[3]) > 0.35 * h or not -0.5 * h < along - last[2] < 1.5 * h:
        return False
    last[2] = max(last[2], along + box[2])
    return True


def _hex(value: Any, default: str | None = None) -> str:
    if value is None and default is not None:
        return default
    if isinstance(value, str) and value in TONES:
        return TONES[value]
    if isinstance(value, str) and _HEX.fullmatch(value):
        return value.lower()
    raise _refuse("invalid_input", "color must be a known name or #rrggbb")


def _rgb(text: str) -> tuple[float, float, float]:
    return tuple(int(text[i:i + 2], 16) / 255 for i in (1, 3, 5))


def _text(value: Any) -> str:
    """A comment: new lines as \\n, no other control character, never empty."""
    if not isinstance(value, str):
        raise _refuse("invalid_input", "text must be a string")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise _refuse("invalid_input", "the text is not valid Unicode") from None
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    value = "".join(c for c in value if c in "\n\t" or unicodedata.category(c) != "Cc").strip()
    if not value:
        raise _refuse("annoter_empty_text", "the comment is empty")
    if len(value) > MAX_TEXT:
        raise _refuse("annoter_text_too_long", f"a comment holds {MAX_TEXT} characters at most")
    return value


def clean_author(value: Any) -> str:
    """The name written in /T: one line, bounded; "" for none."""
    if value is None:
        return ""
    if not isinstance(value, str):
        raise _refuse("invalid_input", "author must be a string")
    value = " ".join("".join(c if unicodedata.category(c)[0] != "C" else " " for c in value).split())
    return value[:MAX_AUTHOR].strip()


# ---- the private notes ----------------------------------------------------------------------

def _secret(password: Any, new: bool) -> bytes:
    if not isinstance(password, str) or not password:
        raise _refuse("annoter_password_required", "a password is needed")
    try:
        # an accent typed on another keyboard may come decomposed: same password
        data = unicodedata.normalize("NFKC", password).encode("utf-8")
    except UnicodeEncodeError:
        raise _refuse("invalid_input", "the password is not valid Unicode") from None
    if new and len(password) < MIN_PASSWORD:
        raise _refuse("annoter_password_short", f"a password has {MIN_PASSWORD} characters at least")
    if len(password) > MAX_PASSWORD:
        raise _refuse("annoter_password_long", f"a password has {MAX_PASSWORD} characters at most")
    return data


def _derive(secret: bytes, salt: bytes) -> bytes:
    # imported here and below: only a private note loads the package, never the start
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

    return Scrypt(salt=salt, **SCRYPT).derive(secret)


def _seal(text: str, secret: bytes) -> str:
    """The value of /PurePDFNote for ``text``: a new salt and a new nonce at every call."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    data = text.encode("utf-8")
    clear = struct.pack(">I", len(data)) + data
    clear += b"\0" * (-len(clear) % PAD)
    salt, nonce = os.urandom(16), os.urandom(12)
    sealed = AESGCM(_derive(secret, salt)).encrypt(nonce, clear, MAGIC)
    return base64.b64encode(MAGIC + salt + nonce + sealed).decode("ascii")


def _unseal(value: str, secret: bytes) -> str | None:
    """The clear text, None for another password. ValueError: not a private note of PurePDF, or
    of a version this one does not know."""
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    try:
        blob = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("damaged") from None
    if len(value) > MAX_BLOB or blob[:4] != MAGIC or len(blob) < 4 + 16 + 12 + 16:
        raise ValueError("damaged")
    try:
        clear = AESGCM(_derive(secret, blob[4:20])).decrypt(blob[20:32], blob[32:], MAGIC)
    except InvalidTag:
        return None
    size = struct.unpack(">I", clear[:4])[0]
    return clear[4:4 + size].decode("utf-8", "replace")


# ---- reading --------------------------------------------------------------------------------

def _quad_of(box: list[float], m: pymupdf.Matrix) -> pymupdf.Quad:
    """The quadrilateral, in the space of the page ``m`` leads to, of a box of the displayed page."""
    x, y, w, h, angle = box
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    return pymupdf.Quad(pymupdf.Point(x, y) * m,
                        pymupdf.Point(x + w * c, y + w * s) * m,
                        pymupdf.Point(x - h * s, y + h * c) * m,
                        pymupdf.Point(x + w * c - h * s, y + w * s + h * c) * m)


def _color_of(annot: pymupdf.Annot) -> str | None:
    color = (annot.colors or {}).get("stroke")
    values = [float(v) for v in color or []]
    if len(values) == 1:
        values = values * 3
    elif len(values) == 4:
        values = [(1 - v) * (1 - values[3]) for v in values[:3]]
    if len(values) != 3:
        return None
    return "#" + "".join(f"{max(0, min(255, round(v * 255))):02x}" for v in values)


def tone_of(color: str | None) -> str:
    """The highlighter whose colour is the nearest in hue: another software has its own yellow."""
    if color is None:
        return "yellow"   # /C is optional; every reader then draws yellow
    if color in TONES.values():
        return next(k for k, v in TONES.items() if v == color)
    h, s, v = colorsys.rgb_to_hsv(*_rgb(color))
    hue = h * 360
    if s < 0.12 or v < 0.35:
        return "other"
    for tone, low, high in (("yellow", 42, 72), ("green", 72, 172), ("blue", 172, 255), ("pink", 290, 348)):
        if low <= hue < high:
            return tone
    return "other"


def _string(doc: pymupdf.Document, xref: int, key: str) -> str:
    kind, value = doc.xref_get_key(xref, key)
    return value if kind == "string" else ""


_read: dict[int, dict[tuple, str]] = {}   # revision of a page -> boxes of a mark -> its excerpt


MANY_MARKS = 8   # marks of one page above which its text is read once, not under each mark


def _lines(page: pymupdf.Page, clip: pymupdf.Rect | None = None) -> list[list]:
    """The lines of the page (or of ``clip``) in the order of reading: [box, line, None], the last
    for the words ``_words`` finds, only in the lines a mark touches."""
    read = page.get_text("rawdict", flags=selection.FLAGS, **({} if clip is None else {"clip": clip}))
    return [[line["bbox"], line, None] for block in read["blocks"] for line in block.get("lines", [])]


def _words(line: list, m: pymupdf.Matrix) -> list[list[tuple]]:
    """The words of a line of ``_lines``: lists of (character, x, y), its middle on the displayed page."""
    if line[2] is None:
        line[2] = []
        for chars in selection._words_of_line(line[1]):
            word = []
            for char, _span in chars:
                x0, y0, x1, y1 = char["bbox"]
                x, y = (x0 + x1) / 2, (y0 + y1) / 2
                word.append((char["c"], x * m.a + y * m.c + m.e, x * m.b + y * m.d + m.f))
            line[2].append(word)
    return line[2]


def _excerpts(doc: pymupdf.Document, page_no: int, items: list[dict], seconds: float) -> None:
    """The text of the page under the boxes of each text mark, in the order of reading. Kept while
    the page does not change (its revision, step 42), except for a scan, whose text comes when
    the OCR has read it. After ``seconds`` the marks left have none."""
    until = time.monotonic() + seconds
    page = selection._text_page(doc, page_no)
    revision = selection._page_rev(doc, page_no) if page.parent is doc else None
    kept = _read.setdefault(revision, {}) if revision is not None else {}
    m = doc[page_no].rotation_matrix
    todo = []
    for it in items:
        key = tuple(map(tuple, it["boxes"]))
        if key in kept:
            it["excerpt"] = kept[key]
        else:
            todo.append((it, key))
    back = ~m
    zones = []
    for it, _key in todo:
        zone = pymupdf.Rect()
        if not it["cut"]:
            quads = [_quad_of(b, back) for b in it["boxes"]]
            zone = pymupdf.Rect(quads[0].rect)
            for q in quads[1:]:
                zone |= q.rect
            zone += (-1, -1, 1, 1)
        zones.append(zone)
    # step 97: read under each mark, a page of hundreds of them was read hundreds of times
    whole = None
    read = [zone for (it, _key), zone in zip(todo, zones) if not it["cut"]]
    if len(read) >= MANY_MARKS:
        whole = _lines(page, pymupdf.Rect(min(z.x0 for z in read), min(z.y0 for z in read),
                                          max(z.x1 for z in read), max(z.y1 for z in read)))
    for (it, key), zone in zip(todo, zones):
        if it["cut"] or time.monotonic() > until:
            kept[key] = ""
            continue
        boxes = [(math.cos(math.radians(b[4])), math.sin(math.radians(b[4])), b) for b in it["boxes"]]
        words: list[str] = []
        size = 0
        shown = zone * m
        left, top, right, bottom = shown.x0, shown.y0, shown.x1, shown.y1
        # few marks: read in the zone of the mark only, a full page of text takes ten times longer
        for line in whole if whole is not None else _lines(page, zone):
            x0, y0, x1, y1 = line[0]
            if x1 < zone.x0 or x0 > zone.x1 or y1 < zone.y0 or y0 > zone.y1:
                continue
            if size > MAX_EXCERPT or time.monotonic() > until:
                break
            for chars in _words(line, m):
                word = ""
                for char, px, py in chars:
                    if not (left <= px <= right and top <= py <= bottom):
                        continue
                    for c, s, (x, y, w, h, _a) in boxes:
                        dx, dy = px - x, py - y
                        if 0 <= dx * c + dy * s <= w and 0 <= dy * c - dx * s <= h:
                            word += char
                            break
                if word:
                    words.append(word)
                    size += len(word) + 1
        said = " ".join(words)
        it["excerpt"] = kept[key] = said if len(said) <= MAX_EXCERPT else said[:MAX_EXCERPT].rstrip() + "…"


def _shown(page: pymupdf.Page) -> tuple[float, ...]:
    """The matrix from the space of the file to the displayed page, as plain numbers."""
    m = _mu.FzMatrix()
    _mu.pdf_page_transform(page._pdf_page(), _mu.FzRect(), m)
    return m.a, m.b, m.c, m.d, m.e, m.f


def _boxes_of(obj, m: tuple[float, ...]) -> tuple[list[list[float]], bool]:
    """The boxes of a text mark (/QuadPoints) on the displayed page, and whether it has too many."""
    points = _mu.pdf_dict_gets(obj, "QuadPoints")
    count = _mu.pdf_array_len(points) // 8 if points.m_internal and _mu.pdf_is_array(points) else 0
    a, b, c, d, e, f = m
    boxes = []
    for i in range(min(count, MAX_READ_BOXES)):
        v = [_mu.pdf_to_real(_mu.pdf_array_get(points, 8 * i + k)) for k in range(6)]
        ul, ur, ll = ((x * a + y * c + e, x * b + y * d + f) for x, y in zip(v[::2], v[1::2]))
        boxes.append([round(ul[0], 2), round(ul[1], 2), round(math.hypot(ur[0] - ul[0], ur[1] - ul[1]), 2),
                      round(math.hypot(ll[0] - ul[0], ll[1] - ul[1]), 2),
                      round(math.degrees(math.atan2(ur[1] - ul[1], ur[0] - ul[0])), 2)])
    return boxes, count > MAX_READ_BOXES


def _has(obj, key: str) -> bool:
    found = _mu.pdf_dict_gets(obj, key)
    return bool(found.m_internal) and (_mu.pdf_is_indirect(found) or not _mu.pdf_is_null(found))


def _item(page: pymupdf.Page, annot: pymupdf.Annot, obj, code: int, m: tuple[float, ...]) -> dict:
    """One annotation as ``listing`` gives it, its ``id`` left to ``_items``: ``obj`` its object,
    ``m`` the matrix of ``_shown``. Every number read once: a list holds thousands of them."""
    doc, xref = page.parent, _mu.pdf_to_num(obj)
    kind = _KINDS.get(code, "other")
    info = annot.info
    boxes, cut = _boxes_of(obj, m) if kind in _MARKS else ([], False)
    r = _mu.pdf_bound_annot(annot.this)   # already on the displayed page
    rect = (min(r.x0, r.x1), min(r.y0, r.y1), max(r.x0, r.x1), max(r.y0, r.y1))
    name = info.get("id") or ""
    sealed = _string(doc, xref, PRIVATE_KEY) if xref and kind == "note" else ""
    private = bool(sealed)
    text = "" if private else (info.get("content") or "").replace("\r\n", "\n").replace("\r", "\n")
    reply = bool(xref) and _has(obj, "IRT")
    made_as = None
    if name.startswith(_NAME):
        made_as = "comment" if kind == "note" or info.get("subject") == _SUBJECTS["comment"] else "highlight"
    color = _color_of(annot)
    return {"id": "", "name": name, "xref": xref, "page": page.number, "kind": kind, "color": color,
            "tone": tone_of(color) if kind == "highlight" else None,
            "text": text, "private": private, "seal": sealed[SALT],
            "comment": private or bool(text.strip()) or kind == "note", "made_as": made_as,
            "author": info.get("title") or "",
            "created": structure._pdf_date(info.get("creationDate")),
            "modified": structure._pdf_date(info.get("modDate")),
            "reply": reply, "locked": not xref or bool(_mu.pdf_annot_flags(annot.this) & (_F_READONLY | _F_LOCKED)),
            "fixed": code == pymupdf.PDF_ANNOT_FREE_TEXT, "cut": cut,
            "boxes": boxes, "rect": [round(v, 2) for v in rect], "excerpt": ""}


def _annots(page: pymupdf.Page):
    """The annotations of the page, each led to by the one before (step 97): ``page.annots()`` looks
    for each one from the first, so a page of a thousand of them took a million steps."""
    annot = page.first_annot
    while annot:
        yield annot
        annot = annot.next


_listed: list = []   # [document, revision, the items ``_items`` gave], the last reading


def _items(doc: pymupdf.Document) -> list[dict]:
    """Every annotation shown, with its ``id``: its /NM when it is the first of the document to
    carry it, else its object number (another software may number per page; a page duplicated
    carries the names of the first one). Read once per revision of the open document: its opening
    asks for them twice, and each change looks for its annotation among them."""
    if doc is not document._s.doc:
        return _read_items(doc)
    if not _listed or _listed[0] is not doc or _listed[1] != document._s.revision:
        _listed[:] = [doc, document._s.revision, _read_items(doc)]
    return [dict(it) for it in _listed[2]]


def _read_items(doc: pymupdf.Document) -> list[dict]:
    out: list[dict] = []
    seen: set[str] = set()
    for page in doc:
        if doc.xref_get_key(page.xref, "Annots")[0] == "null":
            continue
        mine = []
        m = _shown(page)
        for annot in _annots(page):
            code, obj = _mu.pdf_annot_type(annot.this), _mu.pdf_annot_obj(annot.this)
            if code in _SKIPPED:
                continue
            # the state a reviewer gives a comment in Acrobat (« Accepted »): not a comment
            if _has(obj, "StateModel"):
                continue
            item = _item(page, annot, obj, code, m)
            if item["kind"] == "other" and not item["comment"]:
                continue   # a drawing or a stamp without a word: nothing to read in a list
            mine.append(item)
            if len(out) + len(mine) >= MAX_ITEMS:
                break
        mine.sort(key=lambda it: (it["rect"][1], it["rect"][0]))
        for item in mine:
            name = item["name"]
            if name and name not in seen and len(name) <= 200 and not re.fullmatch(r"x\d+", name):
                seen.add(name)
                item["id"] = name
            else:
                item["id"] = f"x{item['xref']}" if item["xref"] else f"x0-{item['page']}-{len(out)}"
            out.append(item)
        if len(out) >= MAX_ITEMS:
            break
    return out


def _public(item: dict) -> dict:
    return {k: v for k, v in item.items() if k not in ("name", "xref", "cut")}


@selection._utf8_out
def listing(revision: Any = None) -> dict:
    """The annotations of the document (see the head)."""
    with document.locked() as doc:
        if revision is not None and revision != document._s.revision:
            raise _refuse("stale_revision", f"revision {revision} is not the current one", 409)
        items = _items(doc)
        current = document._s.revision
        allowed = bool(doc.permissions & pymupdf.PDF_PERM_ANNOTATE)
        held = set(document._s.page_revs)
        for old in [k for k in _read if k not in held]:
            del _read[old]
    by_page: dict[int, list[dict]] = {}
    for item in items:
        if item["boxes"]:
            by_page.setdefault(item["page"], []).append(item)
    until = time.monotonic() + LIST_SECONDS
    todo = list(by_page.items())
    while todo and time.monotonic() < until:
        # some pages at a time: the images of the pages go on meanwhile. One page only at each turn
        # waited behind twenty images of an opening, a hundred times (step 97).
        with document.locked() as doc:
            if document._s.revision != current:
                raise _refuse("stale_revision", "the document changed while it was read", 409)
            turn = min(until, time.monotonic() + TURN_SECONDS)
            while todo and (left := until - time.monotonic()) > 0:
                page_no, marks = todo.pop(0)
                # a page whose text cannot be read keeps its annotations, without excerpts
                with contextlib.suppress(RuntimeError, ValueError):
                    _excerpts(doc, page_no, marks, min(READ_SECONDS, left))
                if time.monotonic() > turn:
                    break
    return {"revision": current, "allowed": allowed, "items": [_public(it) for it in items]}


def _found(doc: pymupdf.Document, ids: Any) -> list[dict]:
    if not isinstance(ids, list) or not ids or not all(isinstance(i, str) for i in ids):
        raise _refuse("invalid_input", "ids must be a list of strings")
    known = {it["id"]: it for it in _items(doc)}
    out = []
    for i in dict.fromkeys(ids):
        if i not in known:
            raise _refuse("annoter_unknown", "this annotation is not in the document any more", 404)
        if known[i]["locked"]:
            raise _refuse("annoter_locked", "the file forbids to change this annotation", 409)
        out.append(known[i])
    return out


# ---- writing --------------------------------------------------------------------------------

_created: list[str] = []      # /NM of every annotation made since the document was opened
_marks: list[tuple[int, int]] = []   # a mark: (length of _created, state of the document) then


def _forget() -> None:
    _listed.clear()
    _created.clear()
    _marks.clear()
    _read.clear()


document.on_close(_forget)


def _now() -> str:
    """The local time as a PDF date (that of PyMuPDF gives the summer offset all year)."""
    offset = time.strftime("%z")
    return time.strftime("D:%Y%m%d%H%M%S") + f"{offset[:3]}'{offset[3:5]}'"


def _put(doc: pymupdf.Document, xref: int, key: str, value: str | None) -> None:
    doc.xref_set_key(xref, key, pymupdf.get_pdf_str(value) if value is not None else "null")


def _describe(doc: pymupdf.Document, xref: int, made: str, author: str, text: str | None) -> str:
    """Write the name, the dates, the author, the subject and the comment of a new annotation."""
    name = _NAME + uuid.uuid4().hex
    now = _now()
    _put(doc, xref, "NM", name)
    _put(doc, xref, "CreationDate", now)
    _put(doc, xref, "M", now)
    _put(doc, xref, "Subj", _SUBJECTS[made])
    if author:
        _put(doc, xref, "T", author)
    if text is not None:
        _put(doc, xref, "Contents", text)
    return name


def _mark_text(doc: pymupdf.Document, kind: str, parts: list, color: str, made: str,
               author: str, text: str | None = None) -> list[str]:
    names = []
    for i, (page_no, boxes) in enumerate(parts):
        page = doc[page_no]
        quads = [_quad_of(b, page.derotation_matrix) for b in boxes]
        annot = page.add_highlight_annot(quads) if kind == "highlight" else page.add_strikeout_annot(quads)
        annot.set_colors(stroke=_rgb(color))
        annot.update()
        # a comment over two pages is written once, on the first one; the name of the others is
        # built on the first name, so that they leave with it
        names.append(_describe(doc, annot.xref, made, author, text if i == 0 else None))
        if made == "comment" and i:
            names[i] = f"{names[0]}+{i}"
            _put(doc, annot.xref, "NM", names[i])
    return names


# The icon of a note, drawn in a square of 18: a bubble, or a padlock for a private note.
_ICONS = {
    False: (b"q 1 1 1 rg %s RG 1.4 w 1 j 3 5.8 m 3 15 l 15.6 15 l 15.6 5.8 l 8.4 5.8 l 5.2 2.6 l"
            b" 5.2 5.8 l h B Q"),
    True: (b"q 1 1 1 rg %s RG 1.4 w 1 j 5.8 9 m 5.8 12.4 l 5.8 14.3 7.2 15.8 9 15.8 c 10.8 15.8 12.2 14.3"
           b" 12.2 12.4 c 12.2 9 l S 3.4 2.6 11.2 7 re B 9 5.2 m 9 7 l S Q"),
}


def _user_space(page: pymupdf.Page) -> pymupdf.Matrix:
    """The matrix from the space of the file to the displayed page, its crop box included."""
    box, ctm = _mu.FzRect(), _mu.FzMatrix()
    _mu.pdf_page_transform(page._pdf_page(), box, ctm)
    return pymupdf.Matrix(ctm.a, ctm.b, ctm.c, ctm.d, ctm.e, ctm.f)


def _note(doc: pymupdf.Document, page_no: int, x: float, y: float, private: bool, author: str,
          text: str, sealed: str | None) -> str:
    page = doc[page_no]
    # the whole icon stays on the page shown, whatever point was asked
    x = min(max(x, 0.0), max(0.0, page.rect.width - NOTE_SIZE))
    y = min(max(y, 0.0), max(0.0, page.rect.height - NOTE_SIZE))
    r = pymupdf.Rect(x, y, x + NOTE_SIZE, y + NOTE_SIZE) * page.derotation_matrix
    r.normalize()
    annot = page.add_text_annot(r.tl, "", icon="Comment")
    annot.set_colors(stroke=_rgb(NOTE_COLOR))
    annot.set_flags(_F_NOZOOM | _F_NOROTATE)   # no Print bit: other readers do not print it either
    annot.update()
    xref = annot.xref
    # NoRotate turns the icon about the top left corner of /Rect: that corner is where the top
    # left corner of the icon shows, so the rectangle is written from it
    corner = pymupdf.Point(x, y) * ~_user_space(page)
    doc.xref_set_key(xref, "Rect", "[%.2f %.2f %.2f %.2f]"
                     % (corner.x, corner.y - NOTE_SIZE, corner.x + NOTE_SIZE, corner.y))
    look = structure._ref_of(doc, xref, "AP/N")
    color = b" ".join(b"%.3f" % v for v in _rgb(NOTE_COLOR))
    doc.update_stream(look, _ICONS[private] % color)
    doc.xref_set_key(look, "BBox", "[0 0 18 18]")
    doc.xref_set_key(look, "Matrix", "[1 0 0 1 0 0]")
    doc.xref_set_key(look, "Resources", "<<>>")
    name = _describe(doc, xref, "comment", author, text)
    if sealed is not None:
        _put(doc, xref, PRIVATE_KEY, sealed)
    return name


def _apply(name: str, fn, label: str, pages: list[int]) -> list[str]:
    """One undoable step; the names ``fn`` returns are those of the annotations it made."""
    names = document.apply("annoter_" + name, fn, label=label, pages=pages)
    _created.extend(names or [])
    return names or []


def highlight(parts: Any, color: Any = None, revision: Any = None, author: Any = None) -> list[str]:
    """Highlight a passage; the ids of the annotations made, one per page."""
    with document.locked() as doc:
        _check(doc, revision)
        where, tint, who = _parts(doc, parts), _hex(color, TONES["yellow"]), clean_author(author)
        return _apply("highlight", lambda d: _mark_text(d, "highlight", where, tint, "highlight", who),
                      "Surlignage", [n for n, _ in where])


def strike(parts: Any, color: Any = None, revision: Any = None, author: Any = None) -> list[str]:
    """Strike a passage out: the text stays in the page."""
    with document.locked() as doc:
        _check(doc, revision)
        where, tint, who = _parts(doc, parts), _hex(color, STRIKE_COLOR), clean_author(author)
        return _apply("strike", lambda d: _mark_text(d, "strikeout", where, tint, "strikeout", who),
                      "Rature", [n for n, _ in where])


def _beside(doc: pymupdf.Document, page_no: int, boxes: list) -> tuple[float, float]:
    """The place of the note of a passage: the right margin, at the height of its first line."""
    corners = [p for b in boxes[:1] for p in _quad_of(b, pymupdf.Matrix(1, 1))]
    return doc[page_no].rect.width - NOTE_SIZE - 6, min(p.y for p in corners)


def comment(text: Any, revision: Any = None, parts: Any = None, point: Any = None,
            author: Any = None, password: Any = None) -> list[str]:
    """A comment, or a private note with a ``password`` (see the head)."""
    body = _text(text)
    who = clean_author(author)
    if (parts is None) == (point is None):
        raise _refuse("invalid_input", "give either parts or point")
    sealed = None
    with document.locked() as doc:
        _check(doc, revision)       # refused before the slow derivation
        state = document._s.revision
    if password is not None:
        sealed = _seal(body, _secret(password, new=True))   # off the lock: the page keeps answering
        body, who = PRIVATE_TEXT, ""
    with document.locked() as doc:
        _check(doc, state)
        if point is not None:
            if not isinstance(point, dict):
                raise _refuse("invalid_input", "point must be {page, x, y}")
            page_no = _page_no(doc, point.get("page"))
            x, y = _number(point.get("x")), _number(point.get("y"))
        else:
            where = _parts(doc, parts)
            if sealed is None:
                return _apply("comment", lambda d: _mark_text(d, "highlight", where, TONES["blue"],
                                                              "comment", who, body),
                              "Commentaire", [n for n, _ in where])
            page_no = where[0][0]
            x, y = _beside(doc, page_no, where[0][1])
        return _apply("comment", lambda d: [_note(d, page_no, x, y, sealed is not None, who, body, sealed)],
                      "Note privée" if sealed else "Commentaire", [page_no])


def _set_text(doc: pymupdf.Document, xref: int, text: str | None) -> None:
    """Write or take away a comment, and every other copy of its former text: the rich text
    (/RC) and what its popup holds."""
    _put(doc, xref, "Contents", text)
    _put(doc, xref, "RC", None)
    popup = structure._ref_of(doc, xref, "Popup")
    if popup is not None:
        _put(doc, popup, "Contents", None)
        _put(doc, popup, "RC", None)
    _put(doc, xref, "M", _now())


def change(ident: Any, revision: Any = None, color: Any = None, text: Any = None,
           password: Any = None) -> None:
    """Change the colour of an annotation, its comment, or both. The text of a private note is
    written with its own password, checked first."""
    if color is None and text is None:
        raise _refuse("invalid_input", "nothing to change")
    tint = _hex(color) if color is not None else None
    body = _text(text) if text is not None else None
    with document.locked() as doc:
        _check(doc, revision)
        item = _found(doc, [ident])[0]
        state = document._s.revision
        old = _string(doc, item["xref"], PRIVATE_KEY) if item["private"] else None
    if body is not None and item["fixed"]:
        raise _refuse("annoter_fixed_text", "this text is drawn on the page by another software", 409)
    if tint is not None and item["kind"] not in _MARKS:
        raise _refuse("invalid_input", "only a text mark has a colour to change")
    sealed = None
    if old is not None:
        secret = _secret(password, new=False)
        try:
            known = _unseal(old, secret)
        except ValueError:
            raise _refuse("annoter_private_damaged", "the private note cannot be read", 409) from None
        if known is None:
            raise _refuse("annoter_wrong_password", "the password does not open this note", 403)
        sealed = _seal(body, secret)

    def write(d: pymupdf.Document) -> None:
        xref = item["xref"]
        if tint is not None:
            page = d[item["page"]]   # held: an annotation whose page is freed cannot be written
            annot = page.load_annot(xref)
            annot.set_colors(stroke=_rgb(tint))
            annot.update()
            _put(d, xref, "M", _now())
        if sealed is not None:
            _set_text(d, xref, PRIVATE_TEXT)
            _put(d, xref, PRIVATE_KEY, sealed)
        elif body is not None:
            _set_text(d, xref, body)

    with document.locked() as doc:
        _check(doc, state)
        label = "Modification d'une note privée" if sealed else \
            "Modification d'un commentaire" if body is not None else "Changement de couleur"
        document.apply("annoter_change", write, label=label, pages=[item["page"]])


def _delete(doc: pymupdf.Document, items: list[dict]) -> None:
    """Take annotations off their pages, their popups and replies with them, and empty each
    object: no text of theirs stays in the bytes, even unreferenced."""
    gone: set[int] = set()
    for item in items:
        xref = item["xref"]
        if xref in gone:   # a reply already removed with its comment
            continue
        page = doc[item["page"]]
        with_it = structure._satellites(page, xref) | {xref}
        page.delete_annot(page.load_annot(xref))
        for x in with_it:
            structure._empty(doc, x)
        gone |= with_it


def remove(ids: Any, revision: Any = None, comment_only: Any = False) -> None:
    """Remove annotations. ``comment_only``: the « supprimer » of a comment; a passage that was
    highlighted for itself keeps its highlight and only loses its comment."""
    with document.locked() as doc:
        _check(doc, revision)
        items = _found(doc, ids)
        keep = [it for it in items if comment_only and it["kind"] in _MARKS and it["made_as"] != "comment"]
        drop_ = [it for it in items if it not in keep]
        roots = tuple(it["name"] + "+" for it in drop_ if it["made_as"] == "comment")
        if roots:   # the other pages of the same passage
            drop_ += [it for it in _items(doc) if it["name"].startswith(roots) and not it["locked"]
                      and all(it["xref"] != d["xref"] for d in drop_)]

        def write(d: pymupdf.Document) -> None:
            for it in keep:
                _set_text(d, it["xref"], None)
            _delete(d, drop_)

        only = comment_only or all(it["comment"] for it in items)
        many = len(items) > 1
        label = ("Suppression de commentaires" if many else "Suppression d'un commentaire") if only else \
            ("Suppression d'annotations" if many else "Suppression d'une annotation")
        document.apply("annoter_remove", write, label=label, pages=sorted({it["page"] for it in keep + drop_}))


# ---- the private notes, opened --------------------------------------------------------------

@selection._utf8_out
def open_private(password: Any, ids: Any = None) -> dict:
    """``{"texts": {id: text}, "seals": {id: seal}, "locked": [ids], "damaged": [ids], "left": [ids]}``:
    what this password opens, among the notes ``ids`` when given; ``seals`` says of which writing
    each text is, ``left`` the notes not tried after OPEN_SECONDS, for another call. Refused
    (``annoter_wrong_password``) when every note was tried and none opens. Nothing is kept here."""
    secret = _secret(password, new=False)
    if ids is not None and not (isinstance(ids, list) and all(isinstance(i, str) for i in ids)):
        raise _refuse("invalid_input", "ids must be a list of strings")
    with document.locked() as doc:
        sealed = [(it["id"], _string(doc, it["xref"], PRIVATE_KEY)) for it in _items(doc)
                  if it["private"] and (ids is None or it["id"] in ids)]
    if not sealed:
        raise _refuse("annoter_no_private", "the document has no private note", 409)

    until = time.monotonic() + OPEN_SECONDS

    def read(value: str) -> tuple[str, str | None]:
        if time.monotonic() > until:
            return "left", None
        try:
            text = _unseal(value, secret)
        except ValueError:
            return "damaged", None
        return ("locked", None) if text is None else ("open", text)

    # two at a time: each derivation holds 128 MiB for a moment
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(read, [value for _id, value in sealed]))
    texts = {i: text for (i, _v), (state, text) in zip(sealed, results) if state == "open"}
    locked = [i for (i, _v), (state, _t) in zip(sealed, results) if state == "locked"]
    damaged = [i for (i, _v), (state, _t) in zip(sealed, results) if state == "damaged"]
    left = [i for (i, _v), (state, _t) in zip(sealed, results) if state == "left"]
    if not texts and not left:
        if not locked:
            raise _refuse("annoter_private_damaged", "the private notes cannot be read", 409)
        raise _refuse("annoter_wrong_password", "the password opens no private note", 403)
    seals = {i: v[SALT] for i, v in sealed if i in texts}
    return {"texts": texts, "seals": seals, "locked": locked, "damaged": damaged, "left": left}


# ---- since a mark ---------------------------------------------------------------------------

def mark() -> int:
    """A mark of now, for ``since`` and ``drop``; forgotten with the document."""
    with document.locked():
        _marks.append((len(_created), document._s.state_id))
        return len(_marks) - 1


def _mark(value: Any) -> tuple[int, int]:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < len(_marks):
        raise _refuse("annoter_unknown_mark", "this mark is not of the open document", 409)
    return _marks[value]


def _steps(state: int) -> int | None:
    """How many steps lead back to ``state``, when each one is a step of this module; else None."""
    undo = document._s.undo
    if document._s.state_id == state:
        return 0
    for n, step in enumerate(reversed(undo), 1):
        if not step[0].startswith("annoter_"):
            return None
        if step[3] == state:
            return n
    return None


def since(value: Any) -> dict:
    """``{"ids": [...], "changed": bool}``: the annotations made since the mark and still there,
    and whether anything of this module changed since (a removal, a colour)."""
    with document.locked() as doc:
        count, state = _mark(value)
        made = set(_created[count:])
        ids = [it["id"] for it in _items(doc) if it["name"] in made]
        steps = _steps(state)
        return {"ids": ids, "changed": bool(ids) or bool(steps)}


def drop(value: Any, revision: Any = None) -> None:
    """Take back what was annotated since the mark (see the head)."""
    with document.locked() as doc:
        count, state = _mark(value)
        _check(doc, revision)
        steps = _steps(state)
        if steps is not None and steps <= MAX_UNDO:
            for _ in range(steps):
                document.undo()
            return
        made = set(_created[count:])
        items = [it for it in _items(doc) if it["name"] in made]
        if items:
            document.apply("annoter_remove", lambda d: _delete(d, items), label="Suppression d'annotations",
                           pages=sorted({it["page"] for it in items}))


# ---- printing -------------------------------------------------------------------------------

def print_png(page_no: Any, zoom: Any, revision: Any = None) -> bytes:
    """The page as ``document.render_png`` gives it, without its notes (Text annotations, those
    of other software included): drawn piece by piece, the open document is not touched."""
    zoom = _number(zoom)
    zoom = min(max(zoom, document.THUMB_MIN_ZOOM), document.MAX_ZOOM)
    with document.locked() as doc:
        if revision is not None and revision != document._s.revision:
            raise _refuse("stale_revision", f"revision {revision} is not the current one", 409)
        page = doc[_page_no(doc, page_no)]
        area = abs(page.rect.width * page.rect.height)
        if area * zoom * zoom > document.MAX_PIXELS:
            zoom = max(math.sqrt(document.MAX_PIXELS / area) * 0.999, document.THUMB_MIN_ZOOM)
        pdf_page = page._pdf_page()
        ctm = _mu.fz_scale(zoom, zoom)
        box = _mu.fz_round_rect(_mu.fz_transform_rect(_mu.fz_bound_page(pdf_page.super()), ctm))
        pix = _mu.fz_new_pixmap_with_bbox(_mu.fz_device_rgb(), box, _mu.FzSeparations(), 0)
        _mu.fz_clear_pixmap_with_value(pix, 255)
        device = _mu.fz_new_draw_device(_mu.FzMatrix(), pix)
        cookie = _mu.FzCookie()
        _mu.pdf_run_page_contents(pdf_page, device, ctm, cookie)
        annot = _mu.pdf_first_annot(pdf_page)
        while annot.m_internal:
            if _mu.pdf_annot_type(annot) not in (pymupdf.PDF_ANNOT_TEXT, pymupdf.PDF_ANNOT_POPUP):
                _mu.pdf_run_annot(annot, device, ctm, cookie)
            annot = _mu.pdf_next_annot(annot)
        _mu.pdf_run_page_widgets(pdf_page, device, ctm, cookie)
        _mu.fz_close_device(device)
        out = pymupdf.Pixmap("raw", pix)   # as PyMuPDF does: no alpha added
    return document.png_bytes(out)
