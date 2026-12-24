"""Step 74: the tables of « Sélectionner » over several pages, in pictures, and written for Excel.

* ``link(page, revision)``: does the last table of the page go on at the top of the next page?
  Both tables have the same columns, and only the header or the footer of the pages lies between
  them. The page asks it one page at a time, in the background.
* ``whole(page, index, revision)``: the whole table a piece belongs to, its rows in one list, the
  header repeated on each page kept once. It searches and reads by itself the pages it needs,
  shown or not.
* ``read_pictures(page, revision)``: the tables drawn in the pictures of a page that has text
  (a scanned page without text is read by ``selection.read_scan``). Each picture is read once by
  the OCR, in the child of the reading, and kept by the digest of what it shows: a change
  elsewhere in the document reads nothing again. ``selection.tables`` adds them to its answer.
* ``xlsx``, ``csv_bytes``, ``save``: the whole table as a file.

As in ``app.engine.selection``, nothing here writes in the open document.
"""

from __future__ import annotations

import contextlib
import csv
import hashlib
import io
import re
import threading
import weakref
import zipfile
from typing import Any

import pymupdf

from app.engine import document, grille, ocr, selection
from app.engine.document import DocumentError

MARGIN = 0.08           # share of the height of a page where its header and its footer lie
EDGE = 4.0              # points two edges of the same column may differ by, from page to page
PICTURE_MIN = (60, 24)  # points: a picture smaller than this holds no table to read
PICTURE_PIXELS = (100, 40)
PICTURES = 12           # pictures read on a page, the largest first
FLAT = 0.4              # share of a picture that its background fills at least: a photo fills less
BACK = 30               # pages looked back for the header of a table, at most
PIXELS = 60_000_000     # of a picture drawn for its reading, at most: an A2 sheet at 300 dpi has 35
LONG_LINE = 200         # letters: no longer line is searched for a number of page
KEPT_PICTURES = 200     # pictures whose reading is kept, the oldest dropped

_guard = threading.Lock()
_owner: Any = None      # weak reference to the document state the maps below belong to
_links: dict[tuple[int, int], dict] = {}     # (revision, page) -> answer of link
_pictures: dict[tuple[int, int], dict] = {}  # (revision, page) -> {"tables", "words"}
_digests: dict[str, dict] = {}               # digest of a picture -> {"tables", "words"}, in points of the picture


def _clean_maps() -> None:
    """Under the lock of the document: nothing kept of another document or revision."""
    global _owner
    rev = document._s.revision
    with _guard:
        if _owner is None or _owner() is not document._s:
            _owner = weakref.ref(document._s)
            _links.clear()
            _pictures.clear()
            _digests.clear()
        for kept in (_links, _pictures):
            for key in [k for k in kept if k[0] != rev]:
                del kept[key]


def is_table(rows: list) -> bool:
    """Two rows with two filled cells at least: not a frame, a box or a list. A cell whose ink could
    not be read (``unread``, step 91) is a filled one."""
    return sum(1 for row in rows if sum(1 for c in row if c and (c["text"] or c.get("unread"))) >= 2) >= 2


def is_header(rows: list) -> bool:
    """Is it a table that shows no value: a row of titles alone, or an empty grid (step 91)? A frame
    around a text is not one."""
    if is_table(rows):
        return False
    filled = sum(1 for row in rows for c in row if c and c["text"])
    return filled >= 2 or len(rows) > 1 and len(rows[0]) > 1


# ---- the tables drawn in the pictures of a page ---------------------------------------------

def _touch(a: pymupdf.Rect, b: pymupdf.Rect) -> bool:
    return a.x0 <= b.x1 + 1 and b.x0 <= a.x1 + 1 and a.y0 <= b.y1 + 1 and b.y0 <= a.y1 + 1


def _regions(page: pymupdf.Page) -> list[pymupdf.Rect]:
    """The pictures of the displayed page that may hold a table: the strips a picture is cut into
    joined, the small ones and those that already have a text over them left out."""
    m, shown = page.rotation_matrix, pymupdf.Rect(page.rect)
    boxes: list[list] = []  # [rect, pixels wide, pixels high]
    for info in page.get_image_info():
        rect = pymupdf.Rect(selection._shown_rect(info["bbox"], m, shown))
        if rect.width < 1 or rect.height < 1:
            continue
        item = [rect, info.get("width") or 0, info.get("height") or 0]
        while True:
            near = next((b for b in boxes if _touch(b[0], item[0])), None)
            if near is None:
                break
            boxes.remove(near)
            item = [near[0] | item[0], near[1] + item[1], near[2] + item[2]]
        boxes.append(item)
    centres = []
    for w in page.get_text("words"):
        r = pymupdf.Rect(w[:4]) * m
        centres.append(pymupdf.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2))
    out = [rect for rect, wide, high in boxes
           if rect.width >= PICTURE_MIN[0] and rect.height >= PICTURE_MIN[1]
           and wide >= PICTURE_PIXELS[0] and high >= PICTURE_PIXELS[1]
           and sum(1 for c in centres if rect.contains(c)) <= 3]
    out.sort(key=lambda r: -r.get_area())
    return sorted(out[:PICTURES], key=lambda r: (r.y0, r.x0))


