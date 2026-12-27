"""Scanned pages made editable by the text tools (step 35).

No user interface here: nothing imports fastapi or webview.

Scanned pages
-------------
``is_scanned(page)``: an image covers at least ``COVERAGE`` (80 %) of the page and the page
shows no text of its own. A text layer drawn invisible (render mode 3 or 7, opacity 0, or
covered by an image drawn after it) is no visible text: it is the OCR of a scan. A page
whose visible letters are at most a quarter of its invisible ones is still a scan: those
are the words « Corriger le scan » (step 05) already wrote over it (recipe 35, point 10).
``scanned()`` lists the scanned pages of the open document, kept per revision, all read at once
under the document lock. ``analysis(page)`` is the way of the page (2026-12-17): ``page`` is read
first, then a thread reads the others one by one, taking the document lock for one page at a
time, so the page images, the links and the selection are answered meanwhile; each call says how
far it is. The thread ends with the last page, or as soon as the document has changed.

Make the text editable
----------------------
``start(page, scope)`` converts the displayed page (``scope`` "page") or every scanned page
(``scope`` "all") in a thread, OFF the document lock: the work is done on a copy of the
document (``document.copy_of``), so the page keeps answering (step 31); ``progress()``
says how far it is, ``cancel()`` stops it, and nothing of a cancelled or failed
conversion reaches the document. Once every page is done, the copy replaces the document
as one undoable operation (``LABEL``), provided the document did not change meanwhile
(else the job ends ``stale`` and the document is left as it is).

For each page: the words of its invisible text layer, or of the OCR of step 05 when it has
none (``ocr.ocr_lines_apart``, in a child process: step 84). A rendering of the page as displayed (``_ZOOM`` pixels per point)
gives, for each word, its ink (pixels at least ``ocr._INK`` levels away from the paper
around it), the rectangle to erase (the ink grown while ink touches its edge, never into
another word: ``ocr._Plan._grown``), the colour of the paper around it and of its ink
(the darkest quarter), and the thickness of its strokes. The page then gets one family
(sans: Arial, serif: Times New Roman, typewriter: Courier New), the one whose rendering
of its longest words looks most like their ink; each line one size, from the height of
the ink of its words and the height and depth of their letters in that family; a word is
bold when its strokes are clearly thicker than those of the page.

A word stays in the image, not converted (``low``), when its reading is not trusted: a
letter the family cannot draw or that no text uses, no ink under it, a background that is
no plain paper (a photo, a drawing), or an ink much narrower or wider than the word
written at its size. MuPDF does not give the confidence of Tesseract: these checks stand
for it. Such a word keeps (or gets) its invisible layer, for « Corriger le scan ».

A reader of step 99 (``start(..., reader)``, « rapide » or « poussee ») may read the page instead of the OCR
(``_reader_words``): it gives lines, parted here into words at the blanks of their ink. The invisible layer
already on the page is then not used, and leaves with the words it reads.

Each converted word: its rectangle is erased from the image pixels and painted with its
paper colour (as ``ocr.fix`` does), its invisible layer is removed, and the word is
written visible at the left edge of its ink, on the baseline of its line, in the colour of
its ink (horizontally compressed, never under ``_MIN_TZ`` %, when it would run into the
next word). Checks before the copy is kept: every converted word reads back, visible, on
its place, and no pixel of the page changed outside the converted rectangles (and the new
letters) grown by ``_MARGIN`` points; else the job fails.

Errors are ``DocumentError`` with ``scanedit_...`` codes (``ocr_unavailable`` when a page
needs the OCR and the languages are missing).
"""

from __future__ import annotations

import logging
import math
import statistics
import threading
import time
import unicodedata

import pymupdf

from app.engine import document, fonts, ocr, textedit
from app.engine.document import DocumentError

log = logging.getLogger(__name__)

LABEL = "Rendre le texte modifiable"
COVERAGE = 0.8
_VISIBLE_SHARE = 0.25  # visible letters per invisible letter a scan may hold (point 10)
_ZOOM = ocr._ZOOM  # ocr._Plan._grown and ocr._cells count at this zoom
_CHECK_ZOOM = 2
_MARGIN = 2.0
_MIN_TZ = 60.0
_GRID = 24  # samples per side of the coverage of a page by its images
_RING_PAPER = 0.35  # least share of the ring around a word that must be paper
_RING_STD = 14.0  # greatest spread (levels) of that paper
_WIDTH_RATIO = (0.5, 2.0)  # ink width / written width a trusted word lies between
_SHAPE_RATIO = (0.6, 1.7)  # the same at the height of its own ink (0.86 to 1.34 on right readings)
_NARROW = set("iIljt1fr.,:;'’|!")  # letters whose width changes most from a font to another
_FAMILIES = ("sans", "serif", "mono")
_FLAGS = {"sans": 0, "serif": fonts.FLAG_SERIF, "mono": fonts.FLAG_MONO}
_PUNCT = set(".,;:!?'\"«»()[]-/%€$&@°+*=#…’‘“”–—_<>")


def _refuse(code: str, detail: str, status: int = 422, **extra) -> DocumentError:
    return DocumentError(code, detail, status=status, **extra)


# ---- scanned pages ---------------------------------------------------------------------

_TEXT_ENTRIES = ocr._TEXT_ENTRIES
_IMAGE_ENTRIES = ocr._IMAGE_ENTRIES


def _coverage(page: pymupdf.Page) -> float:
    """Share of the page (unrotated, as ``get_image_info``) its images cover, sampled.

    Step 39: the samples and the rectangles are compared as single precision numbers
    (``ocr.inside``), the test MuPDF makes, without a PyMuPDF point built per sample."""
    images = [ocr.rect32(i["bbox"]) for i in page.get_image_info()]
    if not images:
        return 0.0
    r = textedit.page_space(page).rect
    if r.is_empty:
        return 0.0
    xs = [ocr.f32(r.x0 + (j + 0.5) * r.width / _GRID) for j in range(_GRID)]
    hit = 0
    for i in range(_GRID):
        y = ocr.f32(r.y0 + (i + 0.5) * r.height / _GRID)
        rows = [im for im in images if im[1] <= y < im[3]]
        if rows:
            hit += sum(1 for x in xs if any(im[0] <= x < im[2] for im in rows))
    return hit / (_GRID * _GRID)


def _letters(page: pymupdf.Page) -> tuple:
    """(visible, invisible) letters of the page content, spaces left out.

    ``get_texttrace`` also reads the appearance of the annotations and form fields (a comment, a
    filled field on a scan, B05): on a page that has some, only the letters drawn at the origin of
    a letter of the content alone (``textedit._text``) count."""
    visible = hidden = 0
    shown = []
    content = None
    if page.first_annot is not None or page.first_widget is not None:
        content = {(round(c["origin"][0], 1), round(c["origin"][1], 1))
                   for b in textedit._text(page, "rawdict")["blocks"] for ln in b.get("lines", [])
                   for sp in ln["spans"] for c in sp["chars"]}
    for s in page.get_texttrace():
        n = sum(1 for c in s["chars"] if not textedit._is_space(chr(c[0]))
                and (content is None or (round(c[2][0], 1), round(c[2][1], 1)) in content))
        if not n:
            continue
        if s["type"] == 3 or s["opacity"] == 0:
            hidden += n
        else:
            visible += n
            shown.append((s, n))
    if visible:
        # a text layer under the image of the scan (drawn before it) is no visible text
        # (the last image without a mask over its centre comes after the last text there). A page
        # may hold thousands of texts (each leader dot of a table of contents is one): the entries
        # are read once, as plain numbers (ocr.inside), and the texts only from that image on.
        log = [(kind, ocr.rect32(r)) for kind, r in page.get_bboxlog()]
        masked = [i["bbox"] for i in page.get_image_info() if i.get("has-mask")]
        images = [(k, r) for k, (kind, r) in enumerate(log) if kind in _IMAGE_ENTRIES
                  and not any(all(abs(a - b) < 1 for a, b in zip(m, r)) for m in masked)]

        def covered(centre) -> bool:
            x, y = ocr.f32(centre.x), ocr.f32(centre.y)
            over = next((k for k, r in reversed(images) if ocr.inside(x, y, r)), None)
            return over is not None and not any(
                kind in _TEXT_ENTRIES and ocr.inside(x, y, r) for kind, r in log[over + 1:])
        for s, n in shown:
            b = pymupdf.Rect(s["bbox"])
            if covered((b.tl + b.br) / 2):
                visible -= n
                hidden += n
    return visible, hidden


def is_scanned(page: pymupdf.Page) -> bool:
    """Is ``page`` a scanned page (see the module contract)?"""
    if _coverage(page) < COVERAGE:
        return False
    visible, hidden = _letters(page)
    return visible == 0 or visible <= _VISIBLE_SHARE * hidden


_cache: dict = {}  # {revision: {page: what _judge says}}, the current revision only; document lock
_reader: tuple | None = None  # (revision, thread) of the pages read in the background; same lock
_wanted = 0  # the page asked for last: the thread goes on from there
_PAUSE = 0.002  # s between two pages of the thread: the calls that wait for the lock take it
_AT_ONCE = 0.1  # s a call of ``analysis`` waits for the thread: a short document is told whole


def _read() -> tuple:
    """(revision, pages read) of the open document. Under the document lock."""
    rev = document.info()["revision"]
    if rev not in _cache:
        _cache.clear()
        _cache[rev] = {}
    return rev, _cache[rev]


