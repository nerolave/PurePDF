"""Step 19: texts of the editor that stay editable, as objects of their own in the PDF.

A text of the editor is a form XObject drawn on its page by a content stream of
its own (`` q /fzFrmN Do Q ``, as ``show_pdf_page`` writes it). Its drawing is
made on a temporary page of the same geometry (MediaBox, CropBox, rotation of the
page when it was created) by the code that wrote the text before this step:
``overlay.insert_text`` (step 03) for a plain text, the writer of
``richtext.insert`` (step 07) when bold, italic, underline, an alignment or a line
height is asked. The temporary page is then shown on the page with an identity
matrix, so the text lands exactly where the old route wrote it.

The settings live in the key ``KEY`` of the XObject the page names: a PDF string
holding JSON (at most ``MAX_KEY`` characters), with an identifier ``id`` drawn at
random. Every read of a key goes through the checks of the creation
(``overlay.check_text`` and the checks of step 07); a key absent, unreadable, too
long or incoherent makes the object not editable, and never makes the opening, the
rendering or the save fail. A text of several passages (step 27) has a key of version 2,
the fields of version 1 and ``runs``, written by the writer of step 07 with those passages.

An object is named by its page and its id. Removing it removes the ``Do`` of its
XObject from the content of that page only, wherever the call is (a stream merged
by ``clean_contents`` included), and never another call; the XObject itself is
never changed (a page inserted twice keeps two independent objects). Every write
goes through ``document.apply`` with a French label.
"""

from __future__ import annotations

import base64
from collections import Counter
import json
import math
import re
import secrets
from typing import Any

import pymupdf

from app.engine import document, overlay, richtext, structure, textedit
from app.engine.document import DocumentError

KEY = "EditeurPDFTexte"
VERSION = 1  # a text of one formatting, written as before step 27
VERSION_RUNS = 2  # a text of several passages, each of its own formatting (step 27)
# Step 27: the bound of the passages keeps every key the creation accepts under MAX_KEY:
# a passage costs at most about 120 characters of JSON plus its font id and font name
# (300 each at most), so MAX_RUNS passages and twice the escaped text fit.
MAX_RUNS = 500
MAX_KEY = 400000
_RUN_FIELDS = {"text", "font", "font_name", "size", "color", "bold", "italic", "underline"}
# Step 45: struck and highlighted, written in a key (at its top and in a passage) only when they
# serve, ``strike`` true and ``highlight`` a colour: a text without them keeps the key of before,
# and a key written before (without them) is read as it was
_STYLES = frozenset({"strike", "highlight"})
_RUN_STYLE = ("font", "size", "color", "bold", "italic", "underline", "strike", "highlight")
LABEL_ADD = "Ajout de texte"
LABEL_EDIT = "Modification du texte"
LABEL_MOVE = "Déplacement du texte"
LABEL_DELETE = "Suppression du texte"
DEFAULT_FONT = "helv"
_ID = re.compile(r"^[0-9a-f]{32}$")
_FIELDS = {"v", "id", "text", "font", "font_name", "size", "color", "bold", "italic", "underline",
           "align", "line_height", "x", "y", "rotation", "rect"}


def _refuse(code: str, detail: str, status: int = 422) -> DocumentError:
    return DocumentError(code, detail, status=status)


# ---- settings ------------------------------------------------------------------------

def _check_runs(runs: Any, exact: bool, lenient: frozenset) -> list:
    """The passages ``runs`` checked one by one as the creation of a text checks it.

    ``exact``: the fields of a key read back (``_RUN_FIELDS``), else those of a request
    (``font_name`` optional and ignored). ``lenient``: the indices of passages whose missing
    font was replaced by the default one, whose letters are not checked (as in version 1).
    Every refusal of a passage answers 422 (the codes those of the creation)."""
    try:
        return _check_passages(runs, exact, lenient)
    except DocumentError as exc:
        exc.status = 422
        raise


def _check_passages(runs: Any, exact: bool, lenient: frozenset) -> list:
    if not isinstance(runs, list) or not 1 <= len(runs) <= MAX_RUNS:
        raise richtext._refuse("richtext_bad_request", f"runs must be a list of 1 to {MAX_RUNS} passages")
    out, total = [], 0
    unwritable = _unwritable(runs, lenient)
    for i, p in enumerate(runs):
        if not isinstance(p, dict):
            raise richtext._refuse("richtext_bad_request", "a passage is an object")
        keys = set(p)
        if not ((_RUN_FIELDS if exact else {"text", "font", "size", "color"}) <= keys <= _RUN_FIELDS | _STYLES):
            raise richtext._refuse("richtext_bad_request", "a passage has wrong fields")
        if exact and not _serving(p):
            raise richtext._refuse("richtext_bad_request", "a passage names a style it does not have")
        text = richtext._check_text(p["text"])
        if not text:
            raise richtext._refuse("richtext_bad_request", "a passage is empty")
        total += len(text)
        if total > richtext.MAX_TEXT:
            raise richtext._refuse("richtext_text_too_long", f"text longer than {richtext.MAX_TEXT} characters",
                                   max_length=richtext.MAX_TEXT)
        font = p["font"]
        if isinstance(font, str) and font.startswith("page:"):
            raise richtext._refuse("richtext_unknown_font", "a font of the document cannot be used here")
        chosen = overlay.font_by_id(font)
        size = overlay._number(p["size"], "size")
        if not overlay.MIN_SIZE <= size <= overlay.MAX_SIZE:
            raise DocumentError("size_out_of_range",
                                f"size must be within {overlay.MIN_SIZE} and {overlay.MAX_SIZE}")
        overlay._color(p["color"])
        if i not in lenient:
            missing = unwritable.get(chosen["id"], frozenset())
            bad = "".join(dict.fromkeys(ch for ch in text if ch in missing))
            if bad:
                raise DocumentError("unsupported_chars", f"the font cannot write: {bad!r}",
                                    chars=bad, font=chosen["name"])
        out.append({"text": text, "font": chosen["id"], "font_name": chosen["name"], "size": size,
                    "color": p["color"].lower(), "bold": richtext._check_bool(p.get("bold"), "bold"),
                    "italic": richtext._check_bool(p.get("italic"), "italic"),
                    "underline": richtext._check_bool(p.get("underline"), "underline"),
                    "strike": richtext._check_bool(p.get("strike"), "strike"),
                    "highlight": richtext.check_highlight(p.get("highlight"))})
    return out