def _dpi(rect) -> int:
    """That of the OCR, lower for a very large picture: the memory taken stays bounded."""
    r = pymupdf.Rect(rect)
    pixels = r.width * r.height * (ocr.DPI / 72) ** 2
    return ocr.DPI if pixels <= PIXELS else max(1, int(ocr.DPI * (PIXELS / pixels) ** 0.5))


def _seen(page: pymupdf.Page, rect) -> pymupdf.Pixmap:
    return page.get_pixmap(dpi=_dpi(rect), colorspace=pymupdf.csGRAY, alpha=False, annots=False,
                           clip=pymupdf.Rect(rect))


def _flat(pix: pymupdf.Pixmap) -> bool:
    """Has the picture one background, as a table has? A photo has none: its OCR is spared."""
    import numpy as np

    samples = np.frombuffer(pix.samples_mv, np.uint8)
    step = 1 << 20  # by parts: bincount copies what it counts in integers of 8 bytes
    counts = sum(np.bincount(samples[i:i + step], minlength=256) for i in range(0, len(samples), step))
    return int(np.convolve(counts, np.ones(24, int)).max()) >= FLAT * counts.sum()


def _child_regions(data: bytes) -> list[tuple[tuple, str]]:
    """Run in a child: (rectangle on the displayed page, digest of what it shows) of each picture
    to read of a one-page PDF."""
    with pymupdf.open("pdf", data) as doc:
        page = doc[0]
        out = []
        for rect in _regions(page):
            pix = _seen(page, rect)
            if not _flat(pix):
                continue
            digest = hashlib.blake2b(f"{pix.width}x{pix.height}:".encode(), digest_size=20)
            digest.update(pix.samples_mv)
            out.append((tuple(rect), digest.hexdigest()))
        return out


def _child_picture(data: bytes, rect: tuple, tessdata: str) -> dict:
    """Run in the child of the reading: the tables and the words of one picture of a one-page PDF,
    their rectangles from its top left corner, in points."""
    with pymupdf.open("pdf", data) as doc:
        pix = _seen(doc[0], rect)
    k = 72 / _dpi(rect)
    got = grille.scaled(grille.read(pix, tessdata, loose=True), k, k)
    words, tables = got["words"], [t for t in got["tables"] if is_table(t["rows"])]
    for t in tables:
        # the text of the picture over the table, where the page must not lay its icon
        over = [r[3] for r, _ in words if r[3] <= t["bbox"][1] + 2 and r[0] < t["bbox"][2] and r[2] > t["bbox"][0]]
        t["above"] = max(over, default=None)
    return {"tables": tables, "words": words}


def _moved(table: dict, dx: float, dy: float) -> dict:
    def at(box):
        return None if box is None else [selection._r(box[0] + dx), selection._r(box[1] + dy),
                                         selection._r(box[2] + dx), selection._r(box[3] + dy)]

    above = table.get("above")
    return {**table, "bbox": at(table["bbox"]), "above": None if above is None else selection._r(above + dy),
            "cells": [[at(c) for c in row] for row in table["cells"]]}


def known_pictures(page_no: int) -> list[dict]:
    """Under the lock of the document: the tables read in the pictures of the page, [] before."""
    _clean_maps()
    return _pictures.get((document._s.revision, page_no), {}).get("tables", [])


def read_pictures(page_no: Any, revision: Any = None) -> dict:
    """Read the pictures of the page, once per revision, then answer as ``selection.tables``."""
    with document.locked() as doc:
        page = selection._page(doc, page_no, revision)
        _clean_maps()
        rev, owner = document._s.revision, document._s
        todo = ((rev, page_no) not in _pictures and ocr.status()["available"]
                and selection._page_key(doc, page_no) is None and ocr._draws_image(page))
        data = selection._one_page(doc, page_no) if todo else None
    if data is not None:
        tessdata = ocr._tessdata()
        tables, words = [], []
        try:
            for rect, digest in selection._apart("tables", _child_regions, data):
                with _guard:
                    got = _digests.get(digest)
                if got is None:
                    got = selection._apart("read", _child_picture, data, rect, tessdata)
                    with _guard:
                        while len(_digests) >= KEPT_PICTURES:
                            del _digests[next(iter(_digests))]
                        _digests[digest] = got
                tables += [_moved(t, rect[0], rect[1]) for t in got["tables"]]
                words += [([r[0] + rect[0], r[1] + rect[1], r[2] + rect[0], r[3] + rect[1]], w)
                          for r, w in got["words"]]
        except DocumentError:
            raise  # stopped by the user (step 91)
        except Exception:
            # nothing kept: a child ended late says nothing of the picture (as for the tables)
            return {**selection.tables(page_no, rev), "failed": True}
        with document.locked():
            if document._s is owner and document._s.revision == rev:
                _pictures[(rev, page_no)] = {"tables": tables, "words": words}
    return selection.tables(page_no, rev)