def _judge(doc: pymupdf.Document, read: dict, n: int) -> str:
    """What the page ``n`` is, read once per revision: a scan whose text is recognised ("read") or
    not ("image"), or no scan (empty). Under the document lock."""
    if n not in read:
        try:
            scan = is_scanned(doc[n])
            read[n] = "" if not scan else "read" if textedit._text(doc[n]).strip() else "image"
        except Exception as exc:  # noqa: BLE001  a broken page is no scan, the others are read
            log.warning("page %d not read for scans: %s: %s", n, type(exc).__name__, exc)
            read[n] = ""
    return read[n]


def scanned() -> dict:
    """``{revision, pages}``: the scanned pages of the open document (0 based)."""
    with document.locked() as doc:
        rev, read = _read()
        return {"revision": rev, "pages": [n for n in range(doc.page_count) if _judge(doc, read, n)]}


def _read_on(revision: int) -> None:
    """The thread of ``analysis``: the pages not read yet, from ``_wanted`` on, one per lock."""
    while True:
        try:
            with document.reading(), document.locked() as doc:
                rev, read = _read()
                count = doc.page_count
                n = next((k % count for k in range(_wanted, _wanted + count) if k % count not in read), None)
                if rev != revision or n is None:
                    return
                _judge(doc, read, n)
        except DocumentError:  # closed meanwhile
            return
        time.sleep(_PAUSE)


def analysis(page_no=None) -> dict:
    """``{revision, total, done, pages, read}``: the scanned pages found so far, and those of them
    whose text is recognised; ``page_no`` read first when given, the others by a thread started
    here when it does not run yet."""
    global _reader, _wanted
    with document.reading(), document.locked() as doc:
        rev, read = _read()
        if page_no is not None:
            if isinstance(page_no, bool) or not isinstance(page_no, int) or not 0 <= page_no < doc.page_count:
                raise _refuse("scanedit_bad_request", f"no page {page_no!r}")
            _wanted = page_no
            _judge(doc, read, page_no)
        reader = None
        if len(read) < doc.page_count:
            if _reader is None or _reader[0] != rev or not _reader[1].is_alive():
                _reader = (rev, threading.Thread(target=_read_on, args=(rev,), name="scans", daemon=True))
                _reader[1].start()
            reader = _reader[1]
    if reader is not None:
        reader.join(_AT_ONCE)
    with document.locked() as doc:
        rev, read = _read()
        return {"revision": rev, "total": doc.page_count, "done": len(read),
                "pages": sorted(n for n, scan in read.items() if scan),
                "read": sorted(n for n, scan in read.items() if scan == "read")}


# ---- the words of a page ----------------------------------------------------------------

class _Word:
    __slots__ = ("rect", "text", "line", "layer", "low", "why", "erase", "paper", "ink", "accent",
                 "left", "top", "right", "bottom", "stroke", "size", "baseline", "bold", "tz",
                 "plan", "mask", "layer_rect", "own", "row", "sure")

    def __init__(self, rect, text, line, layer, layer_rect=None):
        self.rect = pymupdf.Rect(rect)  # displayed page
        self.text = text
        self.line = self.row = line  # row: the line of the reading; line: as parted by _split_lines
        self.layer = layer  # True: a word of an invisible layer already on the page
        self.layer_rect = layer_rect  # unrotated rectangle of that layer word
        self.sure = False  # read by a reader sure of each letter: a code may be written
        self.low = False
        self.why = ""
        self.left = self.right = self.erase = None
        self.accent = False
        self.tz = 100.0
        self.bold = False


def _content_words(page: pymupdf.Page) -> tuple:
    """(visible words, invisible layer words) of the page content: lists of ``_Word``."""
    space = textedit.page_space(page)
    raw = textedit._text(page, "rawdict")
    inkless = ocr._inkless(page)
    visible, layer = [], []
    for b, block in enumerate(raw["blocks"]):
        for n, line in enumerate(block.get("lines", [])):
            current: list = []

            def flush():
                if not current:
                    return
                rect = pymupdf.Rect(current[0]["bbox"])
                for ch in current[1:]:
                    rect |= pymupdf.Rect(ch["bbox"])
                text = unicodedata.normalize("NFC", "".join(ch["c"] for ch in current))
                hidden = any(inkless(ch, (pymupdf.Rect(ch["bbox"]).tl + pymupdf.Rect(ch["bbox"]).br) / 2)
                             for ch in current)
                w = _Word(space.shown(rect), text, (b, n), hidden, rect)
                (layer if hidden else visible).append(w)
                current.clear()

            for span in line["spans"]:
                for ch in span["chars"]:
                    if textedit._is_space(ch["c"]):
                        flush()
                    else:
                        current.append(ch)
            flush()
    return visible, layer


def _plausible(text: str) -> bool:
    """A reading that looks like a word: letters, digits and common signs only, at least one
    letter or digit in a word of two signs or more, no sign repeated four times in a row."""
    if not text:
        return False
    for c in text:
        if not (c.isalnum() or c in _PUNCT):
            return False
    if len(text) >= 2 and not any(c.isalnum() for c in text):
        return False
    run = 1
    for a, b in zip(text, text[1:]):
        run = run + 1 if a == b else 1
        if run >= 4 and not a.isdigit():
            return False
    return True


_ALIKE = set("0O1Il")  # letters and digits the OCR takes for each other


def _code(text: str) -> bool:
    """A reference made of capitals and digits (an ISIN, a file number) holding signs the OCR takes for
    each other: nothing in it tells a 0 from an O, and one wrong sign makes it another reference."""
    signs = [c for c in text if c not in "-/_"]
    return (all(c.isalnum() for c in signs) and len(signs) >= 6 and sum(c.isdigit() for c in signs) >= 3 and any(c.isalpha() for c in signs)
            and not any(c.islower() and c != "l" for c in signs) and any(c in _ALIKE for c in signs))


# ---- the OCR of a page ------------------------------------------------------------------------

_RULE_ACROSS = 0.5  # inches: a dark run at least that long across is a rule, never a letter
_RULE_DOWN = 0.85  # inches: down the page (the stem of a letter of 60 points is shorter)


_DARK_GROUND = 110  # grey level under which the mean round a pixel is a dark ground


def _local_mean(arr, size: int):
    """Mean of ``arr`` over the square of side ``size`` round each pixel (integral image)."""
    import numpy as np

    h = size // 2
    pad = np.pad(arr.astype(np.int64), ((h + 1, h), (h + 1, h)), mode="edge")
    s = pad.cumsum(axis=0).cumsum(axis=1)
    total = s[size:, size:] - s[:-size, size:] - s[size:, :-size] + s[:-size, :-size]
    return total[:arr.shape[0], :arr.shape[1]] / (size * size)


def _long_runs(dark, length: int):
    """Mask of the runs of ``dark`` (along axis 1) at least ``length`` long."""
    import numpy as np

    out = np.zeros_like(dark)
    padded = np.zeros((dark.shape[0], dark.shape[1] + 2), dtype=np.int8)
    padded[:, 1:-1] = dark
    edges = np.diff(padded, axis=1)
    for i in np.nonzero((edges == 1).any(axis=1))[0]:
        starts = np.nonzero(edges[i] == 1)[0]
        ends = np.nonzero(edges[i] == -1)[0]
        for s, e in zip(starts, ends):
            if e - s >= length:
                out[i, s:e] = True
    return out


_SIDE_GAP = 2.4  # points: widest blank between two letters of a writing that runs up or down the page
_SIDE_WIDTH = (3.0, 14.0)  # points: height of the letters of such a writing, seen across the page
_SIDE_LONG = 3.0  # least length of such a writing, in heights of its letters


def _sideways(dark, scale: float) -> list:
    """The boxes (x0, y0, x1, y1, in pixels) of the writings that run up or down an upright page (the
    reference in the margin of a statement) in ``dark``, a mask of its ink at ``scale`` pixels per
    point: letters piled close to each other in a narrow column with nothing beside them. Read
    with the lines of the page, they give signs of no meaning and stretch the boxes of those lines."""
    import cv2
    import numpy as np

    ink = dark.astype(np.uint8)
    tall, hair = (int(v * scale / 2) * 2 + 1 for v in (_SIDE_GAP, 0.5))  # odd: an even one moves the marks
    # letters joined down the page over the gaps of such a writing, and across over a hair
    joined = cv2.morphologyEx(np.pad(ink, tall), cv2.MORPH_CLOSE, np.ones((tall, hair), np.uint8))
    joined = joined[tall:-tall, tall:-tall]
    out = []
    count, _names, stats, _middles = cv2.connectedComponentsWithStats(joined, connectivity=8)
    for x, y, w, h, _area in stats[1:count]:
        if not _SIDE_WIDTH[0] * scale <= w <= _SIDE_WIDTH[1] * scale or h < _SIDE_LONG * w:
            continue
        rows = ink[y:y + h, x:x + w].any(axis=1)
        runs = _runs_of(rows)
        gaps = [b[0] - a[1] for a, b in zip(runs, runs[1:])]
        tallest = statistics.median(b - a for a, b in runs)
        # lines of text piled up part further from each other than the letters of a word
        if len(runs) < 4 or tallest > 1.5 * w or statistics.median(gaps) > 0.45 * tallest:
            continue
        side = max(int(round(1.5 * scale)), 1)
        if ink[y:y + h, max(x - side, 0):x].any() or ink[y:y + h, x + w:x + w + side].any():
            continue
        out.append([int(x), int(y), int(x + w), int(y + h)])
    # its short words, too short to be told alone (« 4 » in « 4 modeledoc 507 »), in the same column
    for box in out:
        wide = box[2] - box[0]
        for x, y, w, h, _area in sorted(stats[1:count].tolist(), key=lambda s: abs(s[1] - box[1])):
            near = max(y - box[3], box[1] - (y + h))
            if 0 <= near <= 1.2 * wide and x >= box[0] - scale and x + w <= box[2] + scale:
                box[:] = min(box[0], x), min(box[1], y), max(box[2], x + w), max(box[3], y + h)
    return [tuple(b) for b in out]