def _serving(fields: dict) -> bool:
    """True when ``strike`` and ``highlight``, if present in a key, are as the creation writes
    them: ``strike`` true, ``highlight`` not null (step 45)."""
    return fields.get("strike", True) is True and ("highlight" not in fields or fields["highlight"] is not None)


def _styles(s: dict) -> dict:
    """``strike`` and ``highlight`` of the settings or passage ``s``, those that serve only (step 45)."""
    out = {}
    if s.get("strike"):
        out["strike"] = True
    if s.get("highlight"):
        out["highlight"] = s["highlight"]
    return out


def _unwritable(runs: list, lenient: frozenset) -> dict[str, frozenset]:
    """The letters each font of ``runs`` cannot write: font id -> characters (B04).

    The letters of all the passages of one font are checked together, so a font file is
    opened once per font, not once per passage (a key of 500 passages in a font of 13 MB),
    and one font at a time. A passage the main check refuses for another reason is skipped
    here: the main check raises its refusal as before."""
    texts: dict[str, list] = {}
    fonts: dict[str, dict] = {}
    for i, p in enumerate(runs):
        if i in lenient or not isinstance(p, dict):
            continue
        font = p.get("font")
        if not isinstance(font, str) or font.startswith("page:"):
            continue
        try:
            text = richtext._check_text(p.get("text"))
            chosen = overlay.font_by_id(font)
        except DocumentError:
            continue
        fonts[chosen["id"]] = chosen
        texts.setdefault(chosen["id"], []).append(text)
    return {fid: frozenset(overlay.unsupported_chars("".join(texts[fid]), fonts[fid])) for fid in texts}


def _merge(runs: list) -> list:
    """Neighbouring passages of the same formatting as one."""
    out: list = []
    for p in runs:
        if out and all(out[-1][k] == p[k] for k in _RUN_STYLE):
            out[-1] = {**out[-1], "text": out[-1]["text"] + p["text"]}
        else:
            out.append(dict(p))
    return out


def check(doc: pymupdf.Document, page: Any, body: dict, rotation: Any = None,
          lenient: frozenset = frozenset(), exact: bool = False, merge: bool = True) -> dict:
    """Validate the settings of a text (creation, edit or a key read back); return them normalized.

    The checks are those of the creation before this step: ``overlay.check_text`` (text,
    font, size, colour, position, letters the font can write) and, for a formatted text,
    those of ``richtext.insert``. With ``runs`` (step 27), each passage is checked so too,
    ``text`` is their concatenation and the formatting of the top is that of the first one;
    a text of one passage once merged is checked and written exactly as before. ``merge``
    false (a key read back) keeps the passages as given: a missing font replaced by the
    default one must change neither their number nor their bounds."""
    if not isinstance(body, dict):
        raise DocumentError("invalid_input", "the settings must be an object")
    if body.get("runs") is not None:
        runs = _check_runs(body["runs"], exact, lenient)
        first = runs[0]
        top = {k: body.get(k) for k in _RUN_STYLE}
        same = (isinstance(top["size"], (int, float)) and not isinstance(top["size"], bool)
                and top["size"] == first["size"] and isinstance(top["color"], str)
                and top["color"].lower() == first["color"] and top["font"] == first["font"]
                and all(richtext._check_bool(top[k], k) == first[k]
                        for k in ("bold", "italic", "underline", "strike"))
                and richtext.check_highlight(top["highlight"]) == first["highlight"])
        if not same or richtext._check_text(body.get("text")) != "".join(p["text"] for p in runs):
            raise richtext._refuse("richtext_bad_request", "text and formatting must be those of the passages")
        merged = _merge(runs) if merge else runs
        if len(merged) == 1:
            return check(doc, page, {k: v for k, v in body.items() if k != "runs"}, rotation)
        plain = {k: v for k, v in body.items() if k != "runs"}
        try:
            settings = check(doc, page, plain, rotation)
        except DocumentError as exc:
            # the letters of a passage are those its own font writes, checked above; every
            # other check of the whole text has passed when this one is raised
            if exc.code != "unsupported_chars":
                raise
            settings = check(doc, page, {**plain, "text": "x"}, rotation)
        settings["text"] = "".join(p["text"] for p in merged)
        settings["runs"] = merged
        return settings
    bold = richtext._check_bool(body.get("bold"), "bold")
    italic = richtext._check_bool(body.get("italic"), "italic")
    underline = richtext._check_bool(body.get("underline"), "underline")
    strike = richtext._check_bool(body.get("strike"), "strike")
    highlight = richtext.check_highlight(body.get("highlight"))
    align = richtext._check_align(body.get("align"))
    line_height = richtext._check_line_height(body.get("line_height"))
    args = overlay.check_text(doc, page, body.get("x"), body.get("y"), body.get("text"),
                              body.get("font"), body.get("size"), body.get("color"))
    settings = {"text": args["text"], "font": args["font"], "size": args["size"],
                "color": body["color"].lower(), "bold": bold, "italic": italic,
                "underline": underline, "strike": strike, "highlight": highlight, "align": align,
                "line_height": 1.0 if line_height is None else line_height,
                "x": args["x"], "y": args["y"]}
    if formatted(settings):
        if len(settings["text"]) > richtext.MAX_TEXT:
            raise richtext._refuse("richtext_text_too_long",
                                   f"text longer than {richtext.MAX_TEXT} characters",
                                   max_length=richtext.MAX_TEXT)
        settings["text"] = richtext._check_text(settings["text"])
    page_rotation = doc[args["page"]].rotation
    if rotation is None:
        rotation = page_rotation
    if isinstance(rotation, bool) or rotation not in (0, 90, 180, 270):
        raise DocumentError("invalid_input", "rotation must be 0, 90, 180 or 270")
    settings["rotation"] = rotation
    settings["font_name"] = overlay.font_by_id(settings["font"])["name"]
    return settings


