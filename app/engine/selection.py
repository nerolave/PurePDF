"""Step 33: what the tool « Sélectionner » reads of a page, without ever changing the PDF.

* ``layer(page, revision)``: the words of the page, each placed on the displayed page
  (rotation of the page included, in points): the text layer of the page. The words come
  from ``page.get_text("rawdict")`` without ``TEXT_PRESERVE_LIGATURES`` (a ligature is
  given in letters), so they hold the text of every font, the texts of « Texte » (form
  XObjects of step 19), the values of the form fields and the texts of the visible
  annotations (MuPDF puts their appearance in the text of the page), and the invisible
  layer of an OCR (step 05). The images of the page are listed with them.
* ``tables(page, revision)``: the tables of the page by ``page.find_tables``: first by their
  lines, then, when none has lines, by the layout analyser (tables without lines).
* ``image(page, index, revision)``: an image of the page at its own resolution, as PNG
  (alpha of its mask kept, CMYK and other colour spaces turned into RGB, a stencil painted
  in the fill colour of the page on transparency), or its JPEG data
  as they are when the file asks for the original format; an image whose data cannot be
  read is rendered at 300 dpi in its frame.
* ``table_csv``, ``document_text``, ``save_image``, ``save_table``.
* ``scans`` and ``read_scan`` (recette 6 bis): a scanned page without text is read by the OCR of
  step 05 (Tesseract, fra+eng) in a child process, its words kept in memory for the selection
  only: a one-page copy of the page with the invisible layer of the OCR, kept while the image of
  its page does not change (step 41: an operation on another page reads nothing again).
  Nothing is written in the open document (not modified, its history unchanged). The lines of
  the scan are found in its pixels and taken out before the OCR, so that the words of a table
  with lines are read too; the cells of that table are the boxes of its lines.

The permissions of a document (copy forbidden) are not asked: the human decided on
2026-11-25 that a document that forbids copying still copies (recette 33, point 7 bis).
Every call that names a revision refuses another one (409 ``stale_revision``).

No function here writes in the open document (B16): a page copied for a child process
(``_one_page``) comes from a copy of the document, never from it, since ``insert_pdf`` changes
its source; every other call on the open document only reads it.
"""

from __future__ import annotations

import atexit
import functools
import hashlib
import itertools
import math
import os
import re
import sys
import threading
import weakref
from typing import Any

import pymupdf

from app.engine import document, ocr, pages, textlayer
from app.engine.document import DocumentError

# no TEXT_PRESERVE_LIGATURES: « ﬁ » comes as « f » and « i »; a character without Unicode is
# given by its code rather than U+FFFD (rendered at best, recette point 6), a code that UTF-8
# cannot write made U+FFFD by _writable
FLAGS = (pymupdf.TEXT_PRESERVE_WHITESPACE | pymupdf.TEXT_MEDIABOX_CLIP
         | pymupdf.TEXT_CID_FOR_UNKNOWN_UNICODE)
RENDER_DPI = 300
JPEG_EXTENSIONS = (".jpg", ".jpeg")

_tables_cache: dict[tuple[int, int], list] = {}
# (image key, rank) -> a read of a scanned page (step 41): {"doc": one-page copy with the words of
# the OCR, "tables": tables of its lines, "words", "grids": what the OCR gave, "full": key of the
# page the copy was made of, "used": when it last served}. The image key tells the image the OCR
# reads (``_page_keys``), the rank tells the page among those of the same image, so that a read
# follows its page through a deletion, a move, an insertion, a save, an undo, and is never served
# for another image.
_reads: dict[tuple[str, int], dict] = {}
KEPT_APART = 40  # reads kept beyond those of the pages of the current state, the oldest dropped
_owner: Any = None  # weak reference to the document state the reads belong to
_keys: dict = {"revision": None, "pages": {}, "memo": {}}  # the keys of the current revision
_used = itertools.count(1)
_unique = itertools.count(1)
_REF = re.compile(r"(\d+)\s+(\d+)\s+R\b")
# the keys that point back to the page or to the tree of the fields: never followed
_BACK = re.compile(r"/(?:P|Parent)\s+\d+\s+\d+\s+R\b")


def _r(value: float) -> float:
    return round(float(value), 2)


def _writable(value: Any) -> Any:
    """Every string in value made Unicode that UTF-8 can write: a character without Unicode
    comes as its code (TEXT_CID_FOR_UNKNOWN_UNICODE), a lone surrogate when its code lies in
    U+D800 to U+DFFF, which neither JSON nor the clipboard accept. A pair of surrogates is joined
    into its character, a lone one becomes U+FFFD (recette 33, point 6, B04)."""
    if isinstance(value, str):
        try:
            value.encode("utf-8")
            return value
        except UnicodeEncodeError:
            return value.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
    if isinstance(value, dict):
        return {k: _writable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_writable(v) for v in value]
    return value