def _without_rules(pix: pymupdf.Pixmap) -> pymupdf.Pixmap:
    """The rendering read by the OCR, its rules (table borders, lines) painted with the paper:
    Tesseract takes a table with its rules for a picture and reads few of its words. The writings
    that run sideways (``_sideways``) are painted too. Only what the OCR reads changes, never the page."""
    import numpy as np

    gray = pymupdf.Pixmap(pymupdf.csGRAY, pix) if pix.n != 1 or pix.alpha else pix
    arr = np.frombuffer(gray.samples, dtype=np.uint8).reshape(gray.height, gray.stride)[:, :gray.width].copy()
    # light letters on a dark band (a title on a coloured box) turned dark on light: Tesseract
    # reads dark letters only
    dpi = min(max(pix.xres, ocr.MIN_DPI), ocr.DPI)  # less than DPI for a very large page
    dark_ground = _local_mean(arr, int(0.2 * dpi)) < _DARK_GROUND
    if dark_ground.any():
        arr[dark_ground] = 255 - arr[dark_ground]
    paper = int(np.median(arr))
    dark = arr < paper - 2 * ocr._INK
    rules = _long_runs(dark, int(_RULE_ACROSS * dpi)) | _long_runs(dark.T, int(_RULE_DOWN * dpi)).T
    beside = _sideways(dark & ~rules, dpi / 72)
    if not rules.any() and not beside:
        return gray
    grown = rules.copy()
    grown[1:, :] |= rules[:-1, :]
    grown[:-1, :] |= rules[1:, :]
    grown[:, 1:] |= rules[:, :-1]
    grown[:, :-1] |= rules[:, 1:]
    arr[grown] = paper
    for x0, y0, x1, y1 in beside:
        arr[max(y0 - 2, 0):y1 + 2, max(x0 - 2, 0):x1 + 2] = paper
    return pymupdf.Pixmap(pymupdf.csGRAY, gray.width, gray.height, arr.tobytes(), False)


# ---- letters of the replacement fonts -------------------------------------------------------

_plans: dict = {}
_extents: dict = {}


def _font_plan(family: str, bold: bool) -> fonts.FontPlan:
    """The replacement font of ``family`` (``fonts.replacement``), built once."""
    key = (family, bold)
    if key not in _plans:
        flags = _FLAGS[family] | (fonts.FLAG_BOLD if bold else 0)
        _plans[key] = fonts.replacement("a", flags)
    return _plans[key]


def _draws(plan: fonts.FontPlan, text: str) -> bool:
    if plan.kind == "buffer":
        return all(plan.font.has_glyph(ord(c)) for c in text)
    try:
        text.encode("cp1252")
    except UnicodeEncodeError:
        return False
    return all(plan.font.has_glyph(ord(c)) for c in text)


def _extent(family: str, c: str) -> tuple:
    """(left, above, below) of the ink of ``c`` at size 1 in the regular font of ``family``."""
    key = (family, c)
    if key not in _extents:
        _extents[key] = ocr._ink_extent(c, _font_plan(family, False))
    return _extents[key]


def _word_extent(family: str, text: str) -> tuple:
    marks = [_extent(family, c) for c in text]
    return marks[0][0], max(m[1] for m in marks), max(m[2] for m in marks)


def _mask_of(text: str, family: str, bold: bool, height: int):
    """Ink of ``text`` in that font, cropped to its ink and scaled to ``height`` rows."""
    import numpy as np

    plan = _font_plan(family, bold)
    size = 60.0
    tmp = pymupdf.open()
    try:
        page = tmp.new_page(width=20 + plan.width(text, size) * 1.2 + 20, height=size * 2)
        if plan.kind == "buffer":
            page.insert_font(fontname="F0", fontbuffer=plan.buffer)
            name = "F0"
        else:
            name = plan.code
        page.insert_text((20, size * 1.4), text, fontsize=size, fontname=name)
        pix = page.get_pixmap(colorspace=pymupdf.csGRAY, alpha=False)
        arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.stride)[:, :pix.width]
    finally:
        tmp.close()
    ink = arr < 128
    return _crop_scaled(ink, height)


def _crop_scaled(ink, height: int):
    """``ink`` cropped to its ink and scaled (nearest) to ``height`` rows; None when empty."""
    import numpy as np

    rows = np.nonzero(ink.any(axis=1))[0]
    cols = np.nonzero(ink.any(axis=0))[0]
    if not len(rows):
        return None
    ink = ink[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]
    width = max(1, round(height * ink.shape[1] / ink.shape[0]))
    ri = (np.arange(height) * ink.shape[0] / height).astype(int)
    ci = (np.arange(width) * ink.shape[1] / width).astype(int)
    return ink[ri][:, ci]


def _likeness(a, b) -> float:
    """How much two ink masks look alike: their overlap on a common width, less the
    log of the ratio of their widths (a font much wider or narrower than the scan)."""
    import numpy as np

    if a is None or b is None:
        return -9.0
    w = min(a.shape[1], b.shape[1])
    ca = (np.arange(w) * a.shape[1] / w).astype(int)
    cb = (np.arange(w) * b.shape[1] / w).astype(int)
    x, y = a[:, ca], b[:, cb]
    union = (x | y).sum()
    overlap = (x & y).sum() / union if union else 0.0
    return float(overlap) - abs(math.log(a.shape[1] / b.shape[1]))


def _stroke(ink) -> float:
    """Mean thickness (pixels) of the strokes of a mask: twice its area over its edge."""
    import numpy as np

    area = int(ink.sum())
    if not area:
        return 0.0
    pad = np.pad(ink, 1)
    inner = pad[1:-1, 1:-1] & pad[:-2, 1:-1] & pad[2:, 1:-1] & pad[1:-1, :-2] & pad[1:-1, 2:]
    edge = area - int(inner.sum())
    return 2.0 * area / max(edge, 1)


# ---- the plan of a page ----------------------------------------------------------------------

def _render(page: pymupdf.Page, zoom: float):
    import numpy as np

    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), colorspace=pymupdf.csRGB,
                          alpha=False, annots=False)
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.stride)
    return arr[:, :pix.width * 3].reshape(pix.height, pix.width, 3), pymupdf.IRect(pix.irect)


def _runs_of(rows) -> list:
    import numpy as np

    marked = np.nonzero(rows)[0]
    runs = []
    start = prev = marked[0]
    for i in marked[1:]:
        if i != prev + 1:
            runs.append((start, prev + 1))
            start = i
        prev = i
    runs.append((start, prev + 1))
    return runs


def _band_main(rows) -> tuple:
    """The run of rows holding the most ink."""
    return max(_runs_of(rows), key=lambda r: rows[r[0]:r[1]].sum())


_STACKED = set(":;=!?")  # signs made of marks one above the other, of like size


def _band_stacked(rows) -> tuple:
    """The rows of a sign of ``_STACKED``: the run with most ink and the nearest run above or
    under it, within three times its height (``_band`` takes a mark of like size for another line)."""
    runs = _runs_of(rows)
    main = max(runs, key=lambda r: rows[r[0]:r[1]].sum())
    height = main[1] - main[0]
    near = [r for r in runs if r != main and min(abs(r[0] - main[1]), abs(main[0] - r[1])) <= 3 * height]
    if not near:
        return main
    other = min(near, key=lambda r: min(abs(r[0] - main[1]), abs(main[0] - r[1])))
    return min(main[0], other[0]), max(main[1], other[1])


def _band(rows) -> tuple:
    """(first, last + 1) of the rows of a word's own line among the rows holding ink: the
    run of rows with the most ink, with the small runs just above or under it (accents,
    dots); the ascenders and descenders of the lines around, which an OCR box of a whole
    line height takes in, are left out."""
    runs = _runs_of(rows)
    main = max(runs, key=lambda r: rows[r[0]:r[1]].sum())
    lo, hi = main
    height = hi - lo
    for r0, r1 in sorted(runs, key=lambda r: r[0]):
        if r1 <= lo and lo - r1 <= max(2, 0.3 * height) and r1 - r0 <= 0.6 * height:
            lo = min(lo, r0)
        elif r0 >= hi and r0 - hi <= max(2, 0.3 * height) and r1 - r0 <= 0.6 * height:
            hi = max(hi, r1)
    return lo, hi


def _own_ink(ink, above, below):
    """``ink`` (the mask of an OCR box) without the ends of the letters of the lines above and under
    it: a small run of rows at an edge of the box, whose ink goes on in ``above`` or ``below`` (the
    rows of the page next to the box) and makes there a mark too tall for an accent or a dot. An OCR
    box as tall as its line and a half takes the descenders of a line and the capitals of the next."""
    import numpy as np

    ink = ink.copy()
    for turned in (False, True):
        inner, outer = (ink[::-1], below) if turned else (ink, above[::-1])  # row 0: the edge
        if not inner[0].any():
            continue
        runs = _runs_of(inner.any(axis=1))
        main = max(runs, key=lambda r: inner[r[0]:r[1]].sum())
        first = runs[0]
        if first == main:
            continue

        def follow(rows, start):
            seen, deep = start, 0
            for row in rows:
                wide = seen.copy()
                wide[1:] |= seen[:-1]
                wide[:-1] |= seen[1:]
                seen = row & wide
                if not seen.any():
                    break
                deep += 1
            return deep

        # one mark after the other: an accent of the word may lie beside the end of a letter
        cols = np.nonzero(inner[first[0]:first[1]].any(axis=0))[0]
        parts = np.split(cols, np.nonzero(np.diff(cols) > 1)[0] + 1)
        for part in parts:
            a, b = part[0], part[-1] + 1
            start = np.zeros(ink.shape[1], dtype=bool)
            start[a:b] = inner[0, a:b]
            if start.any() and first[1] - first[0] + follow(outer, start) > 0.6 * (main[1] - main[0]):
                inner[first[0]:first[1], a:b] = False
    return ink