def formatted(s: dict) -> bool:
    """True when the text needs the writer of step 07 (as RichTextBar.formatted of the page)."""
    return bool(s["bold"] or s["italic"] or s["underline"] or s.get("strike") or s.get("highlight")
                or s["align"] != "gauche"
                or abs(s["line_height"] - 1.0) > 1e-9 or "runs" in s)


def _read_key(doc: pymupdf.Document, page_no: int, xref: int) -> tuple[dict | None, str | None, str]:
    """The settings of the key of ``xref`` (checked), the name of a missing font, and why not.

    Never raises: anything wrong gives (None, None, reason)."""
    try:
        kind, raw = doc.xref_get_key(xref, KEY)
        if kind != "string":
            return None, None, "no_key"
        if len(raw) > MAX_KEY:
            return None, None, "key_too_long"
        data = json.loads(raw)
        if not isinstance(data, dict) or type(data.get("v")) is not int:
            return None, None, "key_fields"
        if data["v"] == VERSION_RUNS:
            fields = _FIELDS | {"runs"}
        elif data["v"] == VERSION:
            fields = _FIELDS
        else:
            return None, None, "key_version"
        if not fields <= set(data) <= fields | _STYLES or not _serving(data):
            return None, None, "key_fields"
        if not isinstance(data["id"], str) or not _ID.match(data["id"]):
            return None, None, "key_id"
        if not isinstance(data["font_name"], str) or len(data["font_name"]) > 300:
            return None, None, "key_font_name"
        if data["v"] == VERSION_RUNS:
            return _read_runs(doc, page_no, data)
        body = dict(data)
        missing = None
        try:
            overlay.font_by_id(body["font"])
        except DocumentError:
            missing, body["font"] = data["font_name"], DEFAULT_FONT
        try:
            settings = check(doc, page_no, body, rotation=data["rotation"])
        except DocumentError as exc:
            if missing is None or exc.code != "unsupported_chars":
                return None, None, "key_" + exc.code
            # the default font proposed instead of a missing one may lack a letter: the
            # case says so when it is validated
            body["text"] = "?"
            settings = check(doc, page_no, body, rotation=data["rotation"])
            settings["text"] = data["text"] if isinstance(data["text"], str) else ""
        if not _key_rect(doc, page_no, data, settings):
            return None, None, "key_rect"
        if missing is not None:
            settings["font_name"] = data["font_name"]
        return settings, missing, ""
    except Exception:  # a forged key never makes a reader fail
        return None, None, "key_unreadable"


def _read_runs(doc: pymupdf.Document, page_no: int, data: dict) -> tuple[dict | None, str | None, str]:
    """The settings of a key of version 2 (step 27), checked as the creation; never raises.

    A ``win:`` font no longer on this PC is replaced in its passage by the default font,
    and named, as in version 1."""
    try:
        runs = data["runs"]
        if not isinstance(runs, list) or not all(isinstance(p, dict) and _RUN_FIELDS <= set(p) <= _RUN_FIELDS | _STYLES
                                                 for p in runs):
            return None, None, "key_runs"
        if not all(isinstance(p["font_name"], str) and len(p["font_name"]) > 0 and len(p["font_name"]) <= 300
                   for p in runs):
            return None, None, "key_font_name"
        body = {**data, "runs": [dict(p) for p in runs]}
        missing, lenient = None, set()
        for i, p in enumerate(body["runs"]):
            if not isinstance(p["font"], str) or not p["font"].startswith("win:"):
                continue  # a font of the document or an unknown id: refused by the check
            try:
                overlay.font_by_id(p["font"])
            except DocumentError:
                if i == 0 and data["font"] == p["font"]:
                    body["font"] = DEFAULT_FONT
                missing = missing or p["font_name"]
                p["font"] = DEFAULT_FONT
                lenient.add(i)
        try:
            settings = check(doc, page_no, body, rotation=data["rotation"], lenient=frozenset(lenient),
                             exact=True, merge=False)
        except DocumentError as exc:
            return None, None, "key_" + exc.code
        # the creation writes merged passages, two at least: anything else was not written by it.
        # Checked on the passages as the key holds them, their missing fonts not yet replaced
        read = [{**p, "font": runs[i]["font"]} for i, p in enumerate(settings.get("runs", []))]
        if len(read) != len(runs) or len(_merge(read)) != len(runs):
            return None, None, "key_runs"
        if not _key_rect(doc, page_no, data, settings):
            return None, None, "key_rect"
        for i in lenient:
            settings["runs"][i]["font_name"] = runs[i]["font_name"]
        if 0 in lenient:
            settings["font_name"] = runs[0]["font_name"]
        return settings, missing, ""
    except Exception:  # a forged key never makes a reader fail
        return None, None, "key_unreadable"