# ---- a table that goes on over the next page ------------------------------------------------

_NUMBER = re.compile(r"[-+(]?\s?\d[\d\s  .,']*\)?\s?(?:%|€|\$|£|EUR|USD)?")
_PAGE_NUMBER = re.compile(r"\W*(?:(?:p(?:age|\.)?|feuille|feuillet|folio)\s*)?\d{1,4}\W*(?:(?:sur|of|de)?\s*\d{1,4})?\W*", re.I)


def _squeeze(text: str) -> str:
    return " ".join(text.split()).casefold()


def _numeric(text: str) -> bool:
    return bool(_NUMBER.fullmatch(text.strip()))


def _year(text: str) -> bool:
    return bool(re.fullmatch(r"(?:19|20)\d\d", text.strip()))


# « Tableau 2 (suite) », « Suite du tableau 2 », « Tableau 2, suite et fin »; not « suite à la réunion »
_REST = re.compile(r"(?:^|[(,:;.]|\s[-\u2013\u2014])\s*suite\b(?!\s+(?:à|aux?)\b)|\bsuite\W*$", re.IGNORECASE)
_PAGE_WORD = re.compile(r"\b(?:p(?:age|g)?|feuille|feuillet|folio)\b\W*(?:n\W{0,2}\s*)?$", re.IGNORECASE)


def _counts_pages(text: str, other: str, apart: int) -> bool:
    """Do two texts differ by their number of page alone? The numbers are ``apart`` like the pages,
    and said to be those of a page: « page 3 », « 3/12 », « 3 sur 12 », « | 3 », or 3 alone. Any other
    number (« Tableau 2 », « année 2024 », « Facture 1202 ») names another thing."""
    if re.sub(r"\d+", "#", text) != re.sub(r"\d+", "#", other):
        return False
    for a, b in zip(re.finditer(r"\d+", text), re.finditer(r"\d+", other)):
        if a.group() == b.group():
            continue
        if int(a.group()) - int(b.group()) != apart:
            return False
        before, after = text[:a.start()], text[a.end():]
        total = re.match(r"\s*(?:/|sur\b|of\b|de\b)\s*(\d+)\W*$", after)
        if not (_PAGE_WORD.search(before) or total and int(total[1]) >= int(a.group())
                or not re.search(r"\w", before + after)
                or not re.search(r"\w", after) and re.search(r"[|\u2022\u00b7\u2013\u2014]\s*$|\s-\s*$", before)
                or not re.search(r"\w", before) and re.match(r"\s*[|\u2022\u00b7\u2013\u2014]|\s+-\s", after)):
            return False
    return True