def _locate(word: _Word, arr, irect, page_rect) -> None:
    """The ink of ``word`` in its OCR box: ``left``, ``top``, ``right``, ``bottom``."""
    import numpy as np

    r = word.rect & page_rect
    i0, i1, j0, j1 = ocr._cells(r, irect)
    if i1 <= i0 or j1 <= j0:
        word.low, word.why = True, "no_ink"
        return
    sub = arr[i0:i1, j0:j1].astype(np.int16)
    # the paper: the most frequent light level of the box and of a margin round it
    reach = 0.5 * r.height
    m0, m1, n0, n1 = ocr._cells(pymupdf.Rect(r.x0 - reach, r.y0 - reach, r.x1 + reach, r.y1 + reach)
                                & page_rect, irect)
    paper = np.median(arr[m0:m1, n0:n1].reshape(-1, 3), axis=0)
    ink = np.abs(sub - paper).max(axis=2) > ocr._INK
    if not ink.any():
        word.low, word.why = True, "no_ink"
        return
    span = i1 - i0
    around = [np.abs(arr[a:b, j0:j1].astype(np.int16) - paper).max(axis=2) > ocr._INK
              for a, b in ((max(i0 - span, 0), i0), (i1, i1 + span))]
    own = _own_ink(ink, *around)
    if own.any():
        ink = own
    stacked = bool(word.text) and set(word.text) <= _STACKED
    lo, hi = (_band_stacked if stacked else _band)(ink.sum(axis=1))
    main = _band_main(ink.sum(axis=1))
    # a mark over the letters, apart from them (Tesseract reads the French « à » as « a »)
    word.accent = lo < main[0]
    cols = np.nonzero(ink[lo:hi].any(axis=0))[0]
    word.left = (irect.x0 + j0 + cols[0]) / _ZOOM
    word.right = (irect.x0 + j0 + cols[-1] + 1) / _ZOOM
    word.top = (irect.y0 + i0 + lo) / _ZOOM
    word.bottom = (irect.y0 + i0 + hi) / _ZOOM


def _box(word: _Word) -> pymupdf.Rect:
    return pymupdf.Rect(word.left, word.top, word.right, word.bottom)


def _paper_round(sub, sirect, rect, halo):
    """(is plain paper, its colour) round ``rect``: the ring ``_MARGIN`` points wide round it,
    letters left out, must be mostly paper of an even colour (no photo, no drawing)."""
    import numpy as np

    ring = np.zeros(halo.shape, dtype=bool)
    g0, g1, h0, h1 = ocr._cells(rect + (-_MARGIN, -_MARGIN, _MARGIN, _MARGIN), sirect)
    ring[g0:g1, h0:h1] = True
    e0, e1, f0, f1 = ocr._cells(rect, sirect)
    ring[e0:e1, f0:f1] = False
    total = int(ring.sum())
    ring &= ~halo
    if not total or ring.sum() < _RING_PAPER * total:
        return False, None
    if float(sub[ring].mean(axis=1).std()) > _RING_STD:
        return False, None
    return True, np.median(sub[ring], axis=0)


def _measure(word: _Word, arr, irect, others: list, page_rect) -> None:
    """Rectangle to erase, paper, ink colour and strokes of ``word`` (see the module), from
    its ink (``_locate``); ``others``: the ink of every other word of the page."""
    import numpy as np

    box = _box(word)
    reach = 0.5 * box.height
    clip = pymupdf.Rect(box.x0 - reach, box.y0 - reach, box.x1 + reach, box.y1 + reach) & page_rect
    i0, i1, j0, j1 = ocr._cells(clip, irect)
    sub = arr[i0:i1, j0:j1].astype(np.int16)
    sirect = pymupdf.IRect(irect.x0 + j0, irect.y0 + i0, irect.x0 + j1, irect.y0 + i1)
    # paper: the median of the margin round the box, ink left out
    outside = np.ones(sub.shape[:2], dtype=bool)
    a0, a1, b0, b1 = ocr._cells(box, sirect)
    outside[a0:a1, b0:b1] = False
    paper0 = np.median(sub[outside], axis=0) if outside.any() else np.median(sub.reshape(-1, 3), axis=0)
    diff = np.abs(sub - paper0).max(axis=2)
    halo = diff > ocr._HALO
    # a reading in a photo or a drawing first: it is no word at all, crowded or not
    if not _paper_round(sub, sirect, box, halo)[0]:
        word.low, word.why = True, "background"
        return
    near = [o for o in others if o.intersects(clip)]
    for o in near:
        common = o & box
        if common.is_empty:
            continue
        # a sliver shared with a neighbour (the edges of two letters, of two tight lines): the box
        # gives it up on that side; a real overlap leaves the word in the image
        if common.width * common.height > _SHARED * min(o.width * o.height, box.width * box.height):
            word.low, word.why = True, "crowded"
            return
        if common.width > common.height:  # a word of the line above or under
            if (o.y0 + o.y1) / 2 >= (box.y0 + box.y1) / 2:
                box.y1 = min(box.y1, o.y0)
            else:
                box.y0 = max(box.y0, o.y1)
        elif (o.x0 + o.x1) / 2 >= (box.x0 + box.x1) / 2:
            box.x1 = min(box.x1, o.x0)
        else:
            box.x0 = max(box.x0, o.x1)
        if box.is_empty:
            word.low, word.why = True, "crowded"
            return
    inside = np.zeros(sub.shape[:2], dtype=bool)
    a0, a1, b0, b1 = ocr._cells(box, sirect)
    inside[a0:a1, b0:b1] = True
    ink = inside & (diff > ocr._INK)
    if not ink.any():
        word.low, word.why = True, "no_ink"
        return
    rows = np.nonzero(ink.any(axis=1))[0]
    cols = np.nonzero(ink.any(axis=0))[0]
    # up and down, the edge of the letters only: further lies the ink of the tight lines around
    edge = max(1.0, 0.1 * box.height)
    grown = pymupdf.Rect(clip.x0, max(clip.y0, box.y0 - edge), clip.x1, min(clip.y1, box.y1 + edge))
    word.erase = ocr._Plan._grown(box, grown, halo, sirect, near)
    plain, paper = _paper_round(sub, sirect, word.erase, halo)
    if not plain:
        word.low, word.why = True, "background"
        return
    if _mixed_inks(sub, ink, paper):
        word.low, word.why = True, "mixed"
        return
    word.paper = tuple(float(v) / 255 for v in paper)
    strong = ink & (diff >= np.percentile(diff[ink], 75))
    word.ink = tuple(float(v) / 255 for v in sub[strong].mean(axis=0))
    word.mask = ink[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]
    word.stroke = _stroke(word.mask) / _ZOOM


def _choose_family(words: list) -> str:
    """The family whose rendering of the longest trusted words looks most like their ink."""
    sample = sorted((w for w in words if not w.low and len(w.text) >= 4 and w.text.isalpha()),
                    key=lambda w: -len(w.text))[:12]
    if not sample:
        return "sans"
    best, score = "sans", -1e9
    for family in _FAMILIES:
        plan = _font_plan(family, False)
        marks = []
        for w in sample:
            if not _draws(plan, w.text):
                continue
            scan = _crop_scaled(w.mask, 32)
            marks.append(_likeness(scan, _mask_of(w.text, family, False, 32)))
        if marks and statistics.mean(marks) > score:
            best, score = family, statistics.mean(marks)
    return best


# French words the OCR reads without their accent, the ink showing one over the letters
_ACCENTED = {"a": "à", "A": "À", "ou": "où"}
_COLUMN_GAP = 2.0  # heights of letters: a wider gap in a line of the OCR parts two columns
_SHARED = 0.1  # share of the smaller ink box two words may overlap by (letter edges)
_LAYER_KEPT = ("crowded", "width", "glyph", "mixed", "size", "readback", "code")  # words left in the image that keep a reading
_GAP = 0.25  # of the size: least gap written between a word and the next on its height
_SIDEWAYS = 0.4  # share of words of 4 signs or more read taller than wide on a page read sideways (0.57 measured, 0.13 at most upright)
_MIN_TRUSTED = 0.4  # share of trusted readings under which a page is left as it is
_COVERED = 0.05  # share of a word of a line left in the image that a word written may repaint
_LOST_LINE = 0.3  # share of words of a line that could not be placed above which it stays in the image
_TRIALS = 3  # trials of a page on a copy, each leaving out the words that did not read back
_MIXED_OFF = 60.0  # levels away from the paper-to-ink line that make a second ink
_MIXED_SHARE = 0.15  # share of such pixels in a word that make it two inks
_SIGN_SIZE = 1.6  # a sign alone that much larger than the words of the page is a picture
_FLAT = set("-–—_.,'’=~")  # signs whose thickness tells nothing of their size
_SIZE_OFF = 0.35  # a word whose letters are that much larger or smaller than its line's