def _blank_step(data: dict, settings: dict) -> float:
    """The step of a blank line, in sizes, of the writer that drew the text (B12).

    A text of one formatting is written by ``Page.insert_text`` (step 03), whose line is
    ``ascender - descender`` of its font (1.2 when that is not above 1): read from the list of
    fonts, scanned once per process, so no font file is opened here. The writer of step 07
    steps by the line height; a font missing from this PC keeps the step of before (1.5)."""
    if formatted(settings):
        return max(1.5, settings["line_height"])
    try:
        font = overlay.font_by_id(data["font"])
        span = float(font["ascender"]) - float(font["descender"])
    except Exception:  # a font no longer listed, or metrics unreadable
        return 1.5
    if not math.isfinite(span):
        return 1.5
    return span if span > 1 else 1.2


def _key_rect(doc: pymupdf.Document, page_no: int, data: dict, settings: dict) -> bool:
    """Check the rectangle of a key and set it, with the id, on ``settings``."""
    rect = data["rect"]
    if (not isinstance(rect, list) or len(rect) != 4
            or not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
                       for v in rect)):
        return False
    r = pymupdf.Rect(rect)
    area = overlay._unrotated_rect(doc[page_no])
    # the anchor (top left corner of the block) lies within a line height of the drawing, plus
    # one line per blank line the text starts with, which draws nothing (B08: a text the
    # creation accepts, a line break first, stays editable)
    size = max([settings["size"]] + [p["size"] for p in settings.get("runs", [])])
    text = settings["text"] if isinstance(settings.get("text"), str) else ""
    blank = text[:len(text) - len(text.lstrip())].count("\n")
    m = size * max(1.0, settings["line_height"]) + 2 + blank * size * _blank_step(data, settings)
    if r.is_empty or not r.intersects(area) or not (r.x0 - m <= settings["x"] <= r.x1 + m
                                                     and r.y0 - m <= settings["y"] <= r.y1 + m):
        return False
    settings["rect"] = [r.x0, r.y0, r.x1, r.y1]
    settings["id"] = data["id"]
    return True


# ---- content streams ------------------------------------------------------------------

_WS = b" \t\r\n\f\x00"
_DELIM = b"()<>[]{}/%"


def _do_calls(data: bytes) -> list[tuple[bytes, int, int]]:
    """Every ``/Name Do`` of a content stream: (name, start, end) of the two tokens.

    Strings, comments and the data of inline images are skipped, so a ``Do`` inside them
    is never taken for a call."""
    out = []
    i, n = 0, len(data)
    prev = None  # (token, start)
    while i < n:
        c = data[i]
        if c in _WS:
            i += 1
            continue
        start = i
        if c == 0x25:  # % comment
            while i < n and data[i] not in b"\r\n":
                i += 1
            continue
        if c == 0x28:  # ( string
            depth, i = 1, i + 1
            while i < n and depth:
                if data[i] == 0x5C:
                    i += 2
                    continue
                if data[i] == 0x28:
                    depth += 1
                elif data[i] == 0x29:
                    depth -= 1
                i += 1
            prev = (b"()", start)
            continue
        if c == 0x3C:  # < hex string or <<
            if i + 1 < n and data[i + 1] == 0x3C:
                i += 2
                prev = (b"<<", start)
                continue
            j = data.find(b">", i)
            i = n if j < 0 else j + 1
            prev = (b"<>", start)
            continue
        if c in b">[]{}":
            i += 2 if data[i:i + 2] == b">>" else 1
            prev = (bytes([c]), start)
            continue
        i += 1
        while i < n and data[i] not in _WS and data[i] not in _DELIM:
            i += 1
        token = data[start:i]
        if token == b"Do" and prev is not None and prev[0].startswith(b"/"):
            out.append((prev[0][1:], prev[1], i))
        if token == b"ID":
            # inline image data up to a whitespace, EI and a whitespace (or the end)
            j = i + 1
            while True:
                k = data.find(b"EI", j)
                if k < 0:
                    i = n
                    break
                if data[k - 1] in _WS and (k + 2 >= n or data[k + 2] in _WS):
                    i = k + 2
                    break
                j = k + 1
        prev = (token, start)
    return out


_EMPTY_PAIR = re.compile(rb"(?<!\S)q\s+Q(?!\S)")


def _draws_nothing(data: bytes) -> bool:
    """True when a content stream holds only balanced ``q Q`` pairs and blanks."""
    previous = None
    while previous != data:
        previous, data = data, _EMPTY_PAIR.sub(b" ", data)
    return not data.strip()


def _streams(doc: pymupdf.Document, page: pymupdf.Page) -> list[tuple[int, bytes]]:
    return [(x, doc.xref_stream(x) or b"") for x in page.get_contents()]


def _calls(doc: pymupdf.Document, page: pymupdf.Page) -> dict[bytes, int]:
    counts: dict[bytes, int] = {}
    for _x, data in _streams(doc, page):
        for name, _s, _e in _do_calls(data):
            counts[name] = counts.get(name, 0) + 1
    return counts