def _utf8_out(fn):
    """The one exit of the strings of the engine: what a public function gives is passed through
    _writable (layer, text of the document, tables and so their CSV and HTML, proposed names)."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        return _writable(fn(*args, **kwargs))
    return wrapper


def _page(doc: pymupdf.Document, page_no: Any, revision: Any) -> pymupdf.Page:
    if revision is not None and revision != document._s.revision:
        raise DocumentError("stale_revision", f"revision {revision} is not the current one", status=409)
    if isinstance(page_no, bool) or not isinstance(page_no, int):
        raise DocumentError("invalid_input", "page must be an integer")
    if not 0 <= page_no < doc.page_count:
        raise DocumentError("no_such_page", f"no page {page_no}", status=404)
    return doc[page_no]


def _shown_rect(rect, m: pymupdf.Matrix, bound: pymupdf.Rect | None = None) -> list[float]:
    r = pymupdf.Rect(rect) * m
    r.normalize()
    if bound is not None:
        r &= bound
    return [_r(r.x0), _r(r.y0), _r(r.x1), _r(r.y1)]


def _base_name() -> str:
    name = document._s.name or "document"
    stem, ext = os.path.splitext(os.path.basename(name))
    return stem if ext.lower() == ".pdf" and stem else os.path.basename(name)


# ---- the words ------------------------------------------------------------------------------

def _words_of_line(line: dict) -> list[list]:
    """The words of a line: lists of (char, span) cut at each blank."""
    words, current = [], []
    for span in line["spans"]:
        for char in span["chars"]:
            if char["c"].isspace() or char["c"] == "":
                if current:
                    words.append(current)
                    current = []
            else:
                current.append((char, span))
    if current:
        words.append(current)
    return words


def _place(word: list, d: tuple, m: pymupdf.Matrix) -> list[float]:
    """[x, y, w, h, angle] of a word on the displayed page: the top left corner of its box in its
    own direction, its width along the direction, its height, its angle in degrees."""
    first, span = word[0]
    last = word[-1][0]
    ox, oy = first["origin"]
    dx, dy = d

    def along(char, pick):
        x0, y0, x1, y1 = char["bbox"]
        return pick((cx - ox) * dx + (cy - oy) * dy for cx, cy in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)))

    start = min(0.0, along(first, min))
    end = max(start + 0.1, along(last, max))
    size = span["size"] or 1.0
    asc, desc = span.get("ascender", 0.8), span.get("descender", -0.2)
    if not (0.3 <= asc - desc <= 3):
        asc, desc = 0.8, -0.2
    up = (dy, -dx)  # the top of the letters, y going down
    x = ox + dx * start + up[0] * asc * size
    y = oy + dy * start + up[1] * asc * size
    p = pymupdf.Point(x, y) * m
    sd = pymupdf.Point(dx, dy) * pymupdf.Matrix(m.a, m.b, m.c, m.d, 0, 0)
    angle = math.degrees(math.atan2(sd.y, sd.x))
    return [_r(p.x), _r(p.y), _r(end - start), _r((asc - desc) * size), _r(angle)]


def _lines(page: pymupdf.Page) -> list[list[tuple]]:
    """The lines of the page, in the order of its content: each a list of (text, chars,
    direction) per word, chars being (char, span) pairs."""
    out = []
    for block in page.get_text("rawdict", flags=FLAGS)["blocks"]:
        for line in block.get("lines", []):
            words = _words_of_line(line)
            if words:
                out.append([("".join(c["c"] for c, _ in w), w, tuple(line["dir"])) for w in words])
    return out


def _text_of(lines: list) -> str:
    return "\n".join(" ".join(w[0] for w in line) for line in lines)


def _editor_rects(doc: pymupdf.Document, page_no: int) -> list:
    try:
        return [o["rect"] for o in textlayer.objects(doc, page_no) if o.get("editable")]
    except Exception:  # a list that cannot be read only loses the marks of the texts of « Texte »
        return []


def _jpeg(doc: pymupdf.Document, xref: int) -> bytes | None:
    """The data of a JPEG in RGB or grey without mask, saved as they are; None for any other."""
    if not xref:
        return None
    try:
        # the keys first: extract_image turns any other image into PNG, 80 ms for a scanned page
        value = doc.xref_get_key(xref, "Filter")[1]
        if value.strip("[] ") != "/DCTDecode" or doc.xref_get_key(xref, "SMask")[0] != "null":
            return None
        raw = doc.extract_image(xref)
    except Exception:
        return None
    if raw.get("ext") in ("jpeg", "jpg") and not raw.get("smask") and raw.get("colorspace") in (1, 3):
        return raw["image"]
    return None


def _images(doc: pymupdf.Document, page: pymupdf.Page, m: pymupdf.Matrix) -> list[dict]:
    shown = pymupdf.Rect(page.rect)
    out = []
    # the xrefs cost a digest of every image (16 ms for a scanned page): asked only when a JPEG
    # may keep its own format (.jpg); any other image is copied and saved as PNG
    jpeg = any("DCT" in (item[8] or "") for item in page.get_images(full=True))
    for info in page.get_image_info(xrefs=jpeg):
        box = _shown_rect(info["bbox"], m, shown)
        if box[2] - box[0] < 1 or box[3] - box[1] < 1:
            continue  # nothing of it is seen on the page
        xref = info.get("xref") or 0
        out.append({"index": len(out) + 1, "bbox": box, "xref": xref, "width": info.get("width"),
                    "height": info.get("height"), "ext": ".jpg" if _jpeg(doc, xref) else ".png"})
    return out


# revision -> a copy of the open document, the only source of the one-page copies (B16)
_sources: dict[int, pymupdf.Document] = {}


def _one_page(doc: pymupdf.Document, page_no: int) -> bytes:
    """A one-page PDF of the page ``page_no`` of the open document ``doc``, never touching it.

    ``insert_pdf`` writes in the document it copies from: the widgets and the annotations of the
    page lose their /P key there (B16, a file saved afterwards differed). So a page is never
    copied from the open document but from a copy of it, made once per revision by
    ``document.copy_of`` (the serialisation of the undo history, encryption and /ID kept)."""
    rev = document._s.revision
    source = _sources.get(rev)
    if source is None:
        for old in _sources.values():
            old.close()
        _sources.clear()
        source = _sources[rev] = document.copy_of(doc)
    one = pymupdf.open()
    try:
        one.insert_pdf(source, from_page=page_no, to_page=page_no)
        return one.tobytes()
    finally:
        one.close()


def _digest(doc: pymupdf.Document, xref: int, memo: dict, busy: set) -> str:
    """A digest of the object ``xref`` that does not depend on the numbers of the objects: each
    reference in it replaced by the digest of the object it names, its raw stream included, the
    keys that point back (/P, /Parent) left out."""
    if xref in memo:
        return memo[xref]
    if xref in busy or not 0 < xref < doc.xref_length():
        return "loop" if xref in busy else "none"
    busy.add(xref)
    try:
        text = _resolved(doc, doc.xref_object(xref, compressed=True), memo, busy)
        h = hashlib.blake2b(text.encode("utf-8", "backslashreplace"), digest_size=20)
        if doc.xref_is_stream(xref):
            h.update(doc.xref_stream_raw(xref) or b"")
        memo[xref] = h.hexdigest()
    finally:
        busy.discard(xref)
    return memo[xref]


def _resolved(doc: pymupdf.Document, text: str, memo: dict, busy: set | None = None) -> str:
    busy = set() if busy is None else busy
    return _REF.sub(lambda m: "<" + _digest(doc, int(m[1]), memo, busy) + ">", _BACK.sub("", text))


# the items a page inherits from the page tree (PDF 32000, 7.7.3.4): in the image key by their
# resolved value only, never by their written form
_INHERITABLE = ("Resources", "MediaBox", "CropBox", "Rotate")


def _page_keys(doc: pymupdf.Document, page_no: int) -> tuple[str, str]:
    """(image key, full key) of a page, without rendering it (step 41).

    The image key holds what the OCR reads, in a canonical form that depends on what the page
    draws, not on how it is written (B02, B03): the other keys of the page dictionary in sorted
    order (contents, /UserUnit, /Group..., followed to the bytes of their streams), and the
    inheritable items (_INHERITABLE) by their resolved value only, whether written on the page or
    on an ancestor: the resources of the page or of the first ancestor that holds them, the boxes
    and the rotation as MuPDF resolves them. /Parent and /Annots stay out. The full key adds the
    annotations and the fields, which the copy of the page carries in its text. A page whose keys
    cannot be read gets keys of its own, never met again: it is read again (a read too many rather
    than a read served for another image)."""
    try:
        page = doc[page_no]
        memo = _keys["memo"]
        x = page.xref
        names = doc.xref_get_keys(x)
        parts = [f"/{k} {_resolved(doc, doc.xref_get_key(x, k)[1], memo)}"
                 for k in sorted(names) if k not in ("Parent", "Annots") + _INHERITABLE]
        up = x
        for _ in range(64):
            kind, value = doc.xref_get_key(up, "Resources")
            if kind != "null":
                parts.append("/Resources " + _resolved(doc, value, memo))
                break
            kind, value = doc.xref_get_key(up, "Parent")
            if kind != "xref":
                break
            up = int(value.split()[0])
        parts.append(repr((tuple(page.mediabox), tuple(page.cropbox), page.rotation)))
        image = hashlib.blake2b("\n".join(parts).encode("utf-8", "backslashreplace"), digest_size=20).hexdigest()
        annots = _resolved(doc, doc.xref_get_key(x, "Annots")[1], memo) if "Annots" in names else ""
        full = hashlib.blake2b((image + annots).encode("utf-8", "backslashreplace"), digest_size=20).hexdigest()
        return image, full
    except Exception:
        own = f"unique-{next(_unique)}"
        return own, own


def _drop_all() -> None:
    for read in _reads.values():
        read["doc"].close()
    _reads.clear()
    for source in _sources.values():
        source.close()
    _sources.clear()
    _keys.update(revision=None, pages={}, memo={})


def _close_and_drop() -> None:
    """Hook of ``document.close`` (``document.on_close``, step 42), run in the same hold of
    the document lock, after the state is forgotten: the drop of every read. Closing the
    document, or opening another (``open_bytes`` calls ``close`` under the lock), frees the
    copies at that moment, not at the next call of the selection (B01). A read still at the
    OCR meanwhile is never kept: it finds another state (``read_scan``)."""
    global _owner
    try:
        _drop_all()
    finally:
        _owner = None


# every caller (open_bytes, vierge, window, the route) reaches it through ``document.close``
document.on_close(_close_and_drop)


def _refresh(doc: pymupdf.Document) -> None:
    """At a new revision: the keys computed again, the copy of the document of another revision
    closed, the reads beyond KEPT_APART that no page of the current state has dropped (the oldest
    first); at another document (``close`` makes a new state, ``open_bytes`` closes first): all."""
    global _owner
    if _owner is None or _owner() is not document._s:
        _drop_all()
        _owner = weakref.ref(document._s)
    rev = document._s.revision
    if _keys["revision"] == rev:
        return
    _keys.update(revision=rev, pages={}, memo={})
    for old in [r for r in _sources if r != rev]:
        _sources.pop(old).close()
    if _reads:
        current = {k[:2] for k in (_page_key(doc, n) for n in range(doc.page_count)) if k}
        apart = sorted((k for k in _reads if k not in current), key=lambda k: _reads[k]["used"])
        for k in apart[:max(0, len(apart) - KEPT_APART)]:
            _reads.pop(k)["doc"].close()


def _own_keys(doc: pymupdf.Document, page_no: int) -> tuple[str, str] | None:
    pages = _keys["pages"]
    if page_no not in pages:
        pages[page_no] = _page_keys(doc, page_no) if _is_scan(doc[page_no]) else None
    return pages[page_no]


def _page_key(doc: pymupdf.Document, page_no: int) -> tuple[str, int, str] | None:
    """(image key, rank, full key) of a scanned page of the current state, None for another page.
    The rank counts the pages before it of the same image: two pages of one image keep two reads."""
    _refresh(doc)
    own = _own_keys(doc, page_no)
    if own is None:
        return None
    rank = sum(1 for n in range(page_no) if (_own_keys(doc, n) or ("",))[0] == own[0])
    return own[0], rank, own[1]


def _page_rev(doc: pymupdf.Document, page_no: int) -> int | None:
    """The revision of the page ``page_no`` of the current state (step 42), None when unknown."""
    revs = document._s.page_revs
    return revs[page_no] if len(revs) == doc.page_count and 0 <= page_no < len(revs) else None


def _current_read(doc: pymupdf.Document, page_no: int) -> dict | None:
    """The read kept for the image of the page, its copy made again from the words kept (no OCR)
    when the annotations or the fields of the page changed since. A page whose rank has no read
    takes the read of its image made of this same page under another rank (step 65, 41 B03: a
    copy of the page inserted before it took its rank), told by the revision of the page
    (``document._s.page_revs``, step 42), which follows a page kept through an insertion; another
    page of the same image never read stays to read (step 41)."""
    key = _page_key(doc, page_no)
    if not key:
        return None
    read = _reads.get(key[:2])
    if read is None:
        rev = _page_rev(doc, page_no)
        twin = next((r for k, r in _reads.items()
                     if k[0] == key[0] and rev is not None and r.get("page_rev") == rev), None)
        if twin is None:
            return None
        read = _reads[key[:2]] = {"doc": None, "words": twin["words"], "grids": twin["grids"],
                                  "full": None, "page_rev": rev}
    if read["full"] != key[2]:
        one = pymupdf.open("pdf", _one_page(doc, page_no))  # never insert_pdf from the open document (B16)
        kept = ocr._write_layer(one[0], [(pymupdf.Rect(r), w) for r, w in read["words"]])
        if read["doc"] is not None:
            read["doc"].close()
        read.update(doc=one, full=key[2], tables=_grid_tables(read["grids"], [(tuple(r), w) for r, w in kept]))
        _tables_cache.pop((document._s.revision, page_no), None)
    read["used"] = next(_used)
    return read


def _text_page(doc: pymupdf.Document, page_no: int) -> pymupdf.Page:
    """The page whose text the selection reads: the copy read by the OCR for a scan, else the page."""
    read = _current_read(doc, page_no)
    return read["doc"][0] if read else doc[page_no]


def _scan_state(doc: pymupdf.Document, page_no: int) -> str | None:
    """"read" for a scan read by the OCR, "pending" for a scan still to read, else None."""
    if _current_read(doc, page_no) is not None:
        return "read"
    return "pending" if _page_key(doc, page_no) and ocr.status()["available"] else None


@_utf8_out
def layer(page_no: Any, revision: Any = None) -> dict:
    """The text layer and the images of one page, on the displayed page."""
    with document.reading(), document.locked() as doc:
        page = _page(doc, page_no, revision)
        m = page.rotation_matrix
        editor = _editor_rects(doc, page_no)
        scan = _scan_state(doc, page_no)
        words = []
        for n, line in enumerate(_lines(_text_page(doc, page_no))):
            for text, chars, d in line:
                item = _place(chars, d, m) + [text, n]
                cx = sum(c["origin"][0] for c, _ in chars) / len(chars)
                cy = sum((c["bbox"][1] + c["bbox"][3]) / 2 for c, _ in chars) / len(chars)
                if any(r[0] - 1 <= cx <= r[2] + 1 and r[1] - 1 <= cy <= r[3] + 1 for r in editor):
                    item.append(1)  # a text of « Texte »: its clicks stay those of step 19
                words.append(item)
        return {"revision": document._s.revision, "page": page_no,
                "width": _r(page.rect.width), "height": _r(page.rect.height),
                "name": _base_name(), "words": words, "images": _images(doc, page, m), "scan": scan}


@_utf8_out
def document_text(revision: Any = None) -> dict:
    """Every page in order, as the layer copies it, separated by an empty line."""
    with document.locked() as doc:
        if revision is not None and revision != document._s.revision:
            raise DocumentError("stale_revision", f"revision {revision} is not the current one", status=409)
        text = "\n\n".join(_text_of(_lines(_text_page(doc, n))) for n in range(doc.page_count))
        pending = [n for n in range(doc.page_count) if _scan_state(doc, n) == "pending"]
        return {"revision": document._s.revision, "text": text, "pending": pending}


# ---- the tables -----------------------------------------------------------------------------

def _grid(table) -> list[list]:
    """The rows of a table: per position a cell {text, cs, rs} or None where a merged cell lies.
    From the placements of PyMuPDF when they fill the grid exactly, else one cell per position."""
    rows, cols = table.row_count, table.col_count
    plain = table.extract()
    placements = getattr(table, "placements", None)
    if placements and len(placements) == rows:
        grid: list[list] = [[False] * cols for _ in range(rows)]
        ok = True
        for r, row in enumerate(placements):
            c = 0
            for cell in row:
                if cell is None:
                    continue
                while c < cols and grid[r][c] is not False:
                    c += 1
                cs, rs = max(1, cell.colspan), max(1, cell.rowspan)
                if c + cs > cols or r + rs > rows:
                    ok = False
                    break
                for rr in range(r, r + rs):
                    for cc in range(c, c + cs):
                        if grid[rr][cc] is not False:
                            ok = False
                        grid[rr][cc] = None
                grid[r][c] = {"text": (cell.text or "").strip(), "cs": cs, "rs": rs}
                c += cs
            if not ok:
                break
        if ok and all(v is not False for row in grid for v in row):
            return grid
    return [[None if v is None else {"text": (v or "").strip(), "cs": 1, "rs": 1} for v in row]
            for row in plain]


def _found_tables(page: pymupdf.Page) -> tuple[list, bool]:
    """The tables of the page, and whether they are drawn with lines."""
    found = page.find_tables(use_layout=False, refine=True).tables
    if found:
        return found, True
    # no table drawn with lines: the layout analyser finds those without lines
    return page.find_tables(refine=True).tables, False


def _tables_of(page: pymupdf.Page) -> list[dict]:
    """The tables of a page, their rectangles on the page as displayed."""
    if page.rotation and page.cropbox != page.mediabox:
        # find_tables misplaces what it finds on a page both turned and cropped: it reads the
        # same page drawn upright (step 74)
        with pymupdf.open() as flat:
            upright = flat.new_page(width=page.rect.width, height=page.rect.height)
            turn = page.rotation
            page.set_rotation(0)  # show_pdf_page takes the crop of a straight page only
            try:
                upright.show_pdf_page(upright.rect, page.parent, page.number, rotate=-turn)
            finally:
                page.set_rotation(turn)
            return _tables_of(upright)
    found, lined = _found_tables(page)
    return [{"bbox": tuple(t.bbox), "rows": _grid(t), "lined": lined,
             "cells": [[None if b is None else tuple(b) for b in row.cells] for row in t.rows]} for t in found]


def _child_tables(data: bytes) -> list[dict]:
    """Run in a child process: the tables of a one-page PDF, bbox and cells on its unrotated page.
    The layout analyser of find_tables takes a second a page: in the server it would hold the
    document, and the page images with it."""
    with pymupdf.open("pdf", data) as doc:
        return _tables_of(doc[0])


@_utf8_out
def tables(page_no: Any, revision: Any = None) -> dict:
    """The tables of one page: bbox and cells on the displayed page, rows of cells. Those of its
    pictures come last, once read (``tableaux.read_pictures``, step 74)."""
    with document.locked() as doc:
        page = _page(doc, page_no, revision)
        rev = document._s.revision
        key = (rev, page_no)
        read = _current_read(doc, page_no)
        if read and read["tables"]:
            _tables_cache[key] = read["tables"]
        name = _base_name()
        if key in _tables_cache:
            return {"revision": rev, "page": page_no, "name": name,
                    "tables": _with_pictures(page_no, _tables_cache[key])}
        if _scan_state(doc, page_no) == "pending":
            # a scan not read yet has no words for its tables: none now, its reading finds them
            return {"revision": rev, "page": page_no, "name": name, "tables": []}
        # find_tables turns a rotated page straight while it reads it: it reads a copy, never
        # the open document (for a scan read by the OCR, its own copy of the page with its words),
        # and its rectangles are those of the page as displayed, not to be turned again (step 74)
        data = read["doc"].tobytes() if read else _one_page(doc, page_no)
    try:
        found = _apart("tables", _child_tables, data)  # the document is free meanwhile
    except Exception:  # a page whose tables cannot be read has none to copy
        # not kept: a child ended late or a broken pool says nothing of the page, and kept it
        # would hide its tables until the next change of the document; the next call asks again
        return {"revision": rev, "page": page_no, "name": name, "tables": [], "failed": True}
    out = [{"index": n + 1, "bbox": _shown_rect(t["bbox"], pymupdf.Identity), "rows": t["rows"],
            "lined": t.get("lined", False),
            "cells": [[None if c is None else _shown_rect(c, pymupdf.Identity) for c in row] for row in t["cells"]]}
           for n, t in enumerate(found)]
    with document.locked():
        if document._s.revision == rev:
            if len(_tables_cache) > 256:  # a table over many pages is read whole (step 74)
                _tables_cache.clear()
            out = _with_pictures(page_no, _tables_cache.setdefault(key, out))
    return {"revision": rev, "page": page_no, "name": name, "tables": out}


def _with_pictures(page_no: int, found: list) -> list:
    """Under the lock: the tables found, then those read in the pictures of the page (step 74)."""
    from app.engine import tableaux

    return found + [{**t, "index": len(found) + n + 1} for n, t in enumerate(tableaux.known_pictures(page_no))]


def _table(page_no: Any, index: Any, revision: Any) -> list[list]:
    found = tables(page_no, revision)["tables"]
    if isinstance(index, bool) or not isinstance(index, int) or not 1 <= index <= len(found):
        raise DocumentError("no_such_table", f"no table {index} on page {page_no}", status=404)
    return found[index - 1]["rows"]


def table_csv(page_no: Any, index: Any, revision: Any = None) -> bytes:
    """The table of the page as CSV (``tableaux.csv_bytes``)."""
    from app.engine import tableaux

    return tableaux.csv_bytes(_table(page_no, index, revision))


# ---- the images -----------------------------------------------------------------------------

PLAIN_SPACES = ("DeviceGray", "DeviceRGB")  # samples that a PNG holds as they are


def _rgb(pix: pymupdf.Pixmap) -> pymupdf.Pixmap:
    """The image in the colours the page shows: any colour space but plain grey or RGB (CMYK,
    Separation, DeviceN, Lab, ICC, Indexed...) goes through the one conversion of MuPDF to RGB,
    the one that draws the page. The number of samples does not tell the space: a Separation
    has one like grey, a Lab three like RGB (B07)."""
    if pix.colorspace is not None and pix.colorspace.name not in PLAIN_SPACES:
        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
    return pix


def _inline(page: pymupdf.Page, number: int, bbox) -> pymupdf.Pixmap:
    """An image without object number (inline image) from the image blocks of the page."""
    for block in page.get_text("dict", flags=pymupdf.TEXT_PRESERVE_IMAGES)["blocks"]:
        if block.get("type") == 1 and pymupdf.Rect(block["bbox"]) == pymupdf.Rect(bbox):
            pix = pymupdf.Pixmap(block["image"])
            if block.get("mask"):
                pix = pymupdf.Pixmap(_rgb(pix), pymupdf.Pixmap(block["mask"]))
            return pix
    raise ValueError(f"no image block {number}")


class _MaskPaints(pymupdf.mupdf.FzDevice2):
    """Draws nothing: notes, in drawing order, the matrix of every image mask (stencil) the
    page paints, with its fill colour in RGB (any colour space, converted by MuPDF as the page
    draws it) and its opacity."""

    def __init__(self) -> None:
        super().__init__()
        self.paints: list[tuple[tuple, tuple, float]] = []
        self.use_virtual_fill_image_mask()

    def fill_image_mask(self, ctx, image, ctm, colorspace, color, alpha, params) -> None:
        try:
            rgb = pymupdf.mupdf.ll_fz_convert_color(
                colorspace, color, pymupdf.mupdf.FzColorspace(pymupdf.mupdf.FzColorspace.Fixed_RGB).m_internal,
                None, pymupdf.mupdf.FzColorParams().internal())[:3]
        except Exception:
            rgb = (0.0, 0.0, 0.0)
        self.paints.append(((ctm.a, ctm.b, ctm.c, ctm.d, ctm.e, ctm.f), tuple(rgb), alpha))


def _mask_paint(page: pymupdf.Page, info: dict) -> tuple[tuple[int, int, int], float]:
    """(fill colour in RGB, opacity) that the page gives to the stencil of ``info``: the one
    painted with the same matrix, the first when several are; black and opaque (the default
    fill of a PDF) when none is found."""
    device = _MaskPaints()
    try:
        pymupdf.mupdf.fz_run_page(page.this, device, pymupdf.mupdf.FzMatrix(), pymupdf.mupdf.FzCookie())
        pymupdf.mupdf.fz_close_device(device)
    except Exception:
        return (0, 0, 0), 1.0
    # get_image_info gives the matrix on the page without its rotation, the device with it
    want = pymupdf.Matrix(info.get("transform") or (1, 0, 0, 1, 0, 0)) * page.rotation_matrix
    for ctm, rgb, alpha in device.paints:
        if all(abs(a - b) < 0.01 for a, b in zip(ctm, want)):
            return tuple(max(0, min(255, round(c * 255))) for c in rgb), alpha
    return (0, 0, 0), 1.0


def _stencil(page: pymupdf.Page, info: dict, mask: pymupdf.Pixmap) -> pymupdf.Pixmap:
    """A stencil as the page draws it (B12): its samples (255 where the page paints) are only
    where to paint, never a grey image; the pixels it paints take the fill colour of the page,
    the others are transparent, as for any masked image (point 8)."""
    rgb, alpha = _mask_paint(page, info)
    samples = mask.samples
    if alpha < 1:
        samples = samples.translate(bytes(round(v * max(0.0, alpha)) for v in range(256)))
    colour = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, mask.width, mask.height), False)
    colour.set_rect(colour.irect, rgb)
    return pymupdf.Pixmap(colour, pymupdf.Pixmap(pymupdf.csGRAY, mask.width, mask.height, samples, False))


def _pixmap(doc: pymupdf.Document, page: pymupdf.Page, info: dict) -> pymupdf.Pixmap:
    xref = info.get("xref") or 0
    stencil = info.get("colorspace") == 0  # no colour space: an image mask (/ImageMask true)
    if xref:
        pix = pymupdf.Pixmap(doc, xref)
        if stencil:
            return _stencil(page, info, pix)
        smask = doc.extract_image(xref).get("smask") or 0  # an /SMask, or an explicit /Mask
        if smask:
            # the alpha always comes from the mask: with a /Matte, MuPDF un-blends the colours
            # but gives them opaque (B12); a colour key mask (no object) stays in pix
            colour = pymupdf.Pixmap(pix, 0) if pix.alpha else pix
            alpha = pymupdf.Pixmap(doc, smask)
            if alpha.colorspace is None:  # a mask without colour space: its samples are the alpha
                alpha = pymupdf.Pixmap(pymupdf.csGRAY, alpha.width, alpha.height, alpha.samples, False)
            elif alpha.alpha or alpha.n != 1:
                alpha = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.Pixmap(alpha, 0) if alpha.alpha else alpha)
            if (alpha.width, alpha.height) != (colour.width, colour.height):
                alpha = pymupdf.Pixmap(alpha, colour.width, colour.height, None)
            pix = pymupdf.Pixmap(_rgb(colour), alpha)
        return _rgb(pix)
    if stencil:
        return _stencil(page, info, _inline(page, info["number"], info["bbox"]))
    return _rgb(_inline(page, info["number"], info["bbox"]))


def _image_info(page: pymupdf.Page, index: Any) -> dict:
    infos = [i for i in page.get_image_info(xrefs=True)
             if (lambda b: b[2] - b[0] >= 1 and b[3] - b[1] >= 1)(_shown_rect(i["bbox"], page.rotation_matrix,
                                                                              pymupdf.Rect(page.rect)))]
    if isinstance(index, bool) or not isinstance(index, int) or not 1 <= index <= len(infos):
        raise DocumentError("no_such_image", f"no image {index}", status=404)
    return infos[index - 1]


def image(page_no: Any, index: Any, revision: Any = None, original: bool = False) -> tuple[bytes, str]:
    """(data, extension) of an image of the page: PNG at its own resolution, or with
    ``original`` the JPEG data of the file when it is a JPEG in RGB or grey without mask."""
    with document.locked() as doc:
        page = _page(doc, page_no, revision)
        info = _image_info(page, index)
        xref = info.get("xref") or 0
        if original:
            data = _jpeg(doc, xref)
            if data is not None:
                return data, ".jpg"
        try:
            pix = _pixmap(doc, page, info)
            if pix.width <= 0 or pix.height <= 0:
                raise ValueError("empty image")
        except Exception:
            # no data that can be read: the image as the page draws it, at 300 dpi in its frame
            clip = pymupdf.Rect(_shown_rect(info["bbox"], page.rotation_matrix, pymupdf.Rect(page.rect)))
            pix = page.get_pixmap(clip=clip, dpi=RENDER_DPI, alpha=False)
    return document.png_bytes(pix), ".png"


# ---- writing apart --------------------------------------------------------------------------

def _target(path: Any, extensions: tuple[str, ...]) -> str:
    if not isinstance(path, str) or not path.strip():
        raise DocumentError("bad_path", "no file name given")
    path = path.strip()
    # a full path only (a drive letter, or \\server\share): a relative one would land in the
    # folder the application was started from
    if sys.platform != "win32":
        # step 37, B17: on a Mac the one rule of paths of overlay.checked_path (absolute, no zero
        # byte, never /dev)
        from app.engine.overlay import checked_path

        if not path.startswith("/"):
            raise DocumentError("bad_path", "the path must be a full path")
        path = checked_path(path)
    elif not os.path.isabs(path) or not (os.path.splitdrive(path)[0] or path.startswith(("\\\\", "//"))):
        raise DocumentError("bad_path", "the path must be a full path")
    if not path.lower().endswith(extensions):
        path += extensions[0]
    ext = next(e for e in extensions if path.lower().endswith(e))
    # the native dialog of the window already asked before replacing a file (convention 4: the
    # file is written apart, then put in place)
    return pages.check_target(path, ext, overwrite=True)


def _write(target: str, data: bytes) -> dict:
    def write(tmp: str) -> None:
        with open(tmp, "wb") as f:
            f.write(data)

    pages.write_atomic(target, write)
    return {"path": target}


def save_image(page_no: Any, index: Any, path: Any, revision: Any = None) -> dict:
    data, ext = image(page_no, index, revision, original=True)
    return _write(_target(path, JPEG_EXTENSIONS if ext == ".jpg" else (".png",)), data)


def save_table(page_no: Any, index: Any, path: Any, revision: Any = None) -> dict:
    data = table_csv(page_no, index, revision)
    return _write(_target(path, (".csv",)), data)


# ---- the reading of a scan (recette 6 bis) --------------------------------------------------

SCAN_DARK = 140          # a pixel darker than this (0 to 255) is ink
LINE_MIN_PX = 120        # a line of a table is at least this long, in pixels at ocr.DPI
LINE_FILL = 0.92         # and its pixels are ink at this share at least
LINE_HALO = 2            # pixels around a line, grey of its edge, erased with it (step 74)

_pools: dict = {}  # kind -> ProcessPoolExecutor of one child (_apart)
_pool_guard = threading.Lock()
# step 44: a child with nothing given to it for IDLE_AFTER seconds is ended, its memory given
# back; the next call starts another one. Thirty seconds at least, so that a slow scroll through
# the pages does not start a child at each page.
IDLE_AFTER = 60.0
_busy: dict = {}    # kind -> calls given to the child of that kind, running or waiting
_timers: dict = {}  # kind -> the daemon timer that ends the child of that kind at rest


def _idle_later(kind: str, pool) -> None:
    """Under _pool_guard: the timer that ends ``pool`` once at rest, in place of any other."""
    old = _timers.pop(kind, None)
    if old is not None:
        old.cancel()
    timer = threading.Timer(IDLE_AFTER, _idle_stop, (kind, pool))
    timer.daemon = True  # Python waits for the threads that are not daemons before its exit handlers
    timer.name = f"idle-{kind}"
    _timers[kind] = timer
    timer.start()


def _idle_stop(kind: str, pool) -> None:
    """The one place that decides a child is at rest: under _pool_guard, nothing given to its kind,
    this timer still the one of its kind, and the pool still the one of its kind (a pool taken out
    by another hand is left to it). Taken out of _pools under the guard, so that a later call
    starts another child and never reaches a pool that is shutting down."""
    with _pool_guard:
        if (_timers.get(kind) is not threading.current_thread() or _busy.get(kind, 0)
                or _pools.get(kind) is not pool):
            return
        del _timers[kind]
        del _pools[kind]
    pool.shutdown(wait=True)  # the child has nothing to do: it ends at once, its memory given back


def _end_children() -> None:
    """At the exit of the process, the children of the reading are ended and their executors
    forgotten while the modules still stand: an executor destroyed only when the interpreter empties
    its modules runs its callback once multiprocessing is gone, and the output of the process ends
    on « Exception ignored » (B30). Their timers of rest are cancelled with them."""
    with _pool_guard:
        pools = list(_pools.values())
        _pools.clear()
        timers = list(_timers.values())
        _timers.clear()
    for timer in timers:
        timer.cancel()
    for pool in pools:
        pool.shutdown(wait=False, cancel_futures=True)


atexit.register(_end_children)
_INK = bytes.maketrans(bytes(range(256)), bytes(1 if i < SCAN_DARK else 0 for i in range(256)))


def _is_scan(page: pymupdf.Page) -> bool:
    try:
        return ocr._needs_ocr(page) is None
    except Exception:
        return False


def _runs(flags: list[bool]) -> list[tuple[int, int]]:
    out, start = [], None
    for i, on in enumerate(flags + [False]):
        if on and start is None:
            start = i
        elif not on and start is not None:
            out.append((start, i - 1))
            start = None
    return out


def _scan_grids(pix: pymupdf.Pixmap) -> tuple[list[dict], pymupdf.Pixmap]:
    """The tables drawn with lines in a grey pixmap, and the pixmap without its long lines.

    A horizontal line is a run of rows whose ink goes on, unbroken at LINE_FILL, over
    LINE_MIN_PX at least; lines of the same extent that follow each other make a table, whose
    vertical lines are the columns that are ink over the whole height of the table. Each
    table: {"xs": x of its vertical lines, "ys": y of its horizontal lines}, in pixels."""
    w, h = pix.width, pix.height
    ink = pix.samples.translate(_INK)
    rows = []
    for y in range(h):
        row = ink[y * w:(y + 1) * w]
        x0 = row.find(1)
        if x0 < 0:
            rows.append(None)
            continue
        x1 = row.rfind(1)
        rows.append((x0, x1) if x1 - x0 >= LINE_MIN_PX and row.count(1) >= LINE_FILL * (x1 - x0 + 1) else None)
    hlines = []
    for y0, y1 in _runs([r is not None for r in rows]):
        x0 = min(rows[y][0] for y in range(y0, y1 + 1))
        x1 = max(rows[y][1] for y in range(y0, y1 + 1))
        hlines.append({"y0": y0, "y1": y1, "x0": x0, "x1": x1})
    clean = bytearray(pix.samples)
    for line in hlines:
        for y in range(max(0, line["y0"] - LINE_HALO), min(h, line["y1"] + 1 + LINE_HALO)):
            clean[y * w + line["x0"]:y * w + line["x1"] + 1] = b"\xff" * (line["x1"] - line["x0"] + 1)
    tol = 6 + w // 100
    groups: list[list[dict]] = []
    for line in hlines:
        last = groups[-1][-1] if groups else None
        if last and abs(last["x0"] - line["x0"]) <= tol and abs(last["x1"] - line["x1"]) <= tol:
            groups[-1].append(line)
        else:
            groups.append([line])
    grids = []
    for group in groups:
        if len(group) < 2:
            continue
        top, bottom = group[0]["y0"], group[-1]["y1"]
        x0, x1 = min(g["x0"] for g in group), max(g["x1"] for g in group)
        height = bottom - top + 1
        cols = []
        for x in range(x0, x1 + 1):
            column = ink[top * w + x:bottom * w + x + 1:w]
            cols.append(column.count(1) >= LINE_FILL * height)
        vlines = _runs(cols)
        if len(vlines) < 2:
            continue
        for a, z in vlines:
            for x in range(max(0, x0 + a - LINE_HALO), min(w, x0 + z + 1 + LINE_HALO)):
                clean[top * w + x:bottom * w + x + 1:w] = b"\xff" * height
        grids.append({"xs": [x0 + (a + z) / 2 for a, z in vlines],
                      "ys": [(g["y0"] + g["y1"]) / 2 for g in group]})
    return grids, pymupdf.Pixmap(pymupdf.csGRAY, w, h, bytes(clean), False)


def _child_start() -> None:
    """In the child: the idle priority, in background mode, so that the page images of the editor come first,
    and gone as soon as the server that started it is gone (closed, or ended by force by the
    window of step 31): a child of the reading never outlives its server."""
    _lower_priority()
    _watch_parent()


def _lower_priority() -> None:
    if os.name != "nt":
        # the Mac counterpart of the idle class: the child yields to the page images (step 37)
        try:
            os.nice(10)
        except OSError:
            pass
    else:
        import ctypes

        kernel = ctypes.windll.kernel32
        # the types declared: without them the pseudo handle of the process (-1) was cut to 32
        # bits on a 64-bit Python, SetPriorityClass failed (invalid handle) without a word, and
        # the child stayed at the normal priority beside the page images (step 34)
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        kernel.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        kernel.SetPriorityClass.restype = ctypes.c_int
        try:
            me = kernel.GetCurrentProcess()
            kernel.SetPriorityClass(me, 0x40)  # IDLE_PRIORITY_CLASS
        except Exception:
            pass


def _watch_parent() -> None:
    """In a child: it ends as soon as the server that started it is gone."""
    parent = os.getppid()
    if os.name != "nt":
        def watch() -> None:
            while os.getppid() == parent:
                threading.Event().wait(1.0)
            os._exit(0)
    else:
        import ctypes

        kernel = ctypes.windll.kernel32
        kernel.OpenProcess.restype = ctypes.c_void_p
        kernel.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
        kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]

        def watch() -> None:
            handle = kernel.OpenProcess(0x00100000, False, parent)  # SYNCHRONIZE
            if handle:
                kernel.WaitForSingleObject(handle, 0xFFFFFFFF)
            os._exit(0)

    threading.Thread(target=watch, name="parent-watch", daemon=True).start()


def _child_read(data: bytes, tessdata: str) -> dict:
    """Run in the child: the words of the OCR (rectangles on the displayed page, in points) and
    the grids of the tables with lines (in points), of a one-page PDF."""
    with pymupdf.open("pdf", data) as doc:
        page = doc[0]
        rect = page.rect
        pix = page.get_pixmap(dpi=ocr.DPI, colorspace=pymupdf.csGRAY, alpha=False, annots=False)
    sx, sy = rect.width / pix.width, rect.height / pix.height
    grids, clean = _scan_grids(pix)
    flat = pymupdf.open()
    try:
        page = flat.new_page(width=rect.width, height=rect.height)
        page.insert_image(page.rect, pixmap=clean)
        words = ocr._ocr_words(page, tessdata)
    finally:
        flat.close()
    return {"words": [(tuple(r), word) for r, word in words],
            "grids": [{"xs": [x * sx for x in g["xs"]], "ys": [y * sy for y in g["ys"]]} for g in grids]}


_stdin_quiet = False
CHILD_TIMEOUT = 120  # seconds a child has for a page (an OCR of a big page included)


def _spawn_context():
    """The spawn context of the children of the reading and of the tables.

    A child started by Windows gets the standard handles of the server. The server that the
    window starts (step 31, ``--serve 0 --child``) has a thread blocked reading its standard
    input, a pipe of the window: a synchronous read pending on a pipe holds every other use of
    it, so the child hung at its start on that input, and the pool waited for ever (measured
    2026-11-25: no answer to /api/selection/tables in the real window). The standard input of
    the server, as Windows gives it to a new process, becomes NUL once: the thread of the window
    keeps reading its own descriptor 0, opened at the start, which this does not touch."""
    global _stdin_quiet
    import multiprocessing

    if os.name == "nt" and not _stdin_quiet:
        import ctypes

        kernel = ctypes.windll.kernel32
        kernel.CreateFileW.restype = ctypes.c_void_p
        kernel.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
                                       ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
        kernel.SetStdHandle.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
        # GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, OPEN_EXISTING
        nul = kernel.CreateFileW("NUL", 0x80000000, 3, None, 3, 0, None)
        if nul and nul != ctypes.c_void_p(-1).value:
            kernel.SetStdHandle(0xFFFFFFF6, nul)  # STD_INPUT_HANDLE
        _stdin_quiet = True
    return multiprocessing.get_context("spawn")


def _apart(kind: str, fn, *args, timeout: float | None = None):
    """fn(*args) in the child process of its kind ("read" for the OCR, "tables",
    "ocr" for the reading asked by the user, step 84), one each, kept
    for the next calls: the OCR and the layout analyser never hold the interpreter of the server,
    whose page images go on. The call counts as given from its start to its answer, so that the
    child is never ended at rest meanwhile (``_idle_stop``); the last answer of a kind starts the
    timer of its rest. ``timeout``: the seconds given to the call, CHILD_TIMEOUT by default."""
    from concurrent.futures import ProcessPoolExecutor
    from concurrent.futures import TimeoutError as Late
    from concurrent.futures.process import BrokenProcessPool

    def drop(pool) -> None:
        with _pool_guard:
            if _pools.get(kind) is pool:
                del _pools[kind]

    with _pool_guard:
        _busy[kind] = _busy.get(kind, 0) + 1
        timer = _timers.pop(kind, None)
        if timer is not None:
            timer.cancel()
    try:
        for attempt in (1, 2):
            try:
                # submitted under the guard: the pool cannot leave _pools between its choice
                # and the submission
                with _pool_guard:
                    pool = _pools.get(kind)
                    if pool is None:
                        pool = _pools[kind] = ProcessPoolExecutor(
                            max_workers=1, mp_context=_spawn_context(), initializer=_child_start)
                    future = pool.submit(fn, *args)
                return future.result(timeout=CHILD_TIMEOUT if timeout is None else timeout)
            except BrokenProcessPool:
                drop(pool)
                if attempt == 2:
                    raise
            except Late:
                # a child that never answers is ended: the next call starts another one
                drop(pool)
                for child in list((pool._processes or {}).values()):
                    child.terminate()
                pool.shutdown(wait=False, cancel_futures=True)
                raise
    finally:
        with _pool_guard:
            _busy[kind] -= 1
            pool = _pools.get(kind)
            if not _busy[kind] and pool is not None:
                _idle_later(kind, pool)


def _read_apart(data: bytes, tessdata: str) -> dict:
    return _apart("read", _child_read, data, tessdata)


def _cell_text(words: list, cell: list) -> str:
    inside = [(r, w) for r, w in words
              if cell[0] <= (r[0] + r[2]) / 2 <= cell[2] and cell[1] <= (r[1] + r[3]) / 2 <= cell[3]]
    inside.sort(key=lambda item: ((item[0][1] + item[0][3]) / 2, item[0][0]))
    lines: list[list] = []
    for r, w in inside:
        if lines and abs((r[1] + r[3]) / 2 - lines[-1][0]) <= (r[3] - r[1]) / 2:
            lines[-1][1].append((r[0], w))
        else:
            lines.append([(r[1] + r[3]) / 2, [(r[0], w)]])
    return "\n".join(" ".join(w for _, w in sorted(items)) for _, items in lines)


def _without_bars(words: list, xs: list, ys: list) -> list:
    """The words without the « | » that the OCR reads in what is left of a vertical line of the
    table (step 74): a bar at an end of a word, on a line. Any other bar is a text and stays."""
    out = []
    for r, w in words:
        if "|" in w and ys[0] <= (r[1] + r[3]) / 2 <= ys[-1]:
            near = 0.35 * (r[3] - r[1]) + 1
            if w.startswith("|") and any(abs(r[0] - x) <= near for x in xs):
                w = w[1:]
            if w.endswith("|") and any(abs(r[2] - x) <= near for x in xs):
                w = w[:-1]
            if not w:
                continue
        out.append((r, w))
    return out


def _grid_tables(grids: list, words: list) -> list[dict]:
    out = []
    page_words = words
    for g in grids:
        xs, ys = g["xs"], g["ys"]
        words = _without_bars(page_words, xs, ys)
        cells = [[[_r(xs[c]), _r(ys[r]), _r(xs[c + 1]), _r(ys[r + 1])] for c in range(len(xs) - 1)]
                 for r in range(len(ys) - 1)]
        rows = [[{"text": _cell_text(words, cell), "cs": 1, "rs": 1} for cell in row] for row in cells]
        out.append({"index": len(out) + 1, "bbox": [_r(xs[0]), _r(ys[0]), _r(xs[-1]), _r(ys[-1])],
                    "rows": rows, "cells": cells, "lined": True})
    return out


@_utf8_out
def scans(revision: Any = None) -> dict:
    """The pages that are scans still to read by the OCR, and whether the OCR is there."""
    with document.locked() as doc:
        if revision is not None and revision != document._s.revision:
            raise DocumentError("stale_revision", f"revision {revision} is not the current one", status=409)
        available = ocr.status()["available"]
        pending = [n for n in range(doc.page_count) if available and _scan_state(doc, n) == "pending"]
        return {"revision": document._s.revision, "available": available, "pages": pending}


@_utf8_out
def read_scan(page_no: Any, revision: Any = None) -> dict:
    """Read a scanned page by the OCR, for the selection only, then give its layer (``layer``)."""
    tessdata = ocr._tessdata()
    with document.locked() as doc:
        page = _page(doc, page_no, revision)
        rev, owner = document._s.revision, document._s
        data = None
        if _scan_state(doc, page_no) == "pending":
            # the key of the image read, taken with the bytes read: a read that ends after an
            # operation is kept for the image it read, never for the page as it is then
            key = _page_key(doc, page_no)
            page_rev = _page_rev(doc, page_no)  # step 65: the page the read was made of
            data = _one_page(doc, page_no)  # never insert_pdf from the open document (B16)
    if data is not None:
        got = _read_apart(data, tessdata)  # the document is free meanwhile
        with document.locked() as doc:
            if document._s is owner and key[:2] not in _reads:
                one = pymupdf.open("pdf", data)
                kept = ocr._write_layer(one[0], [(pymupdf.Rect(r), w) for r, w in got["words"]])
                words = [(tuple(r), w) for r, w in kept]
                _reads[key[:2]] = {"doc": one, "tables": _grid_tables(got["grids"], words),
                                   "words": got["words"], "grids": got["grids"], "full": key[2],
                                   "used": next(_used), "page_rev": page_rev}
                _tables_cache.pop((rev, page_no), None)
    return layer(page_no, revision)