def _split_lines(words: list) -> None:
    """Give each word the line it lies on (``line``): the words are taken in the order of
    the OCR (or of the layer), a word staying on the line of the previous one when it lies
    after it across and their inks overlap down the page by at least 40 % of the smaller
    (the numbers of lines of MuPDF part a line at each wide space, and a tilted line drifts
    from one end to the other). A line is then parted where a gap wider than
    ``_COLUMN_GAP`` heights of its letters lies between two words: Tesseract reads two
    columns side by side as single lines."""
    def box(w):
        return _box(w) if w.left is not None else w.rect

    lines: list = []
    for w in words:
        if w.low and w.left is None:
            w.line = ("alone", id(w))
            continue
        if lines:
            prev = box(lines[-1][-1])
            cur = box(w)
            overlap = min(prev.y1, cur.y1) - max(prev.y0, cur.y0)
            if overlap >= 0.4 * min(prev.height, cur.height) and cur.x0 >= prev.x1 - 0.5 * cur.height:
                lines[-1].append(w)
                continue
        lines.append([w])
    for n, line in enumerate(lines):
        height = statistics.median(box(w).height for w in line)
        parts: list = [[]]
        prev = None
        for w in line:
            if prev is not None and box(w).x0 - prev > _COLUMN_GAP * height:
                parts.append([])
            parts[-1].append(w)
            prev = box(w).x1
        # the cells of a table row (a word or two each) stay one line, read across; only
        # parts of three words or more on both sides of a gap are columns
        merged = [parts[0]]
        for p in parts[1:]:
            if len(merged[-1]) >= 3 and len(p) >= 3:
                merged.append(p)
            else:
                merged[-1] = merged[-1] + p
        for k, p in enumerate(merged):
            for w in p:
                w.line = (n, k)


def _reading_order(words: list) -> list:
    """``words`` in reading order: the parts of lines (``_split_lines``) gathered in columns,
    a part joining the column whose last part lies just above it and overlaps it across,
    the columns read one after the other, each from top to bottom."""
    parts: dict = {}
    for w in words:
        parts.setdefault(w.line, []).append(w)
    boxes = []
    for key, ws in parts.items():
        r = pymupdf.Rect(ws[0].erase if ws[0].erase is not None else ws[0].rect)
        for w in ws[1:]:
            r |= w.erase if w.erase is not None else w.rect
        boxes.append((r, key))
    boxes.sort(key=lambda b: (b[0].y0, b[0].x0))
    columns: list = []  # [first box, last box, keys]
    for r, key in boxes:
        home = None
        for col in columns:
            last = col[1]
            overlap = min(last.x1, r.x1) - max(last.x0, r.x0)
            if overlap > 0.5 * min(last.width, r.width) and r.y0 - last.y1 < 3 * max(r.height, 1):
                home = col
                break
        if home is None:
            columns.append([r, r, [key]])
        else:
            home[1] = r
            home[2].append(key)
    out = []
    for col in columns:
        for key in col[2]:
            out.extend(sorted(parts[key], key=lambda w: w.rect.x0))
    return out


def _drop_fragments(words: list) -> None:
    """Of two located words whose inks overlap by more than ``_SHARED`` of the smaller, the
    smaller is a fragment the OCR read twice (a sign of a ghost line over a real one) when its
    ink is less than half the other's: it is left out (``fragment``), and the other kept.
    Two words of like size that overlap are both left in the image (``crowded``)."""
    located = [w for w in words if w.left is not None and not w.low]
    located.sort(key=lambda w: w.left)
    for i, a in enumerate(located):
        ra = _box(a)
        for b in located[i + 1:]:
            rb = _box(b)
            if rb.x0 >= ra.x1:
                break
            common = ra & rb
            if common.is_empty:
                continue
            area_a, area_b = ra.width * ra.height, rb.width * rb.height
            if common.width * common.height <= _SHARED * min(area_a, area_b):
                continue
            # two words of two lines whose inks touch (tight lines at 150 dpi: the ink of one takes
            # the descenders of the line above): no double reading, the gap is shared between them
            ca, cb = (a.rect.y0 + a.rect.y1) / 2, (b.rect.y0 + b.rect.y1) / 2
            if abs(ca - cb) > 0.5 * min(a.rect.height, b.rect.height):
                upper, lower = (a, b) if ca < cb else (b, a)
                cut = (max(upper.top, lower.top) + min(upper.bottom, lower.bottom)) / 2
                upper.bottom = max(min(upper.bottom, cut), upper.top + 0.5)
                lower.top = min(max(lower.top, cut), lower.bottom - 0.5)
                ra = _box(a)
                continue
            small, big = (a, b) if area_a <= area_b else (b, a)
            if min(area_a, area_b) < 0.5 * max(area_a, area_b):
                if not small.low:
                    small.low, small.why = True, "fragment"
            else:
                for w in (a, b):
                    w.low, w.why = True, "crowded"