# ---- listing ----------------------------------------------------------------------------

def _xobjects(doc: pymupdf.Document, page: pymupdf.Page) -> dict[str, int]:
    """Names of the XObjects of the page resources (not those nested in a form) -> xref."""
    out = {}
    for xref, name, referencer, _bbox in page.get_xobjects():
        if referencer == 0 and xref > 0:
            out[name] = xref
    return out


def _page_objects(doc: pymupdf.Document, page_no: int) -> list[dict]:
    page = doc[page_no]
    names = _xobjects(doc, page)
    marked = {n: x for n, x in names.items() if doc.xref_get_key(x, KEY)[0] != "null"}
    if not marked:
        return []
    calls = _calls(doc, page)
    found = []
    # one key is read and checked once however many names of the page draw it (B05): the
    # readings of one xref share its settings, all dropped below as same_id when two remain
    read: dict[int, tuple] = {}
    for name, xref in sorted(marked.items()):
        count = calls.get(name.encode("latin-1"), 0)
        if count == 0:
            continue  # not drawn on this page: nothing to show nor to edit
        if xref not in read:
            read[xref] = _read_key(doc, page_no, xref)
        settings, missing, reason = read[xref]
        if settings is not None and count != 1:
            settings, reason = None, "called_twice"
        found.append({"page": page_no, "name": name, "xref": xref, "settings": settings,
                      "missing_font": missing, "reason": reason})
    ids = Counter(o["settings"]["id"] for o in found if o["settings"])
    for o in found:
        if o["settings"] and ids[o["settings"]["id"]] > 1:
            o["settings"], o["reason"] = None, "same_id"
    return found


def _public(o: dict) -> dict:
    s = o["settings"]
    if s is None:
        return {"page": o["page"], "id": None, "editable": False, "reason": o["reason"]}
    return {"page": o["page"], "id": s["id"], "editable": True, "rect": s["rect"],
            "missing_font": o["missing_font"],
            "settings": {**{k: s[k] for k in ("text", "font", "font_name", "size", "color", "bold", "italic",
                                              "underline", "align", "line_height", "x", "y", "rotation")},
                         **_styles(s), "runs": [dict(p) for p in _runs_of(s)]}}


def _runs_of(s: dict) -> list:
    """The passages of the settings ``s``: theirs, or one passage of the top fields (version 1);
    ``strike`` and ``highlight`` only when they serve (step 45)."""
    keys = ("text", "font", "font_name", "size", "color", "bold", "italic", "underline")
    return [{**{k: p[k] for k in keys}, **_styles(p)} for p in (s["runs"] if "runs" in s else [s])]


def objects(doc: pymupdf.Document, page: Any = None) -> list[dict]:
    """The texts of the editor of one page (or of the document), editable or not."""
    if page is None:
        pages = range(doc.page_count)
    else:
        pages = [overlay._page_no(doc, page)]
    out = []
    for p in pages:
        try:
            out.extend(_public(o) for o in _page_objects(doc, p))
        except Exception:  # a broken page never makes the list fail
            continue
    return out


def list_objects(page: Any = None) -> dict:
    with document.locked() as doc:
        return {"objects": objects(doc, page), "revision": document.info()["revision"]}


EDITOR_TEXT = "textlayer_editor_text"


def refuse_editor_text(page: Any, revision: Any, zones) -> None:
    """Refuse (409, ``EDITOR_TEXT``) a write of another tool whose zone touches a text of the editor.

    A text of the editor is retouched with the tool « Texte » only (recette 19, point 14):
    « Corriger le texte » (step 04), the edit of a line or a paragraph (step 07) and the
    correction of a scan word (step 05) erase their zone by a redaction, which would cut
    the drawing of the XObject and leave its key telling another text. The routes of those
    tools call this before their engine, whatever the page knew.

    ``zones(doc, page_no)`` gives the rectangles of the unrotated page the write would
    erase or replace, read as the engine of the tool reads them. When they cannot be read
    (a refused input, no word there) or the revision is not the current one, nothing is
    decided here: the engine of the tool refuses by its own code, under the same lock."""
    with document.locked() as doc:
        if revision != document.info()["revision"]:
            return
        if isinstance(page, bool) or not isinstance(page, int) or not 0 <= page < doc.page_count:
            return
        texts = [pymupdf.Rect(o["settings"]["rect"]) for o in _page_objects(doc, page) if o["settings"]]
        if not texts:
            return
        try:
            rects = [pymupdf.Rect(r) for r in zones(doc, page)]
        except DocumentError:
            return
        if any(r.intersects(t) for r in rects for t in texts):
            raise _refuse(EDITOR_TEXT, "a text of the editor is retouched with the tool Texte only",
                          status=409)


def _find(doc: pymupdf.Document, page: Any, ident: Any) -> dict:
    page_no = overlay._page_no(doc, page)
    if not isinstance(ident, str) or not _ID.match(ident):
        raise _refuse("textlayer_unknown", "unknown text", status=404)
    for o in _page_objects(doc, page_no):
        if o["settings"] and o["settings"]["id"] == ident:
            return o
    raise _refuse("textlayer_unknown", f"no editable text {ident} on page {page_no}", status=404)


# ---- drawing --------------------------------------------------------------------------