def _page_view(doc: pymupdf.Document, page_no: int) -> dict:
    """Under the lock: what the page shows around its tables. ``lines``: (box, text, letters),
    letters being (x, y, look of the letter); ``images``: boxes."""
    page = doc[page_no]
    m = page.rotation_matrix
    lines = []
    for line in selection._lines(selection._text_page(doc, page_no)):
        box, letters = None, []
        for _text, chars, _d in line:
            for char, span in chars:
                r = pymupdf.Rect(char["bbox"]) * m
                r.normalize()
                box = r if box is None else box | r
                letters.append(((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2,
                                (span.get("font"), round(span.get("size") or 0, 1), span.get("color"))))
        lines.append((box, " ".join(w[0] for w in line), letters))
    for box, word in _pictures.get((document._s.revision, page_no), {}).get("words", []):
        lines.append((pymupdf.Rect(box), word, []))
    images = [pymupdf.Rect(i["bbox"]) for i in selection._images(doc, page, m)]
    return {"no": page_no, "height": page.rect.height, "lines": lines, "images": images}


def _between(view: dict, table: dict, below: bool) -> list[tuple]:
    """What lies between the table and the edge of its page, under it or over it: (box, text),
    text None for a picture."""
    y0, y1 = table["bbox"][1], table["bbox"][3]

    def out(box) -> bool:
        return (box.y0 + box.y1) / 2 > y1 if below else (box.y0 + box.y1) / 2 < y0

    found = [(box, text) for box, text, _ in view["lines"] if out(box)]
    return found + [(box, None) for box in view["images"]
                    if box.height >= 3 and (box.y0 >= y1 - 2 if below else box.y1 <= y0 + 2)]


def _furniture(item: tuple, view: dict, table: dict, others: list[dict], full: bool) -> bool:
    """Is the item the header or the footer of its page? Either another page near it shows the
    same at the same place (a number of page apart; away from the edges, only when the table fills
    its page, ``full``: the same form filled on two pages holds two tables), or it lies alone at the very bottom, or it
    says over the table that this is the rest of it. Any other text over a table, high as it may
    be, is the title of a new one."""
    box, text = item
    height = view["height"]
    near_edge = box.y1 <= MARGIN * height or box.y0 >= (1 - MARGIN) * height
    if text is None:
        return near_edge or full and any(abs(b.y0 - box.y0) <= 3 and abs(b.y1 - box.y1) <= 3 and abs(b.x0 - box.x0) <= 3
                                for o in others for b in o["images"])
    short = len(text) <= LONG_LINE  # the expressions below cost more than the length of the line
    if near_edge and short and _PAGE_NUMBER.fullmatch(text):
        return True
    same = _squeeze(text)
    for other in others:
        for b, t, _ in other["lines"]:
            if abs(b.y0 - box.y0) <= 6:
                t = _squeeze(t)
                if (near_edge or full) and (t == same or short and len(t) <= LONG_LINE and _counts_pages(same, t, view["no"] - other["no"])):
                    return True
    if (box.y0 + box.y1) / 2 < table["bbox"][1]:
        return len(text) <= 60 and _REST.search(text) is not None
    return near_edge and box.y0 - table["bbox"][3] >= 1.5 * box.height


def _edges(table: dict) -> list[float | None]:
    """The x of the left edge of each column, then the right edge of the last one."""
    cols = len(table["rows"][0])
    found: list[list[float]] = [[] for _ in range(cols + 1)]
    for row, boxes in zip(table["rows"], table["cells"]):
        for c, cell in enumerate(row):
            if cell and c < len(boxes) and boxes[c]:
                found[c].append(boxes[c][0])
                found[min(cols, c + cell["cs"])].append(boxes[c][2])
    return [sorted(xs)[len(xs) // 2] if xs else None for xs in found]


def _same_columns(a: dict, b: dict, header: bool) -> bool:
    if len(a["rows"][0]) != len(b["rows"][0]):
        return False
    ea, eb = _edges(a), _edges(b)
    slack = [EDGE] * len(ea)
    if not (a.get("lined") and b.get("lined")):
        # without lines, an edge follows the longest text of its column: it moves from page to
        # page, by less than half of the column
        known = sorted({x for x in ea if x is not None})
        for i, x in enumerate(ea):
            gaps = [abs(x - k) for k in known if k != x] if x is not None else []
            slack[i] = max(EDGE, 0.5 * min(gaps)) if gaps else EDGE
    if header:
        slack = [max(s, 0.1 * (a["bbox"][2] - a["bbox"][0])) for s in slack]
    return all(x is None or y is None or abs(x - y) <= s for x, y, s in zip(ea, eb, slack))


def _look(view: dict, table: dict, r: int) -> Any:
    """The one font, size and colour of the letters of a row, None when there are several."""
    if r >= len(table["cells"]):
        return None
    boxes = [b for b in table["cells"][r] if b]
    looks = {look for _box, _text, letters in view["lines"] for x, y, look in letters
             if any(b[0] <= x <= b[2] and b[1] <= y <= b[3] for b in boxes)}
    return looks.pop() if len(looks) == 1 else None


def _stands_out(view: dict, table: dict) -> bool:
    """Is the first row written in another look than the next one?"""
    look = _look(view, table, 0) if len(table["rows"]) > 1 else None
    return look is not None and _look(view, table, 1) not in (None, look)


def _in_a_row(texts: list[str]) -> bool:
    """1, 2, 3: numbers that name columns, as those of a total never do."""
    figures = [int(t) for t in texts if t.strip().isdecimal() and len(t) < 10]
    return len(figures) >= 3 and all(b - a == 1 for a, b in zip(figures, figures[1:]))


def _titled(view: dict, table: dict, marked: bool = False) -> bool:
    """Is the first row a header by itself: every cell filled (its corner may be empty), no figure
    (but columns named 1, 2, 3), and either another look than the next row, or a column of figures
    under a word? ``marked``: the headers of the document have a look of their own, so a word over
    figures (« Absent », « NC ») is data."""
    rows = table["rows"]
    first = [c["text"] for c in rows[0] if c]
    if len(rows) < 2 or not any(first) or not all(first[1:]):
        return False
    look = _stands_out(view, table)
    if any(_numeric(t) and not _year(t) for t in first):
        return look and _in_a_row(first)
    if look or marked:
        return look
    for c, cell in enumerate(rows[0]):
        under = [row[c]["text"] for row in rows[1:] if row[c] and row[c]["text"]]
        if cell and re.search(r"[^\W\d_]", cell["text"]) and not _numeric(cell["text"]) and under and all(_numeric(t) for t in under):
            return True
    return False


def _row_text(row: list) -> list:
    return [None if c is None else _squeeze(c["text"]) for c in row]


def _repeated(a: list, b: list, sure: bool) -> int:
    """How many rows at the top of ``b`` repeat the header of ``a``: its first row, and those that
    its merged cells bring with it. ``sure``: the first row of ``a`` is known to be a header."""
    if not a or not b or _row_text(a[0]) != _row_text(b[0]) or not any(c and c["text"] for c in a[0]):
        return 0
    if not sure:
        if any(c and _numeric(c["text"]) and not _year(c["text"]) for c in a[0]):
            return 0  # the same row of figures twice is a row, not a header
        for k, c in enumerate(a[0]):  # nor is a row whose words come again under it, in their column
            under = [row[k]["text"] for row in a[1:] + b[1:] if k < len(row) and row[k]]
            if c and c["text"] and _squeeze(c["text"]) in map(_squeeze, under):
                return 0
    deep, n = 1, 0
    while n < deep and n < len(a) and n < len(b) and _row_text(a[n]) == _row_text(b[n]):
        cells = [c for c in a[n] if c]
        deep = max([deep] + [n + c["rs"] for c in cells])
        if n == 0 and any(c["cs"] > 1 for c in cells):
            deep = max(deep, 2)
        n += 1
    return n


def _failed(page_no: int) -> DocumentError:
    return DocumentError("tables_failed", f"the tables of page {page_no} could not be read", status=503)


def _single(table: dict) -> bool:
    """A table of one row: the last line of a table, alone on its page."""
    return len(table["rows"]) == 1 and sum(1 for c in table["rows"][0] if c and c["text"]) >= 2


def _pieces(page_no: int, rev: int, fetch: bool) -> list[dict] | None:
    """The tables of a page for a link, its pictures read; None for a scan still to read by the
    OCR when ``fetch`` is false (read here otherwise)."""
    _at_page(page_no)
    with document.locked() as doc:
        selection._page(doc, page_no, rev)
        pending = selection._scan_state(doc, page_no) == "pending"
    if pending:
        if not fetch:
            return None
        selection.read_scan(page_no, rev)
    found = read_pictures(page_no, rev)
    if found.get("failed"):
        raise _failed(page_no)
    return [t for t in found["tables"] if t["rows"] and (is_table(t["rows"]) or _single(t))]


# ---- a long reading, told and stopped (step 91) ---------------------------------------------

_asked: list[dict] = []  # the readings that the user waits for: {"stop": Event, "page": the one being read}


@contextlib.contextmanager
def _awaited():
    """The whole table read for the user: ``progress`` says its page, ``stop`` ends it at once."""
    run = {"stop": threading.Event(), "page": None}

    def step() -> None:
        if run["stop"].is_set():
            raise DocumentError("tables_stopped", "the reading of the table was stopped", status=409)

    step.run = run
    _asked.append(run)
    try:
        with selection.stepping(step):
            yield
    finally:
        _asked.remove(run)


def _at_page(page_no: int) -> None:
    step = selection.step_of_this_thread()
    if step is None:
        return
    step()
    if hasattr(step, "run"):
        step.run["page"] = page_no


def progress() -> dict:
    """The page being read for the last table asked, None when nothing is."""
    asked = _asked[-1:]
    return {"page": asked[0]["page"] if asked else None}


def stop() -> dict:
    for run in list(_asked):
        run["stop"].set()
    return {}


def whole_asked(page_no: Any, index: Any, revision: Any = None) -> dict:
    with _awaited():
        return whole(page_no, index, revision)


def _views(page_no: int, near: list[int], rev: int) -> tuple[dict, list[dict]]:
    with document.locked() as doc:
        selection._page(doc, page_no, rev)
        return _page_view(doc, page_no), [_page_view(doc, n) for n in near if 0 <= n < doc.page_count]


def _link(page_no: int, rev: int, fetch: bool) -> dict:
    with document.locked() as doc:
        selection._page(doc, page_no, rev)
        _clean_maps()
        last = page_no + 1 >= doc.page_count
        known = _links.get((rev, page_no))
    if known is not None:
        return known
    answer = {"next": None} if last else _search_link(page_no, rev, fetch)
    if "pending" not in answer:
        with document.locked():
            if document._s.revision == rev:
                _links[(rev, page_no)] = answer
    return answer


def _marked(page_no: int, table: dict, rev: int, fetch: bool) -> bool | None:
    """Did the table start, on a page before, by a header of another look than its rows? None for
    a scan still to read."""
    for n in range(page_no - 1, max(-1, page_no - 1 - BACK), -1):
        above = _pieces(n, rev, fetch)
        if above is None:
            return None
        if not above:
            return False
        last = max(above, key=lambda t: t["bbox"][3])
        if not _same_columns(last, table, False):
            return False
        if _stands_out(_views(n, [], rev)[0], last):
            return True
    return False


def _search_link(page_no: int, rev: int, fetch: bool) -> dict:
    none, pending = {"next": None}, {"next": None, "pending": True}
    mine = _pieces(page_no, rev, fetch)
    if mine is None:
        return pending
    if not mine:
        return none
    a = max(mine, key=lambda t: t["bbox"][3])
    # first what costs no search: most tables are followed by a text of their page
    here, others = _views(page_no, [page_no - 1, page_no + 1, page_no + 2], rev)
    full = a["bbox"][3] >= 0.6 * here["height"]
    if not all(_furniture(i, here, a, others, full) for i in _between(here, a, below=True)):
        return none
    theirs = _pieces(page_no + 1, rev, fetch)
    if theirs is None:
        return pending
    if not theirs:
        return none
    b = min(theirs, key=lambda t: t["bbox"][1])
    there, others = _views(page_no + 1, [page_no, page_no + 2, page_no + 3, page_no - 1], rev)
    if not all(_furniture(i, there, b, others, full) for i in _between(there, b, below=False)):
        return none
    repeated = _repeated(a["rows"], b["rows"], _titled(here, a) or _stands_out(here, a))
    if not _same_columns(a, b, bool(repeated)):
        return none
    if not repeated and _titled(there, b):
        # a header of its own: another table, unless the headers of this one have their own look
        marked = not _stands_out(there, b) and (_stands_out(here, a) or _marked(page_no, a, rev, fetch))
        if marked is None:
            return pending
        if _titled(there, b, marked):
            return none
    return {"next": {"index": a["index"], "page": page_no + 1, "to": b["index"]}}


def _revision(revision: Any) -> int:
    with document.locked():
        rev = document._s.revision
        if revision is not None and revision != rev:
            raise DocumentError("stale_revision", f"revision {revision} is not the current one", status=409)
        return rev


def link(page_no: Any, revision: Any = None) -> dict:
    """{"next": None} or {"next": {"index", "page", "to"}}: the table ``index`` of the page goes on
    as the table ``to`` of the next one. ``pending``: a scan still to read by the OCR."""
    rev = _revision(revision)
    try:
        answer = _link(page_no, rev, fetch=False)
    except DocumentError as e:
        if e.code != "tables_failed":
            raise
        answer = {"next": None, "failed": True}
    return {"revision": rev, "page": page_no, **answer}


def whole(page_no: Any, index: Any, revision: Any = None) -> dict:
    """The whole table that the table ``index`` of the page belongs to: ``rows``, and ``pieces``,
    the (page, index) it is made of."""
    rev = _revision(revision)
    selection._table(page_no, index, rev)  # a page and a table that exist
    first = (page_no, index)
    while first[0] > 0:
        before = _link(first[0] - 1, rev, fetch=True)["next"]
        if not before or before["to"] != first[1]:
            break
        first = (first[0] - 1, before["index"])
    pieces = [first]
    while True:
        after = _link(pieces[-1][0], rev, fetch=True)["next"]
        if not after or after["index"] != pieces[-1][1]:
            break
        pieces.append((after["page"], after["to"]))
    rows: list = []
    head: list = []
    sure = False
    name = ""
    for n, (page, k) in enumerate(pieces):
        reply = selection.tables(page, rev)
        piece = next((t for t in reply["tables"] if t["index"] == k), None)
        if reply.get("failed") or piece is None:
            raise _failed(page)
        name = reply["name"]
        if n == 0:
            head = piece["rows"]
            if len(pieces) > 1:
                view = _views(page, [], rev)[0]
                sure = _titled(view, piece) or _stands_out(view, piece)
        rows += piece["rows"][_repeated(head, piece["rows"], sure) if n else 0:]
    return {"revision": rev, "name": name, "rows": rows,
            "pieces": [{"page": p, "index": k} for p, k in pieces]}


# ---- the files ------------------------------------------------------------------------------

# What a spreadsheet may read as a formula at the opening of a CSV: a sign first, in its wide form
# too, after blanks or control characters or not, or a tab or a carriage return first.
_FORMULA = re.compile(r"[\s\x00-\x1f]*[=+\-@\uff1d\uff0b\uff0d\uff20]|[\t\r]")
# A sign and then only digits, their separators and a unit cannot compute anything: « -12,50 »,
# « +3 », « -5 % », « -1 200,00 € », « -$1,200.00 », « -1'200 CHF », « -1.5E-3 ». A lone sign
# neither (« - », the empty place of many tables).
_SIGNED = re.compile(r"[+\-](?:\s?(?:[€$£]\s?)?[\d.,][\d\s.,'’]*(?:[eE][+\-]?\d+\s*)?"
                     r"(?:[%‰€$£]|EUR|USD|GBP|CHF)?)?")


def _plain(text: str) -> str:
    """``text`` as a cell of a CSV: an apostrophe goes before what would be read as a formula
    (step 97, 33/B18: the text comes from a PDF anyone may have written)."""
    return "'" + text if _FORMULA.match(text) and not _SIGNED.fullmatch(text) else text


def csv_bytes(rows: list) -> bytes:
    """CSV for Excel in French: UTF-8 with its byte order mark, « ; » between the cells, a merged
    cell written once (the places it covers left empty), no cell a formula (``_plain``). The
    workbook of ``xlsx`` needs none of it: its texts are typed as texts, never evaluated."""
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";", lineterminator="\r\n")
    for row in rows:
        writer.writerow(["" if cell is None else _plain(cell["text"]) for cell in row])
    return out.getvalue().encode("utf-8-sig")


_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PACK = "http://schemas.openxmlformats.org/package/2006/"
_BAD_XML = re.compile("[^\\t\\n\\r\\u0020-\\ud7ff\\ue000-\\ufffd\\U00010000-\\U0010ffff]")
# a figure Excel may count with and still show as it is written: French decimals, thousands by
# blanks; never a code that starts by 0, nor more digits than Excel keeps
_FIGURE = re.compile(r"-?(?:0|[1-9]\d*|[1-9]\d{0,2}(?:[   ]\d{3})+)(?:,(\d+))?", re.ASCII)


def _figure(text: str) -> tuple[str, str] | None:
    """(value, number format) of a cell that is a figure, else None."""
    found = _FIGURE.fullmatch(text)
    if not found or sum(c.isdigit() for c in text) > 15:
        return None
    decimals = len(found[1] or "")
    grouped = bool(re.search(r"[   ]", text))
    value = re.sub(r"[   ]", "", text).replace(",", ".")
    return value, ("#,##0" if grouped else "0") + ("." + "0" * decimals if decimals else "")


def _column(c: int) -> str:
    name = ""
    c += 1
    while c:
        c, rest = divmod(c - 1, 26)
        name = chr(65 + rest) + name
    return name


def xlsx(rows: list) -> bytes:
    """The rows as a workbook of one sheet, « Tableau »."""
    return workbook([("Tableau", rows)])


def workbook(tables: list[tuple[str, list]]) -> bytes:
    """A workbook with a sheet per (name, rows). The names are chosen by the caller, 31 characters
    at most, each one once, never a text of the document (step 86)."""
    from lxml import etree

    def el(parent, tag: str, **attrs):
        return etree.SubElement(parent, f"{{{_MAIN}}}{tag}", {k: str(v) for k, v in attrs.items()})

    def root(tag: str, ns: str = _MAIN, **more):
        return etree.Element(f"{{{ns}}}{tag}", nsmap={None: ns, **more})

    formats: dict[str, int] = {}  # number format -> its rank among the styles, after the two first

    def fill(rows: list):
        sheet = root("worksheet")
        columns = el(sheet, "cols")
        data = el(sheet, "sheetData")
        widths: dict[int, int] = {}
        merges = []
        for r, row in enumerate(rows):
            line = el(data, "row", r=r + 1)
            for c, cell in enumerate(row):
                if cell is None:
                    continue
                at = f"{_column(c)}{r + 1}"
                cs, rs = cell["cs"], min(cell["rs"], len(rows) - r)
                if cs > 1 or rs > 1:
                    merges.append(f"{at}:{_column(c + cs - 1)}{r + rs}")
                text = _BAD_XML.sub("", cell["text"])[:32767]
                if not text:
                    continue
                if cs == 1:
                    widths[c] = max(widths.get(c, 0), max(len(part) for part in text.split("\n")))
                figure = _figure(text)
                if figure:
                    style = formats.setdefault(figure[1], len(formats)) + 2
                    el(el(line, "c", r=at, s=style), "v").text = figure[0]
                else:
                    box = el(line, "c", r=at, s=1 if "\n" in text else 0, t="inlineStr")
                    words = el(el(box, "is"), "t")
                    words.text = text
                    words.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        for c in range(len(rows[0]) if rows else 1):
            el(columns, "col", min=c + 1, max=c + 1, width=min(60, widths.get(c, 8) + 3), customWidth=1)
        if merges:
            holder = el(sheet, "mergeCells", count=len(merges))
            for ref in merges:
                el(holder, "mergeCell", ref=ref)
        return sheet

    sheets = [fill(rows) for _name, rows in tables]

    styles = root("styleSheet")
    if formats:
        holder = el(styles, "numFmts", count=len(formats))
        for code, rank in formats.items():
            el(holder, "numFmt", numFmtId=164 + rank, formatCode=code)
    font = el(el(styles, "fonts", count=1), "font")
    el(font, "sz", val=11)
    el(font, "name", val="Calibri")
    fills = el(styles, "fills", count=2)
    el(el(fills, "fill"), "patternFill", patternType="none")
    el(el(fills, "fill"), "patternFill", patternType="gray125")
    border = el(el(styles, "borders", count=1), "border")
    for side in ("left", "right", "top", "bottom", "diagonal"):
        el(border, side)
    plain = {"numFmtId": 0, "fontId": 0, "fillId": 0, "borderId": 0}
    el(el(styles, "cellStyleXfs", count=1), "xf", **plain)
    cells = el(styles, "cellXfs", count=2 + len(formats))
    el(cells, "xf", **plain, xfId=0)
    wrapped = el(cells, "xf", **plain, xfId=0, applyAlignment=1)
    el(wrapped, "alignment", vertical="top", wrapText=1)
    for rank in formats.values():
        el(cells, "xf", **{**plain, "numFmtId": 164 + rank}, xfId=0, applyNumberFormat=1)
    el(el(styles, "cellStyles", count=1), "cellStyle", name="Normal", xfId=0, builtinId=0)

    book = root("workbook", r=_REL)
    listed = el(book, "sheets")
    for n, (name, _rows) in enumerate(tables, 1):
        el(listed, "sheet", name=name, sheetId=n).set(f"{{{_REL}}}id", f"rId{n}")

    def relations(*targets: tuple[str, str]):
        ns = _PACK + "relationships"
        top = root("Relationships", ns)
        for n, (kind, target) in enumerate(targets):
            etree.SubElement(top, f"{{{ns}}}Relationship",
                             {"Id": f"rId{n + 1}", "Type": f"{_REL}/{kind}", "Target": target})
        return top

    ns = _PACK + "content-types"
    kinds = root("Types", ns)
    for ext, kind in (("rels", "application/vnd.openxmlformats-package.relationships+xml"), ("xml", "application/xml")):
        etree.SubElement(kinds, f"{{{ns}}}Default", {"Extension": ext, "ContentType": kind})
    for part, kind in (("workbook", "sheet.main"), *((f"worksheets/sheet{n + 1}", "worksheet") for n in range(len(sheets))),
                       ("styles", "styles")):
        etree.SubElement(kinds, f"{{{ns}}}Override", {
            "PartName": f"/xl/{part}.xml",
            "ContentType": f"application/vnd.openxmlformats-officedocument.spreadsheetml.{kind}+xml"})

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as pack:
        for name, tree in (
                ("[Content_Types].xml", kinds),
                ("_rels/.rels", relations(("officeDocument", "xl/workbook.xml"))),
                ("xl/workbook.xml", book),
                ("xl/_rels/workbook.xml.rels", relations(
                    *(("worksheet", f"worksheets/sheet{n + 1}.xml") for n in range(len(sheets))),
                    ("styles", "styles.xml"))),
                *((f"xl/worksheets/sheet{n + 1}.xml", sheet) for n, sheet in enumerate(sheets)),
                ("xl/styles.xml", styles)):
            pack.writestr(name, etree.tostring(tree, xml_declaration=True, encoding="UTF-8", standalone=True))
    return out.getvalue()


FORMATS = {"csv": csv_bytes, "xlsx": xlsx}


def _format(kind: Any) -> str:
    if not isinstance(kind, str) or kind not in FORMATS:
        raise DocumentError("invalid_input", f"the format must be one of {', '.join(FORMATS)}")
    return kind


def file_bytes(page_no: Any, index: Any, kind: Any, revision: Any = None) -> bytes:
    return FORMATS[_format(kind)](whole_asked(page_no, index, revision)["rows"])


def save(page_no: Any, index: Any, kind: Any, path: Any, revision: Any = None) -> dict:
    target = selection._target(path, ("." + _format(kind),))  # a bad path is told before the search
    return selection._write(target, file_bytes(page_no, index, kind, revision))