def _mixed_inks(sub, ink, paper) -> bool:
    """Do the letters of a word hold two inks (a stamp across a typed word)? An even ink lies,
    pixel by pixel, between the paper and its darkest colour; a share of the ink pixels far
    from that line is a second ink."""
    import numpy as np

    pixels = sub[ink].astype(float)
    if len(pixels) < 20:
        return False
    dark = pixels[np.argsort(pixels.sum(axis=1))[: max(len(pixels) // 4, 1)]].mean(axis=0)
    axis = dark - np.asarray(paper, dtype=float)
    norm = float(np.dot(axis, axis))
    if norm < 1:
        return False
    t = np.clip(((pixels - paper) @ axis) / norm, 0, 1)
    off = np.linalg.norm(pixels - (paper + np.outer(t, axis)), axis=1)
    return float((off > _MIXED_OFF).mean()) > _MIXED_SHARE


def _beside(arr, irect) -> list:
    """The writings that run sideways on the page (``_sideways``), as displayed rectangles."""
    import numpy as np

    gray = arr.mean(axis=2)
    dark = gray < np.median(gray) - 2 * ocr._INK
    rules = _long_runs(dark, int(_RULE_ACROSS * 72 * _ZOOM)) | _long_runs(dark.T, int(_RULE_DOWN * 72 * _ZOOM)).T
    return [pymupdf.Rect(irect.x0 + x0, irect.y0 + y0, irect.x0 + x1, irect.y0 + y1) / _ZOOM + (-1, -1, 1, 1)
            for x0, y0, x1, y1 in _sideways(dark & ~rules, _ZOOM)]


def _cell_sizes(line: list, size: float) -> dict:
    """{id of a word: its size} of the words of ``line`` lying in a cell of a table (parted from the
    others by a wide blank) whose figures are clearly larger or smaller than the line: a row may
    hold a label in small typewriter letters and amounts in larger ones. The height of figures is sure;
    that of a word alone is not (« wok » read in « ** »)."""
    line = sorted(line, key=lambda w: w.left)
    height = statistics.median(w.bottom - w.top for w in line)
    cells = [[line[0]]]
    for a, b in zip(line, line[1:]):
        if b.left - a.right > _COLUMN_GAP * height:
            cells.append([])
        cells[-1].append(b)
    out = {}
    for cell in cells if len(cells) > 1 else []:
        sure = [w.size for w in cell if any(c.isdigit() for c in w.text)]
        if sure and 0.12 * size < abs(statistics.median(sure) - size) < 0.6 * size:
            out.update((id(w), statistics.median(sure)) for w in cell)
    return out


def _leave_broken_lines(words: list) -> None:
    """A line whose words could mostly not be placed (letters too small for the sharpness of the
    scan) is left whole in the image: written by halves, it could no longer be read. So is a word
    whose paper, repainted, would cover a line left so."""
    rows: dict = {}
    for w in words:
        rows.setdefault(w.row, []).append(w)
    again = True
    while again:
        again = False
        for row in rows.values():
            lost = sum(w.low and w.why in ("crowded", "fragment", "width", "size") for w in row)
            if len(row) < 4 or lost <= _LOST_LINE * len(row):
                continue
            for w in row:
                if not w.low:
                    w.low, w.why = True, "crowded"
            for w in words:
                if not w.low and any((w.erase & r.rect).get_area() > _COVERED * r.rect.get_area() for r in row):
                    w.low, w.why, again = True, "crowded", True


def _plan_page(page: pymupdf.Page, words: list, visible: list) -> dict:
    """Measure every word, then the family, sizes, baselines and boldness (module contract)."""
    arr, irect = _render(page, _ZOOM)
    beside = _beside(arr, irect)
    for w in words:
        if w.low:
            continue
        w.text = "".join(c for c in unicodedata.normalize("NFC", w.text) if not textedit._is_space(c))
        if not _plausible(w.text):
            w.low, w.why = True, "reading"
            continue
        if any((w.rect & r).get_area() > 0.5 * w.rect.get_area() for r in beside):
            w.low, w.why = True, "sideways"
            continue
        _locate(w, arr, irect, page.rect)
        if not w.low and not w.sure and _code(w.text):
            w.low, w.why = True, "code"
        if w.accent and w.text in _ACCENTED and not w.layer:
            w.text = _ACCENTED[w.text]
    _split_lines(words)
    # the ink of every located word bounds the others (a reading refused by ``_plausible`` is
    # not located: its OCR box may span a whole table; the paper test keeps its pixels)
    _drop_fragments(words)
    inks = [_box(w) if w.left is not None and not w.low else None for w in words]
    for k, w in enumerate(words):
        if w.low:
            continue
        others = [r for j, r in enumerate(inks) if j != k and r is not None] + [v.rect for v in visible]
        _measure(w, arr, irect, others, page.rect)
    family = _choose_family(words)
    regular = _font_plan(family, False)
    for w in words:
        if w.low:
            continue
        if not (_draws(regular, w.text) and _draws(_font_plan(family, True), w.text)):
            w.low, w.why = True, "glyph"
            continue
        _l, above, below = _word_extent(family, w.text)
        w.size = (w.bottom - w.top) / max(above + below, 0.1)
    # one size and, for a straight line, one baseline per line
    lines: dict = {}
    for w in words:
        if not w.low:
            lines.setdefault(w.line, []).append(w)
    for key in list(lines):
        line = lines[key]
        size = statistics.median(w.size for w in line)
        cells = _cell_sizes(line, size)
        if len(line) >= 3:
            # a word much larger or smaller than its line is no word of it (a stamp across it)
            odd = [w for w in line if abs(w.size - cells.get(id(w), size)) > _SIZE_OFF * size
                   and sum(c.isalnum() for c in w.text) >= 2]  # a sign alone measures badly
            for w in odd:
                w.low, w.why = True, "size"
            line = lines[key] = [w for w in line if not w.low]
            if not line:
                del lines[key]
                continue
            size = statistics.median(w.size for w in line)
        for w in line:
            w.own, w.size = w.size, cells.get(id(w), size)
            w.baseline = w.bottom - _word_extent(family, w.text)[2] * w.size
        base = statistics.median(w.baseline for w in line)
        straight = sum(abs(w.baseline - base) <= 0.15 * size for w in line)
        # one word off a straight line was measured with a mark of the next line; a tilted one drifts
        if straight == len(line) or len(line) >= 4 and straight >= 0.75 * len(line):
            for w in line:
                w.baseline = base
    # a sign alone (no letter, no digit) much larger than the text of the page is a picture the
    # OCR read as a sign (an icon read « = »): it stays in the image
    worded = [w.size for line in lines.values() for w in line if sum(c.isalnum() for c in w.text) >= 2]
    if worded:
        usual = statistics.median(worded)
        for line in lines.values():
            for w in line:
                # its own height, not that of its line: a logo read « @ » beside a page number
                if (sum(c.isalnum() for c in w.text) < 2 and w.text not in _FLAT and w.own > _SIGN_SIZE * max(usual, w.size)
                        or not any(c.isalnum() for c in w.text) and w.size > _SIGN_SIZE * usual):
                    w.low, w.why = True, "size"
        for key in list(lines):
            lines[key] = [w for w in lines[key] if not w.low]
            if not lines[key]:
                del lines[key]
    # bold: strokes clearly thicker than those of the page (most words being regular)
    trusted = [w for line in lines.values() for w in line]
    ratios = [w.stroke / w.size for w in trusted if w.size > 0]
    if ratios:
        med = statistics.median(ratios)
        sample = max(trusted, key=lambda w: len(w.text))
        reg = _stroke(_mask_of(sample.text, family, False, 64))
        bld = _stroke(_mask_of(sample.text, family, True, 64))
        limit = med * math.sqrt(max(bld / reg, 1.0)) if reg else med * 1.25
        for w in trusted:
            w.bold = w.stroke / w.size > limit * 1.001 and bld > reg * 1.15
    # trust: the size and the width the word takes written at it
    for w in trusted:
        w.plan = _font_plan(family, w.bold)
        lsb = _word_extent(family, w.text)[0]
        written = w.plan.width(w.text, w.size) - lsb * w.size
        ratio = (w.right - w.left) / written if written > 0 else 0
        # the same against its own height: « ** » read « x » is twice as wide as an x that tall
        shape = ratio * w.size / w.own if w.own > 0 else 0
        lettered = any(c.isalnum() for c in w.text) and not set(w.text) <= _NARROW
        if (not (2.0 <= w.size <= 144.0) or not (_WIDTH_RATIO[0] <= ratio <= _WIDTH_RATIO[1])
                or lettered and not (_SHAPE_RATIO[0] <= shape <= _SHAPE_RATIO[1])):
            w.low, w.why = True, "width"
    # room up to the next word written on the same height, whatever its line (a title and the
    # words of another column part of the same row): a word that ran into it would be read glued
    # to it (B01: « SYNTHESEMODULE »); the gap kept is ``_GAP`` of the size, above the 0.15 at
    # which MuPDF parts two words
    kept = [w for w in words if not w.low]
    for a in kept:
        lsb = _word_extent(family, a.text)[0]
        start = a.left - lsb * a.size
        natural = a.plan.width(a.text, a.size)
        top, bottom = a.baseline - a.size * 0.7, a.baseline
        nexts = [b.left - _word_extent(family, b.text)[0] * b.size for b in kept
                 if b is not a and b.left > a.left
                 and min(bottom, b.baseline) - max(top, b.baseline - b.size * 0.7) > 0.3 * min(a.size, b.size)]
        room = (min(nexts) - _GAP * a.size - start) if nexts else max(natural, (a.right - a.left) * 1.3)
        a.tz = 100.0 if natural <= room or room <= 0 else max(_MIN_TZ, 100.0 * room / natural)
    # two words written over each other (readings of a page whose text runs sideways, of a
    # drawing) would be read back mixed: the smaller stays in the image
    written = sorted((w for w in words if not w.low), key=lambda w: -len(w.text))
    boxes: list = []
    for w in written:
        box = tuple(_written_box(w, family))
        if any(_overlap(box, b) > _SHARED * min(_area(box), _area(b)) for b in boxes):
            w.low, w.why = True, "crowded"
        else:
            boxes.append(box)
    _leave_broken_lines(words)
    return {"family": family}


def _area(r: tuple) -> float:
    return max(r[2] - r[0], 0.0) * max(r[3] - r[1], 0.0)


def _overlap(a: tuple, b: tuple) -> float:
    """Area common to two rectangles given as tuples (plain numbers: see ``_unread``)."""
    return max(min(a[2], b[2]) - max(a[0], b[0]), 0.0) * max(min(a[3], b[3]) - max(a[1], b[1]), 0.0)


def _written_box(w: _Word, family: str) -> pymupdf.Rect:
    """The box the letters of ``w`` will take, written as planned."""
    lsb = _word_extent(family, w.text)[0]
    start = w.left - lsb * w.size
    asc, desc = w.plan.font.ascender, w.plan.font.descender
    return pymupdf.Rect(start, w.baseline - asc * w.size,
                        start + w.plan.width(w.text, w.size) * w.tz / 100, w.baseline - desc * w.size)


# ---- writing a page ---------------------------------------------------------------------------

def _append(page: pymupdf.Page, ops: list) -> None:
    ocr._append_stream(page, ("\n".join(ops) + "\n").encode("ascii"))


_READER_DPI = 200  # as ia.DPI: the sharpness the readers were measured at
_READER_LEAST = 0.35  # least probability of a line under which its words stay in the image
_READER_SURE = 0.95


def _parted(columns, texts: list) -> list:
    """(first, last + 1) columns of each of ``texts`` in a line of ink (``columns``: does a column hold
    ink?): the blanks that part it best, each word as wide as its letters ask and each blank wide."""
    import numpy as np

    marked = np.nonzero(columns)[0]
    if not len(marked):
        return []
    first, last = int(marked[0]), int(marked[-1]) + 1
    if len(texts) == 1:
        return [(first, last)]
    plan = _font_plan("sans", False)
    wide = np.array([plan.width(t, 1.0) for t in texts])
    size = (last - first) / (wide.sum() + 0.28 * (len(texts) - 1))
    runs = _runs_of(columns)
    blanks = [(a[1], b[0]) for a, b in zip(runs, runs[1:])]
    if len(blanks) >= len(texts) - 1:
        ends, starts = (np.array(v, dtype=float) for v in zip(*blanks))
        gain = 2.0 * np.minimum((starts - ends) / size, 0.6)
        best = np.abs(ends - first - wide[0] * size) / size - gain
        back = []
        for k in range(1, len(texts) - 1):
            cost = best[:, None] + np.abs(ends[None, :] - starts[:, None] - wide[k] * size) / size
            cost[starts[:, None] >= ends[None, :]] = np.inf
            back.append(cost.argmin(axis=0))
            best = cost.min(axis=0) - gain
        best = best + np.abs(last - starts - wide[-1] * size) / size
        n = int(best.argmin())
        if np.isfinite(best[n]):
            cuts = [n]
            for step in reversed(back):
                cuts.append(int(step[cuts[-1]]))
            cuts.reverse()
            return list(zip([first] + [blanks[c][1] for c in cuts], [blanks[c][0] for c in cuts] + [last]))
    out, x = [], float(first)
    for w in wide:
        out.append((int(x), max(int(x + w * size), int(x) + 1)))
        x += (w + 0.28) * size
    return out


def _reader_words(page: pymupdf.Page, read, told) -> list:
    """The words of ``page`` read by a reader of step 99, in lines from the top (``_Word``)."""
    import numpy as np

    from app.engine import grille

    pix = page.get_pixmap(dpi=grille.dpi_of(page.rect, _READER_DPI), colorspace=pymupdf.csRGB, alpha=False, annots=False)
    sx, sy = pix.width / page.rect.width, pix.height / page.rect.height
    lines = []
    for corners, text, least in read((pix.height, pix.width), bytes(pix.samples), told):
        q = np.array(corners) / (sx, sy)
        across, down = np.hypot(*(q[1] - q[0])), np.hypot(*(q[3] - q[0]))
        if text.split() and down <= 1.5 * across:  # a line that stands up is left in the image
            lines.append((q, text.split(), least))
    # rows from the top, each from the left: two cells of a row are two lines of the reader
    lines.sort(key=lambda line: line[0][:, 1].mean())
    rows: list = []
    for line in lines:
        mid = line[0][:, 1].mean()
        if rows and abs(mid - rows[-1][0][0][:, 1].mean()) < 0.4 * np.hypot(*(line[0][3] - line[0][0])):
            rows[-1].append(line)
        else:
            rows.append([line])
    arr, irect = _render(page, _ZOOM)
    out = []
    for n, (q, texts, least) in enumerate(line for row in rows for line in sorted(row, key=lambda li: li[0][:, 0].min())):
        i0, i1, j0, j1 = ocr._cells(pymupdf.Rect(*q.min(axis=0), *q.max(axis=0)) & page.rect, irect)
        if i1 - i0 < 2 or j1 - j0 < 2:
            continue
        sub = arr[i0:i1, j0:j1].astype(np.int16)
        ink = np.abs(sub - np.median(sub.reshape(-1, 3), axis=0)).max(axis=2) > ocr._INK
        # a tilted line: its top and its bottom go down along it
        xs = (irect.x0 + j0 + np.arange(j1 - j0)) / _ZOOM
        top = np.interp(xs, (q[0][0], q[1][0]), (q[0][1], q[1][1]))
        bottom = np.interp(xs, (q[3][0], q[2][0]), (q[3][1], q[2][1]))
        ys = ((irect.y0 + i0 + np.arange(i1 - i0)) / _ZOOM)[:, None]
        ink &= (ys >= top) & (ys <= bottom)
        for text, (a, b) in zip(texts, _parted(ink.any(axis=0), texts)):
            w = _Word(pymupdf.Rect(xs[a] - 0.5, top[a:b].min(), xs[b - 1] + 0.75, bottom[a:b].max()), text, (n, 0), False)
            w.sure = least >= _READER_SURE
            if least < _READER_LEAST:
                w.low, w.why = True, "reading"
            out.append(w)
    return out


def _convert_page(page: pymupdf.Page, tessdata_fn, cancelled, source: pymupdf.Document, read=None, told=None) -> dict:
    """Convert one page of the working copy; return its counts. ``read``: the reader of ``ia.page_reader``
    in the place of the OCR, ``told(share)`` how far it is on this page.

    ``source`` is a second copy of the document, never written to a file: the trial pages are
    copied from it, since ``insert_pdf`` deletes /Popup and /P of the annotations of the page
    in the document it copies from, and the working copy becomes the document."""
    import numpy as np

    t0 = time.monotonic()
    if any(True for _a in page.annots(types=[pymupdf.PDF_ANNOT_REDACT])):
        raise _refuse("scanedit_pending_redaction",
                      f"page {page.number} has a redaction annotation not applied yet", status=409,
                      page=page.number)
    space = textedit.page_space(page)
    visible, layer = _content_words(page)
    ran_ocr = False
    if read is not None:
        ran_ocr = True
        words = [w for w in _reader_words(page, read, told) if not any(v.rect.intersects(w.rect) for v in visible)]
    elif layer:
        words = layer
    else:
        ran_ocr = True
        found = ocr.ocr_lines_apart(page, tessdata_fn(), prepare=_without_rules)
        words = [_Word(r, t, line, False) for r, t, line in found
                 if not any(v.rect.intersects(r) for v in visible)]
    if cancelled():
        return {}
    _plan_page(page, words, visible)
    if cancelled():
        return {}
    done = _reading_order([w for w in words if not w.low])
    longer = [w for w in words if len(w.text) >= 4]
    sideways = bool(longer) and sum(w.rect.height > w.rect.width for w in longer) >= _SIDEWAYS * len(longer)
    if words and (sideways or len(done) < _MIN_TRUSTED * len(words)):
        # most readings are not trusted (a page scanned sideways or upside down, a page of
        # pictures): the page is left as it is, said in the result
        return {"page": page.number, "words": len(words), "converted": 0, "low": 0, "ignored": 0,
                "reasons": {}, "ocr": ran_ocr, "skipped": True,
                "seconds": round(time.monotonic() - t0, 2)}
    # a trial on a copy of the page alone first: a word that would not read back on its place
    # (readings of a drawing, of a text running sideways, written over each other) stays in
    # the image, and the page is tried again without it
    for _attempt in range(_TRIALS):
        if not done:
            break
        trial = pymupdf.open()
        try:
            trial.insert_pdf(source, from_page=page.number, to_page=page.number)
            tpage = trial[0]
            tspace = textedit.page_space(tpage)
            tbefore = {_char_key(ch) for ch, _d, _s in textedit._flat_chars(tpage)}
            _write(tpage, done, tspace)
            bad = _unread(tpage, done, tbefore, tspace)
        finally:
            trial.close()
        if not bad:
            break
        for w in bad:
            w.low, w.why = True, "readback"
        done = [w for w in done if not w.low]
    low = [w for w in words if w.low]
    before, cirect = _render(page, _CHECK_ZOOM)
    # every word left in the image keeps its reading, invisible, as « Reconnaissance Textuelle du document (OCR) » writes
    # it: the text of the page never holds fewer right words than the OCR alone gives (pilot,
    # 2026-11-25, B01), and « Corriger le scan » takes those on plain paper
    # (not a fragment over a converted word: a second reading of its ink, which would be read
    # inside it; a fragment over a word left in the image keeps its reading, it may be the right one)
    layer_words = [w for w in low if w.why != "fragment"
                   or not any(_box(w).intersects(d.erase) for d in done)] if ran_ocr and (done or not layer) else []
    # the reading of a word left in the image is written last, after the checks: written before,
    # the erasing of its converted neighbours took letters off it (« relation » read « tion »); a
    # reading already on the page is taken off first and written again whole
    if done and not ran_ocr:
        layer_words = list(low)
    chars_before = {_char_key(ch) for ch, _d, _s in textedit._flat_chars(page)}
    _write(page, done, space, (layer if read is not None else [w for w in low if w.layer]) if done else [])
    bad = _unread(page, done, chars_before, space)
    if bad:
        raise RuntimeError(f"the word {bad[0].text!r} of page {page.number} does not read back on its place")
    after, cirect2 = _render(page, _CHECK_ZOOM)
    if cirect2 != cirect:
        raise RuntimeError("the page size changed")
    keep = np.ones(after.shape[:2], dtype=bool)
    zones = [w.erase for w in done]
    chars_new = [space.shown(ch["bbox"]) for ch, _d, _s in textedit._flat_chars(page)
                 if _char_key(ch) not in chars_before and not textedit._is_space(ch["c"])]
    for z in zones + chars_new:
        i0, i1, j0, j1 = ocr._cells(z + (-_MARGIN, -_MARGIN, _MARGIN, _MARGIN), cirect, _CHECK_ZOOM)
        keep[i0:i1, j0:j1] = False
    changed = keep & (before != after).any(axis=2)
    if changed.any():
        ys, xs = np.nonzero(changed)
        where = pymupdf.Rect(xs.min(), ys.min(), xs.max() + 1, ys.max() + 1) / _CHECK_ZOOM
        raise RuntimeError(f"{len(ys)} pixels of page {page.number} changed outside the converted "
                           f"words, within {tuple(round(v, 1) for v in where)}, first at "
                           f"({xs[0] / _CHECK_ZOOM}, {ys[0] / _CHECK_ZOOM})")
    if layer_words:
        _layer_of(page, layer_words)
    reasons: dict = {}
    for w in low:
        reasons[w.why or "reading"] = reasons.get(w.why or "reading", 0) + 1
    # « low »: the words left in the image that keep a reading (« Corriger le scan » takes them);
    # « ignored »: readings of the OCR that are no words (in a photo, a drawing, signs alone)
    kept = sum(1 for w in low if w.layer or w.why in _LAYER_KEPT)
    return {"page": page.number, "words": len(words), "converted": len(done), "low": kept,
            "ignored": len(low) - kept, "reasons": reasons, "ocr": ran_ocr,
            "seconds": round(time.monotonic() - t0, 2)}


def _write(page: pymupdf.Page, done: list, space, relayer=()) -> None:
    """Erase each word of ``done`` from the image, paint its paper, write it visible; take off
    the invisible reading of the words of ``relayer`` (written again whole by the caller)."""
    to_unrot = space.derotation
    if done:
        links = textedit._link_objects(page)
        for w in done:
            r = w.erase * to_unrot
            r.normalize()
            textedit._redact_annot(page, r, fill=False)
        images = {x[0] for x in page.get_images(full=True)}
        page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS,
                              graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                              text=pymupdf.PDF_REDACT_TEXT_REMOVE)
        _compress(page, images)
        # what is left of the invisible layer of a converted word (a letter box wider than its ink)
        rest = [w for w in list(done) + list(relayer) if w.layer and w.layer_rect is not None]
        if rest:
            for w in rest:
                r = pymupdf.Rect(w.layer_rect)
                inset = 0.15 * min(r.width, r.height)
                textedit._redact_annot(page, r + (inset, inset, -inset, -inset), fill=False)
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE,
                                  graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                                  text=pymupdf.PDF_REDACT_TEXT_REMOVE)
        # paper over each erased rectangle (filled and stroked at 1 unit, as textedit._paint)
        to_content = ~space.to_page
        ops = ["q 1 w"]
        for w in done:
            r = (w.erase * to_unrot) * to_content
            r.normalize()
            c = " ".join(f"{v:.5f}" for v in w.paper)
            ops.append(f"{c} rg {c} RG {r.x0:.4f} {r.y0:.4f} {r.width:.4f} {r.height:.4f} re B")
        ops.append("Q")
        _append(page, ops)
        # the words, visible
        to_pdf = space.derotation * to_content
        resources = {}
        ops = ["q BT 0 Tr 0 Tc 0 Tw 0 Ts"]
        for w in done:
            if id(w.plan) not in resources:
                resources[id(w.plan)] = fonts.install(page, w.plan)
            lsb = _word_extent(_family_of(w.plan), w.text)[0]
            o = pymupdf.Point(w.left - lsb * w.size, w.baseline) * to_pdf
            e = pymupdf.Point(w.left - lsb * w.size + 1, w.baseline) * to_pdf
            ux, uy = e.x - o.x, e.y - o.y
            length = math.hypot(ux, uy) or 1.0
            ux, uy = ux / length, uy / length
            c = " ".join(f"{v:.5f}" for v in w.ink)
            ops.append(f"{c} rg /{resources[id(w.plan)]} {w.size:.4f} Tf {w.tz:.4f} Tz "
                       f"{ux:.6f} {uy:.6f} {-uy:.6f} {ux:.6f} {o.x:.4f} {o.y:.4f} Tm "
                       f"<{w.plan.encode(w.text)}> Tj")
        ops.append("ET Q")
        _append(page, ops)
        textedit._restore_links(page, links)


def _unread(page: pymupdf.Page, done: list, chars_before: set, space) -> list:
    """The words of ``done`` that do not read back, visible, on their place: the new letters
    whose centre lies in the rectangle of a word, taken across, must hold it (the words the
    extraction makes of them may join it to a sign close by, or part it)."""
    letters = []
    for ch, _d, _s in textedit._flat_chars(page):
        if _char_key(ch) in chars_before or textedit._is_space(ch["c"]):
            continue
        r = space.shown(ch["bbox"])
        letters.append(((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2, ch["c"]))
    letters.sort()  # across: plain numbers, a Point in a Rect of PyMuPDF costs 10 us a call
    bad = []
    for w in done:
        wanted = w.plan.read(w.text)
        zone = w.erase + (-_MARGIN, -_MARGIN, _MARGIN, _MARGIN)
        # the word as written may run past its ink (a wider font, never past the next word)
        start = w.left - _word_extent(_family_of(w.plan), w.text)[0] * w.size
        zone.x1 = max(zone.x1, start + w.plan.width(w.text, w.size) * w.tz / 100 + _MARGIN)
        zone.x0 = min(zone.x0, start - _MARGIN)  # the box of a letter holds its side bearing
        x0, y0, x1, y1 = zone.x0, zone.y0, zone.x1, zone.y1
        found = "".join(c for x, y, c in letters if x0 <= x <= x1 and y0 <= y <= y1)
        if wanted not in found:
            bad.append(w)
    return bad


def _compress(page: pymupdf.Page, before: set) -> None:
    """Deflate the images a pixel redaction wrote again: MuPDF 1.28 stores them raw (26 MB for
    an A4 page at 300 dpi), and the undo history keeps a copy of the document per step."""
    doc = page.parent
    for x in page.get_images(full=True):
        xref = x[0]
        if xref in before:
            continue
        kind, _value = doc.xref_get_key(xref, "Filter")
        if kind == "null":
            doc.update_stream(xref, doc.xref_stream_raw(xref), compress=True)


def _char_key(ch: dict) -> tuple:
    return ch["c"], tuple(round(v, 3) for v in ch["bbox"])


def _layer_of(page: pymupdf.Page, words: list) -> None:
    """The invisible layer of step 05 (``ocr._write_layer``, lenient) for ``words``: a word
    the extraction reads back cut in two (its letters spread) keeps its layer all the same."""
    try:
        ocr._write_layer(page, [(w.rect, w.text) for w in words], lenient=True)
    except DocumentError:
        pass  # a letter no font draws: those words stay without a layer


def _family_of(plan: fonts.FontPlan) -> str:
    for (family, _bold), p in _plans.items():
        if p is plan:
            return family
    return "sans"


# ---- the job ------------------------------------------------------------------------------------

class _Job:
    def __init__(self, pages: list, revision: int, reader: str | None = None):
        self.pages = pages
        self.reader = reader  # None (the OCR), « rapide » or « poussee »
        self.share = 0.0  # of the page being read by the reader
        self.revision = revision
        self.state = "running"  # running, done, cancelled, failed, stale
        self.done = 0
        self.page = pages[0] if pages else None
        self.results: list = []
        self.error: dict | None = None
        self.info: dict | None = None
        self.cancel = threading.Event()
        self.thread: threading.Thread | None = None
        self.started = time.monotonic()

    def describe(self) -> dict:
        out = {"state": self.state, "reader": self.reader, "share": round(self.share, 3),
               "pages": list(self.pages), "total": len(self.pages),
               "done": self.done, "page": self.page, "revision": self.revision}
        if self.state == "done":
            out["results"] = self.results
            out["converted"] = sum(r["converted"] for r in self.results)
            out["low"] = sum(r["low"] for r in self.results)
            out["skipped"] = [r["page"] for r in self.results if r.get("skipped")]
            out["info"] = self.info
        if self.error:
            out["error"] = self.error
        return out


_job: _Job | None = None
_job_lock = threading.Lock()


def _run(job: _Job, work: pymupdf.Document, source: pymupdf.Document, reading) -> None:
    """``reading``: the entered ``ia.page_reader`` and its function, or None."""
    tess = {}

    def told(share: float) -> None:
        job.share = share

    def tessdata():
        if "folder" not in tess:
            tess["folder"] = ocr._tessdata()
        return tess["folder"]

    try:
        for n in job.pages:
            if job.cancel.is_set():
                break
            job.page = n
            job.share = 0.0
            result = _convert_page(work[n], tessdata, job.cancel.is_set, source, *((reading[1], told) if reading else ()))
            if job.cancel.is_set():
                break
            job.results.append(result)
            job.done, job.share = job.done + 1, 0.0
        if job.cancel.is_set():
            job.state = "cancelled"
            return
        changed = any(r["converted"] for r in job.results)
        data = document._snapshot(work) if changed else None

        def swap(_doc):
            document._reopen(data)

        with document._lock:
            current = document.info()
            if not current.get("open") or current["revision"] != job.revision:
                job.state = "stale"
                return
            if job.cancel.is_set():  # « Arrêter » pressed during the wait for the lock (35/B07)
                job.state = "cancelled"
                return
            if changed:  # nothing converted (every page left as it was): no step to undo
                document.apply("scanedit", swap, label=LABEL)
            job.info = document.info()
        job.state = "done"
    except DocumentError as exc:
        job.error = {"error": exc.code, "detail": exc.detail, **exc.extra}
        job.state = "cancelled" if job.cancel.is_set() else "failed"
    except Exception as exc:  # noqa: BLE001: any failure leaves the document as it was
        job.error = {"error": "scanedit_failed", "detail": f"{type(exc).__name__}: {exc}"}
        job.state = "failed"
    finally:
        if reading:
            reading[0].__exit__(None, None, None)
        work.close()
        source.close()


def start(page_no, scope, reader=None) -> dict:
    """Start converting the page ``page_no`` (``scope`` "page") or every scanned page ("all"), read by
    the OCR, or by the ``reader`` « rapide » or « poussee » of step 99 (refused with the codes of ``ia``)."""
    if reader is None:
        return _start(page_no, scope, None, None, threading.Event())
    from app.engine import ia

    if not isinstance(reader, str):
        raise _refuse("scanedit_bad_request", "reader must be a name or null")
    with _job_lock:
        if _job is not None and _job.state == "running":
            raise _refuse("scanedit_busy", "a conversion is already running", status=409)
    cancel = threading.Event()
    held = ia.page_reader(reader, cancel)
    read = held.__enter__()
    try:
        return _start(page_no, scope, reader, (held, read), cancel)
    except BaseException:
        held.__exit__(None, None, None)
        raise


def _start(page_no, scope, reader, reading, cancel_event) -> dict:
    global _job
    if scope not in ("page", "all"):
        raise _refuse("scanedit_bad_request", "scope must be 'page' or 'all'")
    with _job_lock:
        if _job is not None and _job.state == "running":
            raise _refuse("scanedit_busy", "a conversion is already running", status=409)
        with document.locked() as doc:
            if scope == "page":
                if isinstance(page_no, bool) or not isinstance(page_no, int) or not 0 <= page_no < doc.page_count:
                    raise _refuse("scanedit_bad_request", f"no page {page_no!r}")
                if not _judge(doc, _read()[1], page_no):
                    raise _refuse("scanedit_not_scan", f"page {page_no} is no scanned page")
                pages = [page_no]
            else:
                pages = scanned()["pages"]
            if not pages:
                raise _refuse("scanedit_no_scan", "the document has no scanned page")
            for n in pages:
                if any(True for _a in doc[n].annots(types=[pymupdf.PDF_ANNOT_REDACT])):
                    raise _refuse("scanedit_pending_redaction",
                                  f"page {n} has a redaction annotation not applied yet",
                                  status=409, page=n)
            if reader is None and any(not any(True for _w in _content_words(doc[n])[1]) for n in pages):
                ocr._tessdata()  # a page needs the OCR: its languages are checked now
            job = _Job(pages, document.info()["revision"], reader)
            job.cancel = cancel_event
            work = document.copy_of(doc)
            try:
                source = document.copy_of(doc)  # where the trial pages are copied from
            except Exception:
                work.close()
                raise
        job.thread = threading.Thread(target=_run, args=(job, work, source, reading), name="scanedit", daemon=True)
        _job = job
        job.thread.start()
        return job.describe()


def progress() -> dict:
    """The conversion running or last ended (``state`` "none" when there was none)."""
    job = _job
    return job.describe() if job is not None else {"state": "none"}


def cancel() -> dict:
    """Ask the running conversion to stop; nothing of it reaches the document."""
    job = _job
    if job is not None and job.state == "running":
        job.cancel.set()
        if job.reader is not None:
            from app.engine import ia_moteur

            ia_moteur.hush()
    return progress()


def wait(timeout: float | None = None) -> dict:
    """Wait for the conversion to end (tests and scripts)."""
    job = _job
    if job is not None and job.thread is not None:
        job.thread.join(timeout)
    return progress()


def convert(page_no=None, scope="all", reader=None) -> dict:
    """``start`` then ``wait``: the conversion done in one call (tests and scripts)."""
    start(page_no, scope, reader)
    return wait()