def _raw_box(doc: pymupdf.Document, xref: int, key: str) -> str | None:
    """The array of ``key`` of the page ``xref`` in PDF space, inherited from the tree if need be."""
    for _ in range(64):
        kind, value = doc.xref_get_key(xref, key)
        if kind == "array":
            return value
        if kind == "xref":
            return doc.xref_object(int(value.split()[0]), compressed=True)
        kind, value = doc.xref_get_key(xref, "Parent")
        if kind != "xref":
            return None
        xref = int(value.split()[0])
    return None


def _blank(doc: pymupdf.Document, page_no: int, rotation: int) -> pymupdf.Document:
    """A one page document of the geometry of the page (MediaBox, CropBox), turned by ``rotation``."""
    page = doc[page_no]
    media = _raw_box(doc, page.xref, "MediaBox") or "[0 0 612 792]"
    crop = _raw_box(doc, page.xref, "CropBox") or media
    tmp = pymupdf.open()
    tp = tmp.new_page()
    tmp.xref_set_key(tp.xref, "MediaBox", media)
    tmp.xref_set_key(tp.xref, "CropBox", crop)
    tmp[0].set_rotation(rotation)
    return tmp


def _rich(tmp: pymupdf.Document, s: dict) -> list:
    """The writing of ``richtext.insert`` (step 07) on the temporary page; returns its plans."""
    page = tmp[0]
    analysis = richtext._analysis(page)
    if "runs" in s:  # several passages (step 27), each of its own formatting
        passages = [{k: p[k] for k in ("text", "font", "size", "bold", "italic", "underline", "color", "strike",
                                       "highlight")}
                    for p in s["runs"]]
        plans = richtext._plans(page, analysis, passages)
    else:
        passages = [{"text": s["text"], "font": s["font"], "size": s["size"], "bold": s["bold"],
                     "italic": s["italic"], "underline": s["underline"], "color": s["color"],
                     "strike": s["strike"], "highlight": s["highlight"]}]
        plans = [richtext._plan(page, analysis, s["font"], s["bold"], s["italic"], s["text"])]
    richtext._settle_spaces(plans, tmp)
    derot = textedit.page_space(page).derotation
    dv = pymupdf.Point(1, 0) * derot - pymupdf.Point(0, 0) * derot
    d = (round(dv.x, 6), round(dv.y, 6))
    a0 = textedit._along(d, s["x"], s["y"])
    top = textedit._across(d, s["x"], s["y"])
    lines = richtext._break(richtext._words(passages, plans, 1.0), 1e9)
    width = max(sum(w.width() for w in ws) + sum(w.space_after for w in ws[:-1]) for ws, _l in lines)
    ascender = plans[0].font.ascender if plans[0].font is not None else 0.9
    layout = richtext._layout(passages, plans, 1.0, width, top, ascender, 0.25, s["line_height"] or 1.2)
    placed = richtext._placed(layout, a0, width, s["align"])
    new_text = richtext._read_text(placed)
    objects_before = textedit._page_objects(page)
    letters = richtext._letters(d, placed)
    clip = None
    for _c, r in letters:
        clip = r if clip is None else clip | r
    richtext._highlights(page, d, placed)  # step 45: under the letters, drawn before them
    before = textedit._render(page, clip) if clip is not None else None
    resources: dict = {}
    for base, runs in placed:
        richtext._write_line(page, d, base, runs, resources)
    richtext._underlines(page, d, placed)
    richtext._strikes(page, d, placed)
    richtext._check_written(page, objects_before, [], new_text, letters, before, clip)
    return plans


OFF_PAGE = "textlayer_off_page"
# Step 28: the ink of a letter may pass the edge of its advance by a fraction of a point (a bold
# « a » laid at x = 0 inks from -0.16): within this margin a letter is still on the page.
OFF_PAGE_MARGIN = 1.0


def _off_page() -> DocumentError:
    return _refuse(OFF_PAGE, "some letters of the text would be written outside the page")


def draw(doc: pymupdf.Document, page_no: int, s: dict) -> tuple[pymupdf.Document, list, list]:
    """The temporary page that holds the drawing of ``s``, its rectangle, and the substitutions.

    Step 28: one rule for every text of the tool Texte, plain or formatted, of one passage or
    several, added, edited or moved, on a page upright or turned: the ink drawn on the temporary
    page (every letter and underline, the rectangle kept in the key) must lie inside the visible
    area of the page (its CropBox, turned with the page), within ``OFF_PAGE_MARGIN``; else the
    text is refused by ``textlayer_off_page`` before anything is written. A letter the writer
    does not draw because it falls off the page (a line of a plain text below the bottom, a text
    of step 07 that cannot be read back, ``richtext._OffPage``) gets the same code."""
    tmp = _blank(doc, page_no, s["rotation"])
    substitutions: list = []
    try:
        try:
            if formatted(s):
                substitutions = richtext._substitutions(_rich(tmp, s))
            else:
                rgb = tuple(int(s["color"][i:i + 2], 16) / 255 for i in (1, 3, 5))
                overlay.insert_text(tmp, 0, s["x"], s["y"], s["text"], s["font"], s["size"], rgb)
                # the writer of step 03 silently drops the lines that start below the page:
                # a letter left out is a letter that would be written off the page
                drawn = sum(1 for span in tmp[0].get_texttrace() for c in span["chars"]
                            if not chr(c[0]).isspace())
                if drawn < sum(1 for c in s["text"] if not c.isspace()):
                    raise _off_page()
        except richtext._OffPage:
            raise _off_page() from None
        rect = pymupdf.Rect()
        for _kind, box in tmp[0].get_bboxlog():
            r = pymupdf.Rect(box)
            if r.is_valid and not r.is_empty:
                rect |= r
        if rect.is_empty:
            raise _refuse("empty_text", "the text draws nothing")
        m = OFF_PAGE_MARGIN
        if not (textedit.page_space(tmp[0]).rect + (-m, -m, m, m)).contains(rect):
            raise _off_page()
        tmp[0].set_rotation(0)
    except Exception:
        tmp.close()
        raise
    return tmp, [rect.x0, rect.y0, rect.x1, rect.y1], substitutions


def _drawn(doc: pymupdf.Document, page_no: int, s: dict, name: str, label: str):
    """``draw``, any failure of the writers that is not a coded refusal turned into the refusal
    ``operation_failed`` that ``document.apply`` gives (step 28: never a raw 500), nothing written."""
    try:
        return draw(doc, page_no, s)
    except DocumentError:
        raise
    except Exception as exc:
        raise document.OperationFailed(name, exc, label) from exc


def _attach(doc: pymupdf.Document, page_no: int, tmp: pymupdf.Document, s: dict, rect: list) -> str:
    """Show the temporary page on the page as an XObject of its own, marked by ``KEY``."""
    page = doc[page_no]
    structure.own_page_objects(page)
    before = set(_xobjects(doc, page))
    contents = set(page.get_contents())
    page.show_pdf_page(overlay._unrotated_rect(page), tmp, 0)
    page = doc[page_no]
    added = {n: x for n, x in _xobjects(doc, page).items() if n not in before}
    if len(added) != 1:
        raise RuntimeError(f"show_pdf_page added {len(added)} XObjects")
    (name, xref), = added.items()
    media = _raw_box(doc, page.xref, "MediaBox") or "[0 0 612 792]"
    # the drawing of the temporary page in the default space of the page, as written directly
    doc.xref_set_key(xref, "Matrix", "[1 0 0 1 0 0]")
    doc.xref_set_key(xref, "BBox", media)
    # Only the new stream that calls the XObject is rewritten. On a page whose content is not
    # wrapped (a web page printed by Chrome), show_pdf_page also adds a stream "q" before the
    # old content and a stream "Q" after it: they stay as they are, or the text would be drawn
    # three times and read as called twice (not editable, no blue frame).
    key = name.encode("latin-1")
    for x in page.get_contents():
        if x not in contents and any(n == key for n, _s, _e in _do_calls(doc.xref_stream(x) or b"")):
            doc.update_stream(x, f" q /{name} Do Q ".encode("latin-1"))
    data = {"v": VERSION, "id": secrets.token_hex(16), "text": s["text"], "font": s["font"],
            "font_name": s["font_name"], "size": s["size"], "color": s["color"], "bold": s["bold"],
            "italic": s["italic"], "underline": s["underline"], "align": s["align"],
            "line_height": s["line_height"], "x": s["x"], "y": s["y"], "rotation": s["rotation"],
            "rect": [round(v, 3) for v in rect], **_styles(s)}
    if "runs" in s:
        data["v"] = VERSION_RUNS
        data["runs"] = [{**{k: p[k] for k in ("text", "font", "font_name", "size", "color", "bold", "italic",
                                              "underline")}, **_styles(p)} for p in s["runs"]]
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    if len(raw) > MAX_KEY:
        raise _refuse("text_too_long", "the settings of the text are too long")
    doc.xref_set_key(xref, KEY, pymupdf.get_pdf_str(raw))
    return data["id"]


def _shared(doc: pymupdf.Document, page: pymupdf.Page, xref: int) -> bool:
    """True when another page uses the object ``xref`` as its resources or its XObject dictionary."""
    for other in doc:
        if other.xref == page.xref:
            continue
        for key in ("Resources", "Resources/XObject"):
            kind, value = doc.xref_get_key(other.xref, key)
            if kind == "xref" and int(value.split()[0]) == xref:
                return True
    return False


def _detach(doc: pymupdf.Document, o: dict) -> None:
    """Remove the call of the XObject ``o`` from its page, and its entry of the page resources."""
    page = doc[o["page"]]
    name = o["name"].encode("latin-1")
    removed = 0
    emptied = set()
    for xref, data in _streams(doc, page):
        spans = [(s, e) for n, s, e in _do_calls(data) if n == name]
        if not spans:
            continue
        out, last = [], 0
        for s, e in spans:
            out += [data[last:s], b" "]
            last = e
        out.append(data[last:])
        rest = b"".join(out)
        doc.update_stream(xref, rest)
        removed += len(spans)
        if _draws_nothing(rest):
            emptied.add(xref)
    if removed != 1:
        raise RuntimeError(f"{removed} calls of {o['name']} removed")
    if emptied:
        # The stream that held the call alone draws nothing now (`` q  Q ``): out of the
        # page (step 20, B14), in a direct array of its own, so a /Contents array shared
        # with another page is never changed; the save drops the unreferenced object.
        kept = [x for x in page.get_contents() if x not in emptied]
        doc.xref_set_key(page.xref, "Contents", "[" + " ".join(f"{x} 0 R" for x in kept) + "]")
    kind, value = doc.xref_get_key(page.xref, "Resources")
    if kind == "dict":
        owner, prefix = page.xref, "Resources/"
    elif kind == "xref":
        owner, prefix = int(value.split()[0]), ""
        if _shared(doc, page, owner):
            return
    else:
        return
    xkind, xvalue = doc.xref_get_key(owner, prefix + "XObject")
    if xkind == "xref":
        target = int(xvalue.split()[0])
        if not _shared(doc, page, target):
            doc.xref_set_key(target, o["name"], "null")
    elif xkind == "dict":
        doc.xref_set_key(owner, prefix + "XObject/" + o["name"], "null")


# ---- operations ---------------------------------------------------------------------------

def _result(ident: str, substitutions: list) -> dict:
    return {"info": document.info(), "id": ident, "substitutions": substitutions}


def add(body: Any) -> dict:
    """Create a text of the editor (« Ajout de texte »).

    Optional ``rotation`` (0, 90, 180 or 270): the rotation of the page the text is laid for,
    by default the rotation of the page now. A case of « Texte » opened before its page was
    turned is shown turned with the page (step 21): its text is written as the case shows it."""
    if not isinstance(body, dict):
        raise DocumentError("invalid_input", "the body must be a JSON object")
    with document.locked() as doc:
        s = check(doc, body.get("page"), body, rotation=body.get("rotation"))
        page_no = body["page"]
        tmp, rect, subs = _drawn(doc, page_no, s, "textlayer_add", LABEL_ADD)
        made = {}
        try:
            def run(d):
                made["id"] = _attach(d, page_no, tmp, s, rect)
            document.apply("textlayer_add", run, label=LABEL_ADD, pages=document.own_pages(doc, [page_no]))
        finally:
            tmp.close()
        return _result(made["id"], subs)


def _replace(body: Any, settings_of, name: str, label: str) -> dict:
    if not isinstance(body, dict):
        raise DocumentError("invalid_input", "the body must be a JSON object")
    with document.locked() as doc:
        o = _find(doc, body.get("page"), body.get("id"))
        old = o["settings"]
        s = check(doc, o["page"], settings_of(old), rotation=old["rotation"])
        tmp, rect, subs = _drawn(doc, o["page"], s, name, label)
        made = {}
        try:
            def run(d):
                _detach(d, o)
                made["id"] = _attach(d, o["page"], tmp, s, rect)
            document.apply(name, run, label=label, pages=document.own_pages(doc, [o["page"]]))
        finally:
            tmp.close()
        return _result(made["id"], subs)


_EDITABLE = ("text", "font", "size", "color", "bold", "italic", "underline", "strike", "highlight", "align",
             "line_height", "x", "y")


_CHARACTERS = ("text", "font", "size", "color", "bold", "italic", "underline", "strike", "highlight")


def edit(body: Any) -> dict:
    """Replace a text by its new content and settings (« Modification du texte »).

    With ``runs``, the passages of the body; without, the passages of the old text are kept
    when the body changes neither its text nor any setting of its characters (an alignment
    or a line height alone), else the text gets one formatting, as before step 27."""
    def settings_of(old):
        new = {k: (body.get(k) if k in body else old[k]) for k in _EDITABLE}
        if "runs" in body:
            new["runs"] = body["runs"]
        elif "runs" in old and not any(k in body for k in _CHARACTERS):
            new["runs"] = old["runs"]
        return new
    return _replace(body, settings_of, "textlayer_edit", LABEL_EDIT)


def move(body: Any) -> dict:
    """Move a text to (x, y), its top left corner (« Déplacement du texte »), its passages kept."""
    def settings_of(old):
        new = {**{k: old[k] for k in _EDITABLE}, "x": body.get("x"), "y": body.get("y")}
        if "runs" in old:
            new["runs"] = old["runs"]
        return new
    return _replace(body, settings_of, "textlayer_move", LABEL_MOVE)


def delete(body: Any) -> dict:
    """Remove a text from its page, drawing and key (« Suppression du texte »)."""
    if not isinstance(body, dict):
        raise DocumentError("invalid_input", "the body must be a JSON object")
    with document.locked() as doc:
        o = _find(doc, body.get("page"), body.get("id"))
        document.apply("textlayer_delete", lambda d: _detach(d, o), label=LABEL_DELETE,
                       pages=document.own_pages(doc, [o["page"]]))
        return {"info": document.info()}


def hidden_image(body: Any) -> dict:
    """The image of the place of a text with that text left out, read only (the case covers it).

    The page is copied into a document of its own and the text removed there: the open
    document and its history are never touched."""
    if not isinstance(body, dict):
        raise DocumentError("invalid_input", "the body must be a JSON object")
    zoom = overlay._number(body.get("zoom"), "zoom")
    zoom = min(max(zoom, document.THUMB_MIN_ZOOM), document.MAX_ZOOM)
    with document.locked() as doc:
        o = _find(doc, body.get("page"), body.get("id"))
        page = doc[o["page"]]
        shown = pymupdf.Rect(o["settings"]["rect"]) * page.rotation_matrix
        shown.normalize()
        clip = (shown + (-3, -3, 3, 3)) & page.rect
        if clip.is_empty:
            raise _refuse("textlayer_unknown", "the text is outside the page", status=404)
        # never insert_pdf from the open document: it deletes /Popup and /P of the annotations
        # of the page it copies, outside the history (B16); the copy comes from the copy of
        # the document that the selection keeps per revision (imported here: it imports us)
        from app.engine import selection
        copy = pymupdf.open("pdf", selection._one_page(doc, o["page"]))
        try:
            mine = next(c for c in _page_objects(copy, 0)
                        if c["settings"] and c["settings"]["id"] == o["settings"]["id"])
            _detach(copy, mine)
            pix = copy[0].get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=clip, alpha=False)
            png = pix.tobytes("png")
        finally:
            copy.close()
    return {"png": "data:image/png;base64," + base64.b64encode(png).decode("ascii"),
            "rect": [clip.x0, clip.y0, clip.x1, clip.y1]}
