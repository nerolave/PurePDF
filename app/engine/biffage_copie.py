"""Step 92: read the pages of a document, write its copy without the personal data, read it again.

Everything here runs in a child process (``word.run``): ``child_read`` then ``child_make``. The
PDF goes in and out through pipes; nothing is written on the disk, and no error says a value.

How the copy is written
    Never by changing the document: each page is taken alone into a new file, which holds only
    what a page shows. The annotations and the fields become content of the page first
    (``bake``), so their text is text of the page; the hidden ones, the comments, the attached
    files, the links to the web, the scripts, the metadata, the bookmarks, the layers, the tags
    and the earlier versions of the file are not taken. The bookmarks and the links between
    pages are then written again, their values replaced.

    A page is written in one of two ways:
    ``text``   the characters of each value are removed (MuPDF), its replacement is written at
               the same place. The page keeps its text, its drawings and its images.
    ``image``  the page is drawn, the values are painted over, and the picture replaces the page,
               with the words read on it as a hidden layer. Nothing that did not show can be left.
               For the scans, and for every page that may hold what MuPDF does not filter: hidden
               text, hidden layer, text or picture inside a pattern or a mask, text its fonts do
               not tell, and any page where the reading again finds a value.

How it is read again (``_check``), on the bytes that will be delivered
    1. the parts of the file: nothing but pages, bookmarks and links between pages, pictures without
       their data (Exif, XMP);
    2. the text of each page, clipped or not, in two orders;
    3. the recognition of the text of each page as shown, and of each picture left, whole;
    4. the strings of every object and every stream, decompressed.
    A small picture where 3 finds a value is taken out. A page where 2 or 3 finds one is written
    again as an image, what the reading saw painted over too. After ``TURNS`` times, or for 1 and 4,
    the copy is refused.

A last look (``biffage.rests``) ignores every rule of the search: the pages where the letters of a
value still follow each other are told in the report (``doubts``), for the user to look at.

What this cannot tell is in the report: the pages where no text was read, and always the
handwriting, the faces, the codes to scan, and a value nobody ticked.
"""

from __future__ import annotations

import base64
import binascii
import difflib
import itertools
import math
import re
import zlib
from typing import Any

import pymupdf

from app.engine import biffage_encre, biffage_formes, fonts, ocr, scanedit, structure, textedit
from app.engine.document import DocumentError
from app.engine.biffage import (_FIRST, _STOP, Finder, Item, Line, PageText, RTL, _COMMON, _DENSE, family_of, fold, folded, foreign,
                                framed, page_hits, pieces_left, rests, said, sure,
                                unframed)

LANGUAGE = "fra"          # half the time of « fra+eng », as many words of a French page
READ_DPI, CHECK_DPI = 300, 200
SMALL_IMAGE = 0.25        # share of the page under which a picture is a logo or a signature
MAX_PIXELS = 36_000_000
THUMB = (150, 44)
TURNS = 3                 # how many times a page where a value is read again is written again
_mu = pymupdf.mupdf

_FLAGS = pymupdf.TEXT_PRESERVE_LIGATURES | pymupdf.TEXT_PRESERVE_WHITESPACE
_BLIND = (pymupdf.PDF_ANNOT_TEXT, pymupdf.PDF_ANNOT_POPUP, pymupdf.PDF_ANNOT_FILE_ATTACHMENT,
          pymupdf.PDF_ANNOT_LINK, pymupdf.PDF_ANNOT_REDACT, pymupdf.PDF_ANNOT_SOUND, pymupdf.PDF_ANNOT_MOVIE,
          pymupdf.PDF_ANNOT_RICH_MEDIA, pymupdf.PDF_ANNOT_SCREEN, pymupdf.PDF_ANNOT_3D)
_UNSEEN = 1 | 2 | 32      # invisible, hidden, no view


class CannotRead(Exception):
    """A page whose text cannot be filtered: it goes as an image."""


# ---- reading ----------------------------------------------------------------------------------

def _round(r) -> tuple:
    return tuple(round(v, 2) for v in r)


def prepare(data: bytes) -> tuple[pymupdf.Document, list[dict]]:
    """The document with its annotations and fields drawn in its pages, and for each page what
    was known of them: ``marks`` (the zones of redaction waiting), ``signatures`` (drawings by
    hand, signature fields), rectangles on the page as displayed."""
    doc = pymupdf.open(stream=data, filetype="pdf")
    known = []
    for page in doc:
        here: dict[str, list] = {"marks": [], "signatures": []}
        turn = page.rotation_matrix
        for xref in [a.xref for a in page.annots()]:
            if xref not in [a[0] for a in page.annot_xrefs()]:
                continue                                 # an answer goes with the note it answers
            annot = page.load_annot(xref)
            kind = annot.type[0]
            rect = pymupdf.Rect(annot.rect) * turn
            if kind == pymupdf.PDF_ANNOT_REDACT:
                here["marks"].append(_round(rect))
            elif kind == pymupdf.PDF_ANNOT_INK and not annot.flags & _UNSEEN:
                here["signatures"].append(_round(rect))
            if kind in _BLIND or annot.flags & _UNSEEN:
                page.delete_annot(annot)
        for widget in list(page.widgets()):
            if widget.field_type == pymupdf.PDF_WIDGET_TYPE_SIGNATURE:
                here["signatures"].append(_round(pymupdf.Rect(widget.rect) * turn))
            kind, flags = doc.xref_get_key(widget.xref, "F")
            if kind == "int" and int(flags) & _UNSEEN:
                page.delete_widget(widget)
        known.append(here)
    doc.bake(annots=True, widgets=True)
    return doc, known


def alone(doc: pymupdf.Document, n: int) -> pymupdf.Document:
    """The page ``n`` in a file of its own, without anything of the document around it."""
    one = pymupdf.open()
    one.insert_pdf(doc, from_page=n, to_page=n, links=False, annots=False, widgets=False)
    return one


def _raw(page: pymupdf.Page) -> tuple[list[Line], list[list[dict]]]:
    """The lines of text of the page, and for each character how it is written (``native``: the
    space of the redaction). What lies out of the page is read too."""
    turn = page.rotation_matrix
    sides = pymupdf.Matrix(turn.a, turn.b, turn.c, turn.d, 0, 0)
    lines, native = [], []
    for number, block in enumerate(page.get_text("rawdict", flags=_FLAGS, clip=pymupdf.INFINITE_RECT())["blocks"]):
        for line in block.get("lines", ()):
            text, boxes, chars = [], [], []
            for span in line["spans"]:
                for ch in span["chars"]:
                    text.append(ch["c"])
                    boxes.append(_round((pymupdf.Rect(ch["bbox"]) * turn).normalize()))
                    chars.append({"c": ch["c"], "box": ch["bbox"], "origin": ch["origin"], "dir": line["dir"],
                                  "span": span})
            if "".join(text).strip():
                way = pymupdf.Point(line["dir"]) * sides
                lines.append(Line("".join(text), boxes, number, False,
                                  next((d for d in SIDES if d[0] * way.x + d[1] * way.y > 0.9), SIDES[0])))
                native.append(chars)
    return lines, native


SIDES = ((1.0, 0.0), (0.0, -1.0), (-1.0, 0.0), (0.0, 1.0))      # to the right, up, upside down, down


def read_words(pix: pymupdf.Pixmap, width: float, height: float, tessdata: str, dpi: int) -> list:
    """(rectangle, word, (block, line)) of each word the recognition reads on a picture."""
    tmp = pymupdf.open()
    try:
        flat = tmp.new_page(width=width, height=height)
        flat.insert_image(flat.rect, pixmap=pix)
        tp = flat.get_textpage_ocr(language=LANGUAGE, dpi=dpi, full=True, tessdata=tessdata)
        return [(_round(w[:4]), w[4], (w[5], w[6])) for w in flat.get_text("words", textpage=tp)]
    finally:
        tmp.close()


def _dpi_of(page: pymupdf.Page, dpi: int) -> int:
    most = math.sqrt(MAX_PIXELS / max(1.0, page.rect.width * page.rect.height)) * 72
    return max(20, int(min(dpi, most)))


def recognised(page: pymupdf.Page, tessdata: str, dpi: int, deep: bool = True) -> list:
    """The words read on the page as shown: ``read_all``, or upright only when not ``deep``."""
    dpi = _dpi_of(page, dpi)
    pix = page.get_pixmap(dpi=dpi, alpha=False)
    read = read_all if deep else read_words
    return read(pix, page.rect.width, page.rect.height, tessdata, dpi)


def _named(page: pymupdf.Page, words: list | None, names: list) -> list | None:
    """``words`` read on the page, with the names of another alphabet known by their shape."""
    if not names or not words:
        return words
    pix = page.get_pixmap(dpi=_dpi_of(page, READ_DPI), alpha=False)
    return biffage_formes.named(pix, page.rect.width, page.rect.height, words, names)


def _sense(words: list) -> tuple[int, int]:
    """(letters of common French words, letters in all) of a reading: near zero for a sheet read on
    its side."""
    known = whole = 0
    for word in words:
        flat = re.sub(r"[^a-z]", "", folded(word[1]))
        whole += len(flat)
        if len(flat) > 1 and (flat in _STOP or flat in _FIRST or flat in ("de", "et", "en", "aux", "que", "qui")):
            known += len(flat)
    return known, whole


def _sensible(text: str) -> bool:
    """Whether what was read looks like words or a number rather than like a drawing."""
    solid = re.sub(r"\s", "", text)
    letters, digits = sum(c.isalpha() for c in solid), sum(c.isdigit() for c in solid)
    return (letters >= 3 or digits >= 4) and letters + digits >= 0.75 * len(solid)


def _piled(words: list) -> set[int]:
    """The rank of the ``words`` of one or two signs that stand one on the other with no line between: a
    text up the margin, near the lines, that each of them took a piece of."""
    out: set[int] = set()
    for side in SIDES:
        some = sorted(((framed(w[0], side), k) for k, w in enumerate(words) if w[3] == side
                       and len(re.sub(r"[\W_]", "", w[1])) < 3), key=lambda s: s[0][1])
        piles: list[list] = []
        for box, k in some:
            for pile in piles:
                last = pile[-1][0]
                if min(last[2], box[2]) - max(last[0], box[0]) > 0.5 * min(last[2] - last[0], box[2] - box[0]) \
                        and box[1] - last[3] < 0.35 * (box[3] - box[1]):
                    pile.append((box, k))
                    break
            else:
                piles.append([(box, k)])
        out |= {k for pile in piles if len(pile) > 3 for _box, k in pile}
    return out


def _lies(ink) -> bool:
    """Whether the ``ink`` of a word and of the paper over and under it goes along its rows: more blank over
    and under the letters than between them. In lines a quarter turn away it is the other way round."""
    import numpy as np

    runs = scanedit._runs_of(ink.sum(axis=1) > 0.01 * ink.shape[1])
    if not runs:
        return False
    middle = max(range(len(runs)), key=lambda k: runs[k][1] - runs[k][0])
    (top, bottom), over, under = runs[middle], 0, len(ink)
    tall = bottom - top
    for a, b in reversed(runs[:middle]):                 # a dot, an accent is of the letters
        if b - a > 0.3 * tall or top - b > 0.25 * tall:
            over = b
            break
        top = a
    for a, b in runs[middle + 1:]:
        if b - a > 0.3 * tall or a - bottom > 0.25 * tall:
            under = a
            break
        bottom = b
    between = [a - b for (_s, b), (a, _e) in itertools.pairwise(scanedit._runs_of(np.asarray(ink[top:bottom].any(axis=0), int)))]
    return min(top - over, under - bottom) > max(3, 0.15 * tall, *between)


def _seen(ink, rect: tuple, way: int, zoom: float, room: float = 0.0):
    """The part of ``ink`` under ``rect`` and ``room`` over and under it, turned upright from the side ``way``."""
    import numpy as np

    dx, dy = ((0, 0), (-ink.shape[0], 0), (-ink.shape[1], -ink.shape[0]), (0, -ink.shape[1]))[way]
    x0, y0, x1, y1 = framed(rect, SIDES[way])
    left, top, right, bottom = (int(v * zoom) for v in (x0, y0 - room, x1, y1 + room))
    return np.rot90(ink, k=(0, -1, 2, 1)[way])[max(0, top - dy):bottom - dy + 1, max(0, left - dx):right - dx + 1]


def _turned_over(words: list, read: list, way: int, ink, zoom: float) -> list:
    """``words`` read upside down, without those that are a word ``read`` the other way up whose ink
    looks better so: « 100001 » gives « L00001 ». « 0986 » looks as well both ways: both stay."""
    pairs = []
    for k, (rect, word, *_line) in enumerate(words):
        for other, seen, _line, side in read:
            if side == SIDES[way] and (min(rect[2], other[2]) - max(rect[0], other[0])) > 0.8 * (other[2] - other[0]) \
                    and (min(rect[3], other[3]) - max(rect[1], other[1])) > 0.8 * (other[3] - other[1]):
                pairs.append((k, (word, _seen(ink, rect, (way + 2) % 4, zoom)), (seen, _seen(ink, other, way, zoom))))
    marks = biffage_formes.looks([a for _k, a, _z in pairs] + [z for _k, _a, z in pairs])
    gone = {k for n, (k, *_two) in enumerate(pairs) if biffage_formes.READ <= marks[n + len(pairs)] > marks[n] + 0.15}
    return [w for k, w in enumerate(words) if k not in gone]


def _twice(words: list, again: list, way: int, ink, zoom: float) -> list[tuple]:
    """(box, word) of the words that surely go to the side ``way``: two readings, of the sheet then of its
    darkened ink, give nearly the same letters in the same place, their ``ink`` lies that way and has the
    shape of these letters: figures written one over the other make words too, read across."""
    some, letters = [], lambda word: re.sub(r"[\W_]", "", word)
    for rect, word, *_line in again:
        solid, here = letters(word), pymupdf.Rect(rect)
        x0, y0, x1, y1 = framed(rect, SIDES[way])
        if len(solid) < 3 or not set(solid) - set("Il1|i") or x1 - x0 < 1.1 * (y1 - y0):
            continue
        if not any(side == SIDES[way] and _covers(pymupdf.Rect(other), here) and _covers(here, pymupdf.Rect(other))
                   and difflib.SequenceMatcher(None, letters(seen), solid, False).ratio() >= 0.65
                   for other, seen, _place, side in words):
            continue
        if _lies(_seen(ink, rect, way, zoom, 0.5 * (y1 - y0))):
            some.append((rect, word, _seen(ink, rect, way, zoom)))
    alike = biffage_formes.alike([(word, zone) for _r, word, zone in some])
    return [(rect, word) for (rect, word, _zone), good in zip(some, alike) if good]


def read_all(pix: pymupdf.Pixmap, width: float, height: float, tessdata: str, dpi: int) -> list:
    """The words of a picture whichever way they go: (rectangle, word, line), and the side the word
    goes to when it is not the right one. The sheet is read upright, on its other sides when that
    makes no sense, then what is left of its ink, darkened, is read on the four sides, a quarter turn
    away without the words already read twice."""
    import numpy as np

    if pix.n != 3 or pix.alpha:
        pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.Pixmap(pix, 0) if pix.alpha else pix)
    pixels = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.stride)[:, :pix.width * 3] \
        .reshape(pix.height, pix.width, 3)

    def side(zone, k: int, block: int) -> list:
        shown = np.ascontiguousarray(np.rot90(zone, k=(0, -1, 2, 1)[k]))
        tall, wide = shown.shape[:2]
        w, h = (width, height) if k in (0, 2) else (height, width)
        shot = pymupdf.Pixmap(pymupdf.csRGB if shown.ndim == 3 else pymupdf.csGRAY, wide, tall, shown.tobytes(), False)
        dx, dy = ((0, 0), (-height, 0), (-width, -height), (0, -width))[k]
        out = []
        for rect, word, (b, line) in read_words(shot, w, h, tessdata, dpi):
            at = (rect[0] + dx, rect[1] + dy, rect[2] + dx, rect[3] + dy)
            out.append((_round(unframed(at, SIDES[k])), word, (block + b, line), SIDES[k]))
        return out

    words, way = [(*w, SIDES[0]) for w in read_words(pix, width, height, tessdata, dpi)], 0
    known, whole = _sense(words)
    far, ruled = biffage_encre.bared(pixels, pix.width / width)
    if whole >= 12 and known < 0.12 * whole:
        # the side is chosen on the half sheet with the most ink, then the sheet is read once
        tall, wide = (pix.height + 1) // 2, (pix.width + 1) // 2
        spots = [(y, x) for y in (0, tall // 2, tall - 1) for x in (0, wide // 2, wide - 1)]
        y, x = max(spots, key=lambda s: float((far[s[0]:s[0] + tall:4, s[1]:s[1] + wide:4] > 40).mean()))
        part, scores = pixels[y:y + tall, x:x + wide], []
        for k in range(4):
            shown = np.ascontiguousarray(np.rot90(part, k=(0, -1, 2, 1)[k]))
            shot = pymupdf.Pixmap(pymupdf.csRGB, shown.shape[1], shown.shape[0], shown.tobytes(), False)
            scores.append(_sense(read_words(shot, shown.shape[1] * width / pix.width,
                                            shown.shape[0] * width / pix.width, tessdata, dpi))[0])
        best = max(range(4), key=lambda k: scores[k])
        if best and scores[best] > max(8, 1.5 * scores[0]):
            words, way = side(pixels, best, 0), best

    zoom = pix.width / width
    read: dict[tuple, str] = {}
    for word in words:
        read[word[2]] = read.get(word[2], "") + " " + word[1]
    # what a line goes through was not read well, whatever the words beside it
    struck = {k for k, w in enumerate(words) if biffage_encre.struck(ruled, tuple(int(v * zoom) for v in w[0]))} | _piled(words)
    certain = {line for line, text in read.items() if sure(text)}

    def wipe(zone, rect: tuple, value: int) -> None:
        grow = 0.12 * min(rect[2] - rect[0], rect[3] - rect[1]) + 0.5
        x0, y0, x1, y1 = (int((v + g) * zoom) for v, g in zip(rect, (-grow, -grow, grow, grow)))
        zone[max(0, y0):y1 + 1, max(0, x0):x1 + 1] = value

    for n, (rect, _word, line, _side) in enumerate(words):
        if line in certain and n not in struck:
            wipe(far, rect, 0)
    ink = far > 14
    far[ink.mean(axis=1) > 0.4] = 0                      # the rules of a table
    far[:, ink.mean(axis=0) > 0.4] = 0
    ink = far > 14
    cell = max(4, round(4 * dpi / 72))                   # how many squares of four points hold some
    rows, cols = ink.shape[0] // cell, ink.shape[1] // cell

    def bare(ink) -> bool:
        return not rows or not cols or (ink[:rows * cell, :cols * cell].reshape(rows, cell, cols, cell)
                                        .mean(axis=(1, 3)) > 0.06).sum() < 6

    if bare(ink):
        return words
    strong = max(24.0, float(np.percentile(far[ink], 75)))
    dark = (255 - np.clip(far * (255 / strong), 0, 255)).astype(np.uint8)
    # the grain of a poor scan, left alone on the sheet, would be read as letters, slowly
    grain = far > max(14.0, 5.0 * float(np.median(np.abs(np.diff(pixels[::3, :, 1].astype(np.int16), axis=1)))))
    twice: list[tuple] = []
    for turn in range(4):
        k = (way + turn) % 4
        rest = dark
        if twice and turn != 2:                          # upside down, « 0986 » reads as well
            rest = np.where(grain, dark, 255).astype(np.uint8)
            for rect, _word in twice:
                wipe(rest, rect, 255)
            if bare(rest < 255):
                continue
        more = side(rest, k, 10_000 * (turn + 1))
        if not turn:
            twice = _twice(words, more, k, far > max(14.0, 0.4 * strong), zoom)
        elif turn == 2:
            more = _turned_over(more, words, way, far > max(14.0, 0.4 * strong), zoom)
        texts: dict[tuple, str] = {}
        for _rect, word, line, _side in more:
            texts[line] = texts.get(line, "") + " " + word
        fresh = [w for w in more if _sensible(texts[w[2]])]
        if not turn:                                     # a line of the first reading, read again
            fresh = _beside(fresh, [Line(w[1], [w[0]] * len(w[1])) for n, w in enumerate(words) if _sensible(read[w[2]]) and n not in struck])
        words += fresh
    return words


_PLAIN = pymupdf.Font("helv")


def _widths(text: str) -> list[float]:
    return [_PLAIN.glyph_advance(ord(c)) or 0.5 for c in text]


def lines_of(words: list, first_block: int = 0) -> list[Line]:
    """The words read as lines: two words far apart are two lines, as the cells of a table. The
    letters share the box of their word as those of a common font do."""
    lines: list[Line] = []
    before = None
    for rect, word, (block, line), *side in words:
        side = side[0] if side else SIDES[0]
        x0, y0, x1, y1 = framed(rect, side)
        ends = list(itertools.accumulate(_widths(word), initial=0.0))
        cuts = [x0 + (x1 - x0) * e / ends[-1] for e in ends]
        boxes = [_round(unframed((cuts[k], y0, cuts[k + 1], y1), side)) for k in range(len(word))]
        if before and before[0] == (block, line) and x0 - before[1] < 1.3 * (y1 - y0):
            last = lines[-1]
            last.boxes += [_round(unframed((before[1], y0, x0, y1), side))] + boxes
            last.text += " " + word
        else:
            lines.append(Line(word, boxes, first_block + block, True, side))
        before = ((block, line), x1)
    return lines


def _beside(words: list, lines: list[Line]) -> list:
    """The words read where the page has no text."""
    boxes = [line.box for line in lines]
    solid = [re.sub(r"[\W_]", "", line.text) for line in lines]
    out = []
    for rect, word, *line in words:
        same = re.sub(r"[\W_]", "", word)                # read again, in a box widened by what is beside it
        if same and any(same == s and b[1] < rect[3] and rect[1] < b[3]
                        and min(b[2], rect[2]) - max(b[0], rect[0]) > 0.8 * (b[2] - b[0]) for s, b in zip(solid, boxes)):
            continue
        area = max(1e-6, (rect[2] - rect[0]) * (rect[3] - rect[1]))
        if not any((min(rect[2], b[2]) - max(rect[0], b[0])) > 0 and (min(rect[3], b[3]) - max(rect[1], b[1])) > 0
                   and (min(rect[2], b[2]) - max(rect[0], b[0])) * (min(rect[3], b[3]) - max(rect[1], b[1])) >= 0.3 * area
                   for b in boxes):
            out.append((rect, word, *line))
    return out


_PAINTS = re.compile(rb"(?<![\w/])(?:BT|Do|BI)(?![\w])")


def _hides(page: pymupdf.Page, layers_off: bool) -> bool:
    """Whether the page may hold text or pictures that MuPDF does not filter or that do not show:
    invisible letters, a hidden layer, text or pictures inside a pattern, a mask or a glyph, a
    picture written in the content of the page."""
    if scanedit._letters(page)[1] or (layers_off and _layered(page)):
        return True
    doc = page.parent
    if any(not i["xref"] and i["width"] >= 60 and i["height"] >= 12 for i in page.get_image_info(xrefs=True)):
        return True
    for xref, kind in structure._painted(page):
        if kind in ("pattern", "group") and _PAINTS.search(doc.xref_stream(xref) or b""):
            return True
    for font in page.get_fonts(full=True):
        if font[2] == "Type3":
            kind, value = doc.xref_get_key(font[0], "CharProcs")
            text = doc.xref_object(int(value.split()[0]), compressed=True) if kind == "xref" else value
            for x in re.findall(r"(\d+) 0 R", text):
                if doc.xref_is_stream(int(x)) and re.search(rb"(?<![\w/])BT(?!\w)", doc.xref_stream(int(x)) or b""):
                    return True
    return False


_TABLE = 4096                # bytes of the samples of a plain gradient; a picture has more


def _wordy(data: bytes) -> bool:
    """Whether samples hold a word or a number, on one byte or two; colours that go up or down by small
    steps give letters in their order."""
    for m in re.finditer(rb"[0-9A-Za-z]{4,}|(?:\0[0-9A-Za-z]){4,}|(?:[0-9A-Za-z]\0){4,}", data):
        steps = [b - a for a, b in itertools.pairwise(m.group().replace(b"\0", b""))]
        if not (all(0 <= s <= 6 for s in steps) or all(-6 <= s <= 0 for s in steps)):
            return True
    return False


def _shaded(doc: pymupdf.Document) -> bool:
    """Whether a shading of ``doc``, a page alone, may hold data. MuPDF removes none, and a mesh or a
    function of two numbers may draw a name (step 51, B30). A gradient along a line or a circle only
    draws bands: it stays, unless its table is as large as a picture or has words among its bytes."""
    todo = []
    for xref in range(1, doc.xref_length()):
        source = doc.xref_object(xref, compressed=True)
        kinds = re.findall(r"/ShadingType\s*([^/<>\[\]]+)", source)
        if any(kind.strip() not in ("2", "3") for kind in kinds):
            return True
        if kinds:
            todo.append(source)
    seen: set[int] = set()
    while todo:
        for value in re.findall(r"/Functions?\s*(\[[^\]]*\]|\d+ \d+ R)", todo.pop()):
            for x in map(int, re.findall(r"(\d+) \d+ R", value)):
                if x in seen:
                    continue
                seen.add(x)
                data = (doc.xref_stream(x) or b"") if doc.xref_is_stream(x) else b""
                program = "/FunctionType 4" in doc.xref_object(x, compressed=True)
                if len(data) > _TABLE or (re.search(rb"%|\(|\d{4}", data) if program else _wordy(data)):
                    return True
                held = doc.xref_object(x, compressed=True)
                todo.append(held if "/Function" in held else "/Functions " + held)
    return False


def _layered(page: pymupdf.Page) -> bool:
    doc = page.parent
    return any("/OCG" in doc.xref_object(x, compressed=True) or "/OCMD" in doc.xref_object(x, compressed=True)
               for x in range(1, doc.xref_length()))


def _crops(page: pymupdf.Page) -> bool:
    """Whether a picture goes well out of the page: what is cut there stays in the file."""
    for info in page.get_image_info():
        box = pymupdf.Rect(info["bbox"])
        if box.is_empty or box.is_infinite:
            continue
        if abs(box & textedit.page_space(page).rect) < 0.9 * abs(box):
            return True
    return False


def _mode(page: pymupdf.Page, lines: list[Line], layers_off: bool) -> tuple[str, bool]:
    """(``text`` or ``image``, whether its own text can be trusted)."""
    letters = [c for line in lines for c in line.text if not c.isspace()]
    if not letters:
        drawn = bool(page.get_image_info()) or bool(page.get_drawings())
        return ("image" if drawn else "text"), False
    unknown = sum(not textedit._readable(c) for c in letters)
    if unknown > 0.05 * len(letters):
        return "image", False
    if _hides(page, layers_off) or _shaded(page.parent):
        return "image", scanedit._letters(page)[1] == 0 and not (layers_off and _layered(page))
    return ("image" if _crops(page) else "text"), True


def _pictures(page: pymupdf.Page, known: dict) -> list[dict]:
    """The logos, signatures and codes to scan of the page: ``{id, what, xref, rect, thumb}``."""
    whole = abs(page.rect)
    turn = page.rotation_matrix
    out: list[dict] = []

    def add(ident: str, what: str, rect: pymupdf.Rect, xref: int = 0) -> None:
        rect = (rect & page.rect).normalize()
        if rect.is_empty or rect.width < 6 or rect.height < 5:
            return
        zoom = min(THUMB[0] / rect.width, THUMB[1] / rect.height, 4)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=rect, alpha=False)
        out.append({"id": ident, "what": what, "xref": xref, "rect": _round(rect),
                    "thumb": base64.b64encode(pix.tobytes("png")).decode("ascii")})

    for rect in known["signatures"]:
        r = pymupdf.Rect(rect)
        add(f"sign-{round(r.width)}x{round(r.height)}-{round(r.x0)}-{round(r.y0)}", "signature", r)
    for info in page.get_image_info(hashes=True, xrefs=True):
        rect = (pymupdf.Rect(info["bbox"]) * turn).normalize()
        if abs(rect) < SMALL_IMAGE * whole and not any(
                abs(rect & pymupdf.Rect(s)) > 0.5 * abs(rect) for s in known["signatures"]):
            add("image-" + info["digest"].hex()[:16], "image", rect, info["xref"])
    drawings = page.get_drawings()
    if len(drawings) <= 6000:
        curved = [d for d in drawings if any(i[0] in ("c", "qu") for i in d["items"])
                  and d["rect"].width < 0.4 * page.rect.width and d["rect"].height < 0.2 * page.rect.height]
        dots = [d for d in drawings if any(i[0] == "re" and i[1].width < 6 and i[1].height < 6 for i in d["items"])]
        for name, some, least in (("logo", curved, 8), ("code", dots, 100)):
            if not some or sum(len(d["items"]) for d in some) < least:
                continue
            for box in page.cluster_drawings(drawings=some, x_tolerance=3, y_tolerance=3):
                inside = [d for d in some if d["rect"] in box]
                count = sum(len(d["items"]) for d in inside)
                shown = (pymupdf.Rect(box) * turn).normalize()
                at_edge = shown.y1 < 0.22 * page.rect.height or shown.y0 > 0.88 * page.rect.height
                if count < least or abs(shown) > SMALL_IMAGE * whole or (name == "logo" and not at_edge):
                    continue
                if name == "logo" and len(re.sub(r"\s", "", page.get_textbox(pymupdf.Rect(box)))) >= 8:
                    continue                             # a frame around some text
                if name == "code" and not 0.7 < shown.width / max(shown.height, 1) < 1.4:
                    continue
                add(f"{name}-{round(shown.width)}x{round(shown.height)}-{count}", name, shown + (-1, -1, 1, 1))
    return out


def child_read(say, data: bytes, tessdata: str, chosen: list[int] | None = None) -> dict:
    """``{pages: [{mode, lines, words, unread}], pictures}``: ``lines`` as (text, boxes, block, read
    by the recognition), ``words`` what the recognition read, to be given to ``child_make``. A page
    out of ``chosen`` is None."""
    doc, known = prepare(data)
    layers_off = any(not ocg.get("on", True) for ocg in doc.get_ocgs().values())
    pages, pictures = [], {}
    todo = range(doc.page_count) if chosen is None else chosen
    done = 0
    for n in range(doc.page_count):
        if n not in todo:
            pages.append(None)
            continue
        say("lecture", done, len(todo))
        done += 1
        one = alone(doc, n)
        page = one[0]
        lines, _native = _raw(page)
        mode, trusted = _mode(page, lines, layers_off)
        shown = doc[n] if layers_off else page           # a page alone forgets which layers are off
        if not trusted:
            lines = []
        words = None
        letters = sum(len(line.text) for line in lines)
        if mode == "image" or scanedit._coverage(page) >= 0.1 or (letters < 200 and ocr._draws_letters(page)):
            words = _beside(recognised(shown, tessdata, READ_DPI), lines)
            lines = lines + lines_of(words, 100_000)
        for picture in _pictures(page, known[n]):
            row = pictures.setdefault(picture["id"], {**picture, "pages": []})
            row["pages"].append(n)
        pages.append({"mode": mode, "trusted": trusted, "words": words, "marks": len(known[n]["marks"]),
                      "unread": mode == "image" and sum(len(li.text) for li in lines if _sensible(li.text)) < 12,
                      "lines": [(line.text, line.boxes, line.block, line.ocr, line.dir) for line in lines]})
        one.close()
    return {"pages": pages, "pictures": [{k: p[k] for k in ("id", "what", "pages", "thumb")} for p in pictures.values()]}


# ---- writing a page ---------------------------------------------------------------------------

def _middle(chars: list[dict]) -> list[pymupdf.Rect]:
    """The zones that take these characters and no other: the heart of their boxes, in one
    rectangle when they lie along an axis."""
    hearts = []
    for ch in chars:
        r = pymupdf.Rect(ch["box"])
        w, h = max(r.width, 0.2), max(r.height, 0.2)
        cx, cy = (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2
        hearts.append(pymupdf.Rect(cx - 0.15 * w, cy - 0.15 * h, cx + 0.15 * w, cy + 0.15 * h))
    dx, dy = chars[0]["dir"]
    if min(abs(dx), abs(dy)) > 0.01:
        return hearts
    whole = pymupdf.Rect(hearts[0])
    for r in hearts[1:]:
        whole |= r
    return [whole]


def _erased(page: pymupdf.Page, native: list, pieces: list) -> bool:
    """Remove the characters of ``pieces`` in one go; False when another one moved or is lost
    (MuPDF forgets an advance when it cuts a string)."""
    gone = {(line, k) for line, start, end, _new, _item in pieces for k in range(start, end)}
    keep = [ch for n, chars in enumerate(native) for k, ch in enumerate(chars)
            if (n, k) not in gone and not ch["c"].isspace()]
    for line, start, end, _new, _item in pieces:
        for zone in _middle(native[line][start:end]):
            textedit._redact_annot(page, zone, fill=False)
    page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                          text=pymupdf.PDF_REDACT_TEXT_REMOVE)
    return _in_place(page, keep)


def _in_place(page: pymupdf.Page, keep: list[dict]) -> bool:
    left: dict[tuple, int] = {}
    for chars in _raw(page)[1]:
        for ch in chars:
            if not ch["c"].isspace():
                x, y = ch["origin"]
                left[(ch["c"], round(x), round(y))] = left.get((ch["c"], round(x), round(y)), 0) + 1
    for ch in keep:
        x, y = round(ch["origin"][0]), round(ch["origin"][1])
        for spot in ((ch["c"], x + i, y + j) for i in (0, -1, 1) for j in (0, -1, 1)):
            if left.get(spot):
                left[spot] -= 1
                break
        else:
            return False
    return not any(left.values())


SMALL = 0.75                 # of the size of the text: below, a replacement reads badly


def _write_new(page: pymupdf.Page, native: list, pieces: list) -> bool:
    """The replacements, at the place, in the size, the colour and the font of what they replace,
    narrowed when they are longer than the room; whether one had to be written very small."""
    small = False
    texts: dict[tuple, set] = {}
    for line, start, _end, new, _item in pieces:
        span = native[line][start]["span"]
        texts.setdefault((span["font"], span["flags"]), set()).update(new)
    plans: dict[tuple, fonts.FontPlan] = {}
    edge = textedit.page_space(page).rect
    for line, start, end, new, item in pieces:
        if not new.strip():
            continue
        chars = native[line]
        first, last = chars[start], chars[end - 1]
        span, direction = first["span"], first["dir"]
        backwards = textedit._along(direction, *last["origin"]) < textedit._along(direction, *first["origin"])
        if backwards:                                    # written from the right: it begins at its last letter
            first, last = last, first
        name = (span["font"], span["flags"])
        if name not in plans:
            plans[name] = fonts.choose(page, "".join(sorted(texts[name])), span)
        plan = plans[name]
        height = pymupdf.Rect(first["box"])
        size = span["size"]
        tall = height.height if abs(direction[0]) >= abs(direction[1]) else height.width
        if not 0.5 < tall / max(size, 0.01) < 2.5:       # the size of a Type3 font has its own scale
            size = tall / 1.2
        begin = textedit._along(direction, *first["origin"])
        stop = textedit._extent(direction, last["box"])[1]
        if backwards:
            after = min((ch for ch in [*chars[:start], *chars[end:]] if not ch["c"].isspace()
                         and textedit._along(direction, *ch["origin"]) >= stop - 0.1),
                        key=lambda ch: textedit._along(direction, *ch["origin"]), default=None)
        else:
            after = next((ch for ch in chars[end:] if not ch["c"].isspace()), None)
        if after is not None:
            room = textedit._along(direction, *after["origin"]) - begin - 0.2 * size
        else:
            limits = [textedit._extent(direction, edge)[1] - 0.5 * size]
            low, high = textedit._across(direction, *first["origin"]) - 0.8 * size, \
                textedit._across(direction, *first["origin"]) + 0.2 * size
            for other, others in enumerate(native):
                if other != line and others[0]["dir"] == direction:
                    at = textedit._along(direction, *others[0]["origin"])
                    if at >= stop - 0.1 and low < textedit._across(direction, *others[0]["origin"]) < high:
                        limits.append(at - 0.3 * size)
            room = min(limits) - begin
        width = plan.width(new, size)
        room = max(room, stop - begin)
        scale = 1.0
        if width > room:
            scale = max(0.72, room / width)
            if width * scale > room:
                small = small or room / (width * scale) < SMALL
                size *= room / (width * scale)
        origin = first["origin"]
        if family_of(item.genre) == "amount" and width < stop - begin:      # a column of amounts
            shift = stop - begin - width
            origin = (origin[0] + shift * direction[0], origin[1] + shift * direction[1])
        textedit.write(page, origin, new, size, f"#{span['color'] & 0xFFFFFF:06x}", direction, plan, scale)
    return small


def _outside(page: pymupdf.Page, native: list) -> list[pymupdf.Rect]:
    """The zones of the characters written out of the page: they do not show and go."""
    edge = textedit.page_space(page).rect
    return [zone for chars in native for ch in chars
            if not ch["c"].isspace() and (pymupdf.Rect(ch["box"]) & edge).is_empty for zone in _middle([ch])]


def text_page(one: pymupdf.Document, pieces: list, marks: list, pictures: list[dict]) -> pymupdf.Document:
    """The page of ``one`` with its values replaced, its text kept. Raises when a character it
    must keep moves, whichever way it is done."""
    copy = one.tobytes()
    for careful in (False, True):
        work = pymupdf.open(stream=copy, filetype="pdf")
        page = work[0]
        _lines, native = _raw(page)
        back = page.derotation_matrix
        for xref in {p["xref"] for p in pictures if p["xref"]}:
            page.delete_image(xref)
        zones = [(pymupdf.Rect(m) * back, True) for m in marks]
        zones += [(pymupdf.Rect(p["rect"]) * back, False) for p in pictures if not p["xref"]]
        for zone, black in zones:
            textedit._redact_annot(page, zone.normalize(), fill=False)
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS,
                                  graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED,
                                  text=pymupdf.PDF_REDACT_TEXT_REMOVE)
        lost = _outside(page, native)
        if zones or lost:
            for zone in lost:
                textedit._redact_annot(page, zone, fill=False)
            if lost:
                page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                                      text=pymupdf.PDF_REDACT_TEXT_REMOVE)
            left = {(ch["c"], round(ch["origin"][0]), round(ch["origin"][1]))
                    for chars in _raw(page)[1] for ch in chars}
            pieces = [p for p in pieces if any(
                (ch["c"], round(ch["origin"][0]), round(ch["origin"][1])) in left for ch in native[p[0]][p[1]:p[2]])]
            native = [[{**ch, "c": ch["c"] if (ch["c"], round(ch["origin"][0]), round(ch["origin"][1])) in left else " "}
                       for ch in chars] for chars in native]
        if not careful:
            if not _erased(page, native, pieces):
                work.close()
                continue
        else:
            for line, start, end, _new, _item in pieces:
                for zone in _middle(native[line][start:end]):
                    textedit.erase(page, zone)
            gone = {(line, k) for line, start, end, _n, _i in pieces for k in range(start, end)}
            if not _in_place(page, [ch for n, chars in enumerate(native) for k, ch in enumerate(chars)
                                    if (n, k) not in gone and not ch["c"].isspace()]):
                raise CannotRead("a character moved")
        small = _write_new(page, native, pieces)
        for zone, black in zones:
            if black:
                textedit._paint(page, zone, (0, 0, 0))
        textedit._normalize(page)                        # what the page does not paint leaves its resources
        _plain_marks(work)
        work.small = small
        return work
    raise CannotRead("a character moved")


def _plain_marks(doc: pymupdf.Document) -> None:
    """The marked content loses its properties: replacement texts, layers, private data."""
    for xref in range(1, doc.xref_length()):
        if not doc.xref_is_stream(xref) or doc.xref_get_key(xref, "Subtype")[1] == "/Image" \
                or doc.xref_get_key(xref, "Length1")[0] != "null":
            continue
        data = doc.xref_stream(xref)
        if not data or not re.search(rb"(?<!\w)(?:BDC|DP)(?!\w)", data):
            continue
        source = data.decode("latin-1")
        tokens = structure._pdf_tokens(source, content=True)
        cuts = []
        for k, (word, start, end) in enumerate(tokens):
            if word not in ("BDC", "DP") or not k:
                continue
            j = k - 1
            if tokens[j][0] == ">>":
                depth = 0
                while j >= 0:
                    depth += {">>": 1, "<<": -1}.get(tokens[j][0], 0)
                    if not depth:
                        break
                    j -= 1
                if j < 0:
                    raise CannotRead("a marked content cannot be read")
            cuts.append((tokens[j][1], end, "BMC" if word == "BDC" else "MP"))
        for start, end, word in reversed(cuts):
            source = source[:start] + word + source[end:]
        doc.update_stream(xref, source.encode("latin-1"))


# -- a page as an image --

def _native_dpi(page: pymupdf.Page) -> int:
    """The resolution of the main picture of the page, between 150 and 300; 200 without one."""
    best, dpi = 0.0, 200.0
    for info in page.get_image_info():
        box = pymupdf.Rect(info["bbox"])
        if abs(box) > best and box.width > 1:
            best, dpi = abs(box), max(info["width"], info["height"]) / max(box.width, box.height) * 72
    if best < 0.3 * abs(page.rect):
        dpi = 200
    return _dpi_of(page, int(min(300, max(150, dpi))))


def _tones(pixels, box: tuple[int, int, int, int]) -> tuple[tuple, tuple]:
    """(paper, ink) around and in ``box``: the most frequent colour near it, the darkest in it."""
    import numpy as np

    x0, y0, x1, y1 = box
    m = max(3, (y1 - y0) // 4)
    zone = pixels[max(0, y0 - m):y1 + m, max(0, x0 - m):x1 + m].reshape(-1, 3)
    if not len(zone):
        return (255, 255, 255), (0, 0, 0)
    coarse = (zone // 16).astype(int)
    codes = coarse[:, 0] * 256 + coarse[:, 1] * 16 + coarse[:, 2]
    top = np.bincount(codes).argmax()
    paper = tuple(int(v) for v in np.median(zone[codes == top], axis=0))
    inside = pixels[max(0, y0):y1, max(0, x0):x1].reshape(-1, 3).astype(int)
    if not len(inside):
        return paper, (0, 0, 0)
    far = np.abs(inside - np.array(paper)).sum(axis=1)
    inked = inside[far >= max(120, np.percentile(far, 92))]
    return paper, tuple(int(v) for v in np.median(inked, axis=0)) if len(inked) else (0, 0, 0)


def _word_boxes(line: Line) -> list[tuple]:
    return [(min(b[0] for b in some), min(b[1] for b in some), max(b[2] for b in some), max(b[3] for b in some))
            for m in re.finditer(r"\S+", line.text) if (some := line.boxes[m.start():m.end()])]


def _tangled(lines: list[Line]) -> bool:
    """Whether the recognition took two lines that touch for one: words far taller, for their letters,
    than the others of the page. What it read there is worth nothing."""
    tall, side = [], next((line.dir for line in lines if line.ocr), None)      # the side the page is read on
    for line in lines:
        if line.ocr and line.dir == side:
            for m, box in zip(re.finditer(r"\S+", line.text), _word_boxes(line)):
                x0, y0, x1, y1 = framed(box, line.dir)
                if len(m.group()) >= 4 and x1 > x0:
                    tall.append((y1 - y0) * sum(_widths(m.group())) / (x1 - x0))
    tall.sort()
    return len(tall) > 3 and sum(t > max(2.0, 1.6 * tall[len(tall) // 4]) for t in tall) >= 2


def image_page(page: pymupdf.Page, lines: list[Line], pieces: list, marks: list,
               pictures: list[dict], doubles: int = 0) -> pymupdf.Document:
    """The ``page`` drawn, its values painted over and replaced, as a picture with the
    other words as a hidden layer. The last ``doubles`` lines are other readings of the page: their
    values go, their words are not written twice."""
    import cv2
    import numpy as np

    dpi = _native_dpi(page)
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=False)
    zoom = dpi / 72
    pixels = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.stride)[:, :pix.width * 3] \
        .reshape(pix.height, pix.width, 3).copy()

    def cells(box, grow: float = 0.0) -> tuple[int, int, int, int]:
        x0, y0, x1, y1 = box
        return (max(0, int((x0 - grow) * zoom)), max(0, int((y0 - grow) * zoom)),
                min(pix.width, math.ceil((x1 + grow) * zoom)), min(pix.height, math.ceil((y1 + grow) * zoom)))

    # below, a box is in the frame of its line, turned so that the text goes to the right
    def between(x: float, box, side, way: int = 0) -> float:
        """The column without ink the nearest to ``x``, where a word is cut in two. ``way``: the side of the
        letters that stay; the place of a letter is a guess on a scan, one of them goes rather than one of
        the value."""
        tall = box[3] - box[1]
        here = unframed((x - (0.6 if way < 0 else 0.1 if way else 0.45) * tall, box[1],
                         x + (0.6 if way > 0 else 0.1 if way else 0.45) * tall, box[3]), side)
        x0, y0, x1, y1 = cells(here)
        zone = pixels[y0:y1, x0:x1].astype(int)
        if not zone.size:
            return x
        dark = np.abs(zone - np.array(_tones(pixels, cells(unframed(box, side)))[0])).sum(axis=2) \
            .max(axis=0 if side[0] else 1)
        blank = np.flatnonzero(dark < max(60, dark.max() * 0.3))
        if not len(blank):
            return x + way * 0.3 * tall
        places = ((x0 if side[0] else y0) + blank + 0.5) / zoom * (side[0] or side[1])
        return float(places[np.abs(places - x).argmin()])

    def upright(box, side) -> tuple:
        """(pixels of ``box`` turned so that its text goes to the right, the corner of what they show)."""
        x0, y0, x1, y1 = cells(unframed(box, side))
        k = SIDES.index(tuple(side)) if tuple(side) in SIDES else 0
        corner = framed((x0 / zoom, y0 / zoom, x1 / zoom, y1 / zoom), side)[:2]
        return np.rot90(drawn[y0:y1, x0:x1], k=(0, -1, 2, 1)[k]), corner

    def rows_of(box, side) -> tuple:
        """The pixels of ``box`` and of half a line over and under it, and the rows of the box."""
        tall = box[3] - box[1]
        zone, (x, y) = upright((box[0], box[1] - 0.6 * tall, box[2], box[3] + 0.6 * tall), side)
        return zone, x, y, max(0, round((box[1] - y) * zoom)), min(len(zone), round((box[3] - y) * zoom))

    def solid(line: int, start: int, end: int) -> tuple | None:
        side = lines[line].dir
        boxes = [framed(b, side) for b, c in zip(lines[line].boxes[start:end], lines[line].text[start:end])
                 if not c.isspace()]
        return boxes and (min(b[0] for b in boxes), min(b[1] for b in boxes),
                          max(b[2] for b in boxes), max(b[3] for b in boxes))

    measured: dict[int, list] = {}

    def inks(line: int) -> list:
        """(start, end, ink) of the words of a line read by the recognition."""
        if line not in measured:
            measured[line] = []
            for m in re.finditer(r"\S+", lines[line].text) if lines[line].ocr else ():
                box = solid(line, *m.span())
                zone, x, y, first, last = rows_of(box, lines[line].dir)
                if zone.size and last > first:
                    paper = _tones(drawn, cells(unframed(box, lines[line].dir)))[0]
                    ink = biffage_encre.word(m.group(), zone, first, last, x, y, zoom, paper)
                    if ink:
                        measured[line].append((*m.span(), ink))
        return measured[line]

    def around(line: int) -> list:
        """The words of the same row, else of the nearest lines: they tell the font of a number."""
        side = lines[line].dir
        middle = lambda n: sum(framed(lines[n].box, side)[1::2]) / 2  # noqa: E731
        near = sorted((n for n in range(len(lines)) if n != line and lines[n].ocr and lines[n].dir == side),
                      key=lambda n: abs(middle(n) - middle(line)))[:6]
        return [w for n in near for _s, _e, w in inks(n)]

    def ends(line: int, start: int, end: int, box, glued: list, rows: tuple | None, y: float, wide: list) -> tuple:
        """Where the value stops on the sides where its word goes on: ``glued``, left then right. Without
        the ``rows`` of its letters, nobody can tell: the word goes whole."""
        text, side = lines[line].text, lines[line].dir
        a = start - len(re.search(r"\S*$", text[:start]).group())
        z = end + len(re.match(r"\S*", text[end:]).group())
        word, out = solid(line, a, z), [wide[0], wide[2]]
        if not rows:
            return word[0] - 1, word[2] + 1
        zone, (x, top) = upright((word[0], y + rows[0] / zoom, word[2], y + rows[1] / zoom), side)
        ink = biffage_encre.ink_of(zone, _tones(drawn, cells(unframed(box, side)))[0]) if zone.size else None
        shown = text[a:z][::-1] if RTL.search(text[a:z]) else text[a:z]
        before, after = (z - end, start - a) if shown != text[a:z] else (start - a, z - end)
        if glued[0]:
            at = ink is not None and biffage_encre.cut(ink, before, shown, rows[1] - rows[0])
            out[0] = x + at / zoom if at else between(box[0], box, side, -1)
        if glued[1]:
            at = ink is not None and biffage_encre.cut(ink[:, ::-1], after, shown[::-1], rows[1] - rows[0])
            out[1] = x + (ink.shape[1] - at) / zoom if at else between(box[2], box, side, 1)
        return tuple(out)

    drawn = pixels.copy()                                # what is measured, before anything is painted over
    more: list = []                                      # what goes out of the box of its value
    gone: dict[int, list[tuple[int, int]]] = {}
    writes = []
    for line, start, end, new, item in pieces:
        side = lines[line].dir
        boxes = [framed(b, side) for b, c in zip(lines[line].boxes[start:end], lines[line].text[start:end])
                 if not c.isspace()]
        if not boxes:
            continue
        box = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))
        gone.setdefault(line, []).append((start, end))
        text, grow = lines[line].text, 0.06 * (box[3] - box[1]) + 0.4
        wide = [box[0] - grow, box[1] - grow, box[2] + grow, box[3] + grow]
        backwards = len(boxes) > 1 and boxes[-1][0] < boxes[0][0]
        glued = [bool(start) and not text[start - 1].isspace(), end < len(text) and not text[end].isspace()]
        if backwards:
            glued.reverse()
        if lines[line].ocr:                              # no line over or under it is cut
            tall = box[3] - box[1]
            zone, x, y, first, last = rows_of((box[0] - 0.5 * tall, box[1], box[2] + 0.5 * tall, box[3]), side)
            paper = _tones(drawn, cells(unframed(box, side)))[0]
            ink = biffage_encre.ink_of(zone, paper) if zone.size and last > first else None
            into = [max(0, int((box[0] - x) * zoom)), math.ceil((box[2] - x) * zoom)]
            rows = biffage_encre.band(ink[:, into[0]:into[1]], first, last) if ink is not None else None
            if rows and (rows[1] - rows[0]) / zoom > 1.6 * (box[2] - box[0]) / max(0.2, sum(_widths(text[start:end].strip()))):
                rows = None                              # too tall for letters that wide: two lines that touch
            if rows:
                top, bottom, least, most = rows
                over, under = min(top, least + 1), max(bottom, most - 1)
                wide[1] = max(min(wide[1], y + top / zoom - grow), y + over / zoom + 0.01)
                wide[3] = min(max(wide[3], y + bottom / zoom + grow), y + under / zoom - 0.01)
            letters = rows[:2] if rows else (first, last)
            if any(glued):
                wide[0], wide[2] = ends(line, start, end, box, glued, letters if rows else None, y, wide)
            if ink is not None:
                more.append(((side, x, y, biffage_encre.beyond(
                    ink, max(0, math.floor((wide[1] - y) * zoom)), max(0, math.ceil((wide[3] - y) * zoom)),
                    max(0, math.floor((wide[0] - x) * zoom)), max(0, math.ceil((wide[2] - x) * zoom)),
                    letters[1] - letters[0])), paper))
        else:
            if glued[0]:
                wide[0] = between(box[0] - 0.12 * (box[3] - box[1]), box, side)
            if glued[1]:
                wide[2] = between(box[2] + 0.12 * (box[3] - box[1]), box, side)
        writes.append((box, new, item, _tones(pixels, cells(unframed(box, side))), line, start, end,
                       unframed(wide, side)))
    for _box, _new, _item, (paper, _ink), _line, _start, _end, wide in writes:
        x0, y0, x1, y1 = cells(wide)
        pixels[y0:y1, x0:x1] = paper
    round_it = max(1, round(0.5 * zoom))
    for (side, x, y, mask), paper in more:               # their accents and tails, among the letters of another line
        if not mask.any():
            continue
        x0, y0 = (round(v * zoom) for v in unframed((x, y, x + mask.shape[1] / zoom, y + mask.shape[0] / zoom), side)[:2])
        mask = np.rot90(mask, k=(0, 1, 2, -1)[SIDES.index(tuple(side))]).astype(np.uint8)
        mask = cv2.dilate(mask, np.ones((2 * round_it + 1, 2 * round_it + 1), np.uint8)).astype(bool)
        spot = pixels[y0:y0 + mask.shape[0], x0:x0 + mask.shape[1]]
        spot[mask[:spot.shape[0], :spot.shape[1]]] = paper
    for p in pictures:
        x0, y0, x1, y1 = cells(p["rect"], 0.5)
        pixels[y0:y1, x0:x1] = _tones(pixels, (x0, y0, x1, y1))[0]
    for m in marks:
        x0, y0, x1, y1 = cells(m)
        pixels[y0:y1, x0:x1] = 0

    far, ruled = biffage_encre.bared(drawn, zoom)
    rows = [[(m.group(), cells(b)) for m, b in zip(re.finditer(r"\S+", li.text), _word_boxes(li))]
            for li in lines if li.ocr and li.dir == SIDES[0]]
    unread = any(biffage_encre.struck(ruled, cells(b, 0)) for li in lines if li.ocr for b in _word_boxes(li)) \
        or biffage_encre.crossed(far, rows, zoom) \
        or biffage_encre.unread(far, [cells(b) for li in lines for b in _word_boxes(li)]
                                  + [cells(p["rect"]) for p in pictures] + [cells(m) for m in marks], zoom)
    clean = pymupdf.Pixmap(pymupdf.csRGB, pix.width, pix.height, pixels.tobytes(), False)
    step = pixels[::7, ::7].astype(int)
    if (step.max(axis=2) - step.min(axis=2)).max() < 24:
        clean = pymupdf.Pixmap(pymupdf.csGRAY, clean)
    out = pymupdf.open()
    sheet = out.new_page(width=page.rect.width, height=page.rect.height)
    sheet.insert_image(sheet.rect, stream=clean.tobytes("jpeg", jpg_quality=85))

    out.small = False
    out.unsure = unread or _tangled(lines)
    filled = {w[4] for w in writes if w[1].strip()}
    empty = {n for n, spans in gone.items() if n not in filled and all(
        c.isspace() or any(s <= k < e for s, e in spans) for k, c in enumerate(lines[n].text))}
    for box, new, item, (_paper, ink), line, _start, end, _wide in writes:
        if not new.strip():
            continue
        flags = 0
        plan = fonts.replacement(new, flags)
        old, side = lines[line].text[_start:end], lines[line].dir
        tall = box[3] - box[1]
        x, look, own = box[0], 1.0, [w for s, e, w in inks(line) if s < end and _start < e]
        hand = biffage_encre.hand([w for _s, _e, w in inks(line)], around(line)) if own else None
        if hand and hand.draws(new) and 0.3 * tall < hand.size < 2.2 * tall:
            plan, size, look = hand.plan, hand.size, hand.scale
            base, ink = hand.baseline(own), hand.colour
            x = own[0].x0 - hand.left(new)
        elif lines[line].ocr:                            # the box is the one of the ink
            size = (box[2] - box[0]) / max(0.2, sum(_widths(old.strip())))
            size = min(tall / 0.7, max(tall / 1.15, size))
            base = box[3] - (0.21 * size if re.search(r"[gjpqyç,;()]", lines[line].text) else 0)
        else:
            size = tall / (plan.font.ascender - plan.font.descender)
            base = box[3] + plan.font.descender * size
        after = [framed(b, side)[0] for b, c in zip(lines[line].boxes[end:], lines[line].text[end:])
                 if not c.isspace()][:1]
        if RTL.search(old):
            after = [left for b, c in zip(lines[line].boxes, lines[line].text) if not c.isspace()
                     and (left := framed(b, side)[0]) >= box[2] - 0.5]
        after += [other[0] for other in (framed(li.box, side) for n, li in enumerate(lines)
                                         if n != line and n not in empty and not (li.ocr and li.dir != side))
                  if other[0] >= box[2] - 0.5 and min(other[3], box[3]) - max(other[1], box[1]) > 0.3 * tall]
        near = min(after + [framed(page.rect, side)[2]])
        gap = min(0.5 if hand and hand.family == "mono" else 0.3, max(0.25, (near - box[2]) / size)) * size
        room = max(near - gap, box[2]) - x
        width = plan.width(new, size) * look
        scale = 1.0
        if width > room:
            scale = max(0.72, room / width)
            if width * scale > room:
                out.small = out.small or room / (width * scale) < SMALL
                size *= room / (width * scale)
        if family_of(item.genre) == "amount" and width < box[2] - box[0]:
            x = box[2] - width
        textedit.write(sheet, unframed((x, base, x, base), side)[:2], new, size, tuple(v / 255 for v in ink), side,
                       plan, scale * look)

    hidden = [pymupdf.Rect(m) for m in marks] + [pymupdf.Rect(p["rect"]) for p in pictures]
    painted = [pymupdf.Rect(w[7]) for w in writes] if doubles else []
    words = []
    for n, line in enumerate(lines[:len(lines) - doubles]):
        if line.dir != SIDES[0]:                         # the layer only goes to the right
            continue
        for m in re.finditer(r"\S+", line.text):
            if any(m.start() < e and s < m.end() for s, e in gone.get(n, ())):
                continue
            boxes = line.boxes[m.start():m.end()]
            rect = pymupdf.Rect(min(b[0] for b in boxes), min(b[1] for b in boxes),
                                max(b[2] for b in boxes), max(b[3] for b in boxes))
            if not (rect & page.rect).is_empty and not any(abs(rect & h) > 0.3 * abs(rect) for h in hidden + painted):
                words.append((rect, m.group()))
    if words:
        ocr._write_layer(sheet, words, lenient=True)
    return out


# ---- the copy ---------------------------------------------------------------------------------

_PRIVATE = ("Metadata", "PieceInfo", "LastModified", "Thumb", "StructParent", "StructParents", "Alternates", "OPI",
            "OC", "AF", "AA", "SpiderInfo", "Properties", "Measure", "PtData", "ID", "Tabs", "Alt", "ActualText", "E")


def _scrub(doc: pymupdf.Document) -> None:
    """What an object of a page may carry beside what it shows, down to the header of a photo."""
    for xref in range(1, doc.xref_length()):
        try:
            keys = doc.xref_get_keys(xref)
        except Exception:  # a free entry
            continue
        for key in _PRIVATE:
            if key in keys:
                doc.xref_set_key(xref, key, "null")
        if "Resources" in keys and doc.xref_get_key(xref, "Resources")[0] == "dict" \
                and doc.xref_get_key(xref, "Resources/Properties")[0] != "null":
            doc.xref_set_key(xref, "Resources/Properties", "null")
        kind = doc.xref_get_key(xref, "Subtype")[1] if "Subtype" in keys else ""
        for key in keys:                                 # what a program noted for itself, a path often
            if kind in _OWN and key not in _OWN[kind] and doc.xref_is_stream(xref):
                doc.xref_set_key(xref, key, "null")
        if kind == "/Image":
            _bare(doc, xref)


_STREAM = {"Type", "Subtype", "Length", "Filter", "DecodeParms"}
_OWN = {"/Image": _STREAM | {"Width", "Height", "ColorSpace", "BitsPerComponent", "Intent", "ImageMask", "Mask", "Decode",
                             "Interpolate", "SMask", "SMaskInData", "Matte"},
        "/Form": _STREAM | {"FormType", "BBox", "Matrix", "Resources", "Group"}}


def _bare(doc: pymupdf.Document, xref: int) -> None:
    """The picture ``xref`` keeps its pixels only."""
    filters = re.findall(r"/(\w+)", doc.xref_get_key(xref, "Filter")[1])
    raw = doc.xref_stream_raw(xref) or b""
    if filters and filters[-1] in ("DCTDecode", "JPXDecode"):
        data = raw
        try:
            for name in filters[:-1]:
                data = {"FlateDecode": zlib.decompress, "ASCII85Decode": lambda d: base64.a85decode(
                    d.strip().removeprefix(b"<~").removesuffix(b"~>")), "ASCIIHexDecode": lambda d: binascii.unhexlify(
                        re.sub(rb"[\s>]", b"", d))}[name](data)
        except Exception:  # noqa: BLE001 - another filter: _parts sees the picture and refuses it
            return
        bare = plain_jpeg(data) if filters[-1] == "DCTDecode" else plain_jpx(data)
        if bare != raw or len(filters) > 1:
            parms = doc.xref_get_key(xref, "DecodeParms")
            doc.update_stream(xref, bare, new=False, compress=False)
            doc.xref_set_key(xref, "Filter", "/" + filters[-1])
            if len(filters) > 1 and parms[0] == "array":
                last = re.findall(r"<<.*?>>|null", parms[1])
                doc.xref_set_key(xref, "DecodeParms", last[-1] if last else "null")
        return
    if filters and set(filters) & {"CCITTFaxDecode", "JBIG2Decode"}:
        return
    size = _pixels_size(doc, xref)
    data = doc.xref_stream(xref) or b""
    if size and len(data) > size:                        # what follows the last row
        doc.update_stream(xref, data[:size])
        doc.xref_set_key(xref, "DecodeParms", "null")


def _pixels_size(doc: pymupdf.Document, xref: int) -> int | None:
    """The bytes a picture without compression needs, or None when its colours are not known."""
    try:
        width, height = (int(doc.xref_get_key(xref, k)[1]) for k in ("Width", "Height"))
        if doc.xref_get_key(xref, "ImageMask")[1] == "true":
            return (width + 7) // 8 * height
        bits, (kind, space) = int(doc.xref_get_key(xref, "BitsPerComponent")[1]), doc.xref_get_key(xref, "ColorSpace")
        if kind == "xref":
            space = doc.xref_object(int(space.split()[0]), compressed=True)
        name = re.match(r"\[?\s*/(\w+)", space).group(1)
        count = {"DeviceGray": 1, "CalGray": 1, "Indexed": 1, "Separation": 1, "DeviceRGB": 3, "CalRGB": 3, "Lab": 3,
                 "DeviceCMYK": 4}.get(name)
        if name == "ICCBased":
            count = int(doc.xref_get_key(int(re.search(r"(\d+) 0 R", space).group(1)), "N")[1])
        return (width * bits * count + 7) // 8 * height if count else None
    except (AttributeError, ValueError, IndexError, RuntimeError):
        return None


def plain_jpx(data: bytes) -> bytes:
    """The same JPEG 2000 without its XML and its private boxes nor the comments of its header."""
    if data[4:8] == b"jP  ":
        out, at = [], 0
        while at + 8 <= len(data):
            size, name = int.from_bytes(data[at:at + 4], "big"), data[at + 4:at + 8]
            size = int.from_bytes(data[at + 8:at + 16], "big") if size == 1 else size or len(data) - at
            if size < 8:
                break
            part = data[at:at + size]
            if name in (b"jP  ", b"ftyp", b"jp2h", b"jpch", b"jplh", b"rreq"):
                out.append(part)
            elif name == b"jp2c":
                start = part.find(b"\xff\x4f")
                body = _plain_codes(part[start:])
                out.append((len(body) + 8).to_bytes(4, "big") + b"jp2c" + body)
                break
            at += size
        return b"".join(out)
    return _plain_codes(data) if data[:2] == b"\xff\x4f" else data


def _plain_codes(data: bytes) -> bytes:
    out, at = [data[:2]], 2
    while at + 4 <= len(data) and data[at] == 0xFF and data[at + 1] != 0x90:
        size = int.from_bytes(data[at + 2:at + 4], "big") + 2
        if data[at + 1] != 0x64:                         # COM
            out.append(data[at:at + size])
        at += size
    end = data.rfind(b"\xff\xd9")
    return b"".join(out) + data[at:end + 2 if end > at else len(data)]


def plain_jpeg(data: bytes) -> bytes:
    """The same picture without its comments and its application data (Exif, XMP, thumbnail),
    but for what tells its colours (JFIF, ICC profile, Adobe)."""
    if data[:2] != b"\xff\xd8":
        return data
    out, at = [data[:2]], 2
    while at + 2 <= len(data) and data[at] == 0xFF:
        marker = data[at + 1]
        if marker == 0xFF:
            at += 1
            continue
        if marker == 0xD9:                               # what follows the picture goes too
            return b"".join(out) + data[at:at + 2]
        size = int.from_bytes(data[at + 2:at + 4], "big") + 2
        if marker == 0xDA:                               # a scan: up to the next marker
            end = at + size
            while True:
                end = data.find(b"\xff", end)
                if end < 0 or end + 1 >= len(data):
                    return b"".join(out) + data[at:]
                if data[end + 1] and not 0xD0 <= data[end + 1] <= 0xD7 and data[end + 1] != 0xFF:
                    break
                end += 1 if data[end + 1] == 0xFF else 2
            out.append(data[at:end])
            at = end
            continue
        part = data[at:at + size]
        kept = marker not in range(0xE0, 0xF0) and marker != 0xFE
        kept = kept or (marker == 0xE0 and part[4:9] == b"JFIF\0") or (marker == 0xE2 and part[4:15] == b"ICC_PROFILE") \
            or (marker == 0xEE and part[4:9] == b"Adobe")
        if kept:
            # a JFIF header may hold a thumbnail
            out.append(part if marker != 0xE0 else part[:2] + b"\0\x10" + part[4:16] + b"\0\0")
        at += size
    return b"".join(out)


def replaced(text: str, finder: Finder) -> str:
    """``text`` (a bookmark, a file name) with its values replaced."""
    out, at = [], 0
    for hit in finder.hits(text):
        for start, end, new in hit.tokens:
            out.append(text[at:start] + new)
            at = max(at, end)
    return "".join(out) + text[at:]


def _assemble(doc: pymupdf.Document, chosen: list[int], built: dict[int, bytes], modes: dict[int, str],
              finder: Finder) -> bytes:
    out = pymupdf.open()
    for n in chosen:
        with pymupdf.open(stream=built[n], filetype="pdf") as one:
            out.insert_pdf(one, links=False, annots=False, widgets=False)
    place = {n: k for k, n in enumerate(chosen)}
    for n in chosen:
        page = out[place[n]]
        for link in doc[n].get_links():
            to = link.get("page", -1)
            if link["kind"] not in (pymupdf.LINK_GOTO, pymupdf.LINK_NAMED) or not isinstance(to, int) or to not in place:
                continue
            box = pymupdf.Rect(link["from"])
            if modes[n] == "image":
                box = (box * doc[n].rotation_matrix).normalize()
            page.insert_link({"kind": pymupdf.LINK_GOTO, "from": box, "page": place[to],
                              "to": pymupdf.Point(0, 0)})
    toc, level = [], 0
    for lvl, title, number, *_rest in doc.get_toc(simple=True):
        if number - 1 in place:
            level = min(lvl, level + 1)
            toc.append([level, replaced(title, finder), place[number - 1] + 1])
    if toc:
        out.set_toc(toc)
    _scrub(out)
    out.set_metadata({})
    out.del_xml_metadata()
    out.xref_set_key(out.pdf_catalog(), "Info", "null")  # MuPDF signs there
    data = out.tobytes(garbage=4, deflate=True, deflate_images=True, deflate_fonts=True, use_objstms=1,
                       no_new_id=False)
    out.close()
    return data


# ---- reading the copy again -------------------------------------------------------------------

_ROOT = {"Type", "Pages", "Outlines", "Version", "PageMode"}
_PAGE = {"Type", "Parent", "Contents", "Resources", "MediaBox", "CropBox", "BleedBox", "TrimBox", "ArtBox", "Rotate",
         "UserUnit", "Annots", "Group"}
_STRING = re.compile(r"\((?:\\.|[^()\\]|\((?:\\.|[^()\\]|\((?:\\.|[^()\\])*\))*\))*\)|<[0-9A-Fa-f\s]*>|/[^\s/\[\]()<>{}%]+",
                     re.S)


def _held(doc: pymupdf.Document, xref: int, among: set[str] | None = None) -> set[str]:
    """The entries of an object that hold something, all or those of ``among``."""
    return {k for k in doc.xref_get_keys(xref) if (among is None or k in among)
            and doc.xref_get_key(xref, k)[0] != "null"}


def _parts(doc: pymupdf.Document, data: bytes) -> str | None:
    """What the file holds that it must not, or None."""
    if _held(doc, doc.pdf_catalog()) - _ROOT:
        return "catalog"
    if doc.xref_get_key(-1, "Info")[0] == "xref" and doc.xref_get_keys(int(doc.xref_get_key(-1, "Info")[1].split()[0])):
        return "info"
    if doc.xref_get_key(-1, "Prev")[0] != "null" or doc.xref_get_key(-1, "Encrypt")[0] != "null" \
            or data.count(b"startxref") != 1:
        return "revision"
    if doc.embfile_count() or doc.is_form_pdf or doc.get_ocgs():
        return "attachment"
    for page in doc:
        if _held(doc, page.xref) - _PAGE:
            return "page"
        for annot in page.annot_xrefs():
            if annot[1] != pymupdf.PDF_ANNOT_LINK:
                return "annotation"
        if any(link["kind"] != pymupdf.LINK_GOTO for link in page.get_links()):
            return "link"
    for xref in range(1, doc.xref_length()):
        try:
            if _held(doc, xref, set(_PRIVATE)) and doc.xref_get_key(xref, "Type")[1] != "/XRef":
                return "object"
        except Exception:  # a free entry
            continue
        if doc.xref_is_stream(xref) and doc.xref_get_key(xref, "Subtype")[1] == "/Image":
            raw = doc.xref_stream_raw(xref)
            filters = re.findall(r"/(\w+)", doc.xref_get_key(xref, "Filter")[1])
            if len(filters) > 1 and filters[-1] in ("DCTDecode", "JPXDecode"):
                return "picture"
            if raw[:2] == b"\xff\xd8" and plain_jpeg(raw) != raw:
                return "picture"
            if filters[-1:] == ["JPXDecode"] and plain_jpx(raw) != raw:
                return "picture"
    return None


# words of the format itself: a person may be called « Page »
_WORDS = frozenset(
    "Type Subtype Page Pages Catalog Outlines Outline Image Form Font Link Annot Annots Parent Kids Count First Last Next "
    "Prev Title Dest Dests Names Name Rect Border Color Colors Action Width Height Length Filter Resources Contents "
    "Encoding Widths Differences Pattern Shading Function Functions Domain Range Bounds Encode Decode Size Order Matrix "
    "Group Isolated Knockout Mask Intent Alternate Indexed Separation Lab Root Info Index Extends Rotate Predictor Columns "
    "Rows Identity Normal Multiply Screen Overlay Darken Lighten Difference Exclusion Hue Saturation Luminosity Alpha "
    "Coords Extend Background View Print Open Goto Flags Style Italic Regular Bold Registry Ordering Supplement Adobe "
    "Metadata Text Table Span Figure Part Art Sect Note Form Label Caption Index Artifact Default All None".split())


def _decoded(token: str) -> list[str]:
    """The texts a string or a name of the file may read as."""
    if token[:1] == "/" and token[1:] in _WORDS:
        return []
    if token.startswith("/"):
        return [re.sub(r"#([0-9A-Fa-f]{2})", lambda m: chr(int(m.group(1), 16)), token[1:])]
    if token.startswith("<"):
        digits = re.sub(r"\s", "", token[1:-1])
        raw = bytes.fromhex(digits + "0" * (len(digits) % 2))
    else:
        escapes = {"n": "\n", "r": "\r", "t": "\t", "b": "\b", "f": "\f", "\n": ""}
        text = re.sub(r"\\([0-7]{1,3}|.)", lambda m: chr(int(m.group(1), 8) & 255) if m.group(1)[0] in "01234567"
                      else escapes.get(m.group(1), m.group(1)), token[1:-1], flags=re.S)
        raw = text.encode("latin-1", "replace")
    texts = [raw.decode("latin-1")]
    if len(raw) > 3 and (raw[:2] == b"\xfe\xff" or raw[::2].count(0) > len(raw) // 4):
        texts.append(raw.decode("utf-16-be", "ignore"))
    return texts


def _strings(doc: pymupdf.Document, finder: Finder) -> tuple[str, int] | None:
    """The first string of the file, decompressed, that holds a value: (row, object). A number kept
    on purpose on a page (a number of shares that has the digits of an account) is not one."""
    kept = {hit.item.row for page in doc for text, _places in PageText(_raw(page)[0]).views for hit in finder.hits(text)}
    for xref in range(1, doc.xref_length()):
        try:
            source = doc.xref_object(xref, compressed=True)
        except Exception:  # a free entry
            continue
        if doc.xref_get_key(xref, "Type")[1] == "/ObjStm":   # its objects are read one by one
            continue
        texts = [t for token in _STRING.findall(source) for t in _decoded(token)]
        if doc.xref_is_stream(xref):
            subtype, own = doc.xref_get_key(xref, "Subtype")[1], len(texts)
            font = any(doc.xref_get_key(xref, k)[0] != "null" for k in ("Length1", "Length2")) \
                or subtype in ("/Type1C", "/CIDFontType0C", "/OpenType")
            if subtype != "/Image" and not font:
                data = (doc.xref_stream(xref) or b"").decode("latin-1")
                texts.append("".join(t for token in _STRING.findall(data) if token[0] == "(" for t in _decoded(token)[:1]))
                if "/N" in source and "Alternate" in source or "FunctionType" in source:
                    texts.pop()
                if "FunctionType" in source:             # a comment of its program, words among its samples
                    texts += [t for t in re.findall(r"[ -~\xa0-\xff]{4,}", data) if sum(map(str.isalnum, t)) >= 0.5 * len(t)]
                    texts += [t.replace("\0", "") for t in re.findall(r"(?:\0[ -~]){4,}|(?:[ -~]\0){4,}", data)]
        else:
            own = len(texts)
        for k, text in enumerate(texts):
            if len(text) >= 4:
                for hit in finder.hits(text):
                    if k < own or hit.item.row not in kept:
                        return hit.item.row, xref
    return None


def _found(lines: list[Line], finder: Finder) -> str | None:
    hits = page_hits(PageText(lines), finder)
    return hits[0][0].item.row if hits else None


class Leak(Exception):
    """A value is still in the copy: ``row`` the row, ``page`` the page (or None), ``where``."""

    def __init__(self, row: str, page: int | None, where: str, lines: list[Line] | None = None, digest: bytes = b""):
        super().__init__(where)
        self.row, self.page, self.where, self.lines, self.digest = row, page, where, lines, digest


def _box_at(lines: list[Line], piece: tuple) -> pymupdf.Rect:
    boxes = lines[piece[0]].boxes[piece[1]:piece[2]]
    return pymupdf.Rect(min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes),
                        max(b[3] for b in boxes))


def _covers(a: pymupdf.Rect, b: pymupdf.Rect) -> bool:
    return abs(a & b) > 0.5 * abs(b)


def child_make(say, data: bytes, tessdata: str, items: list[Item], pictures: list[str], chosen: list[int],
               read: list[dict]) -> dict:
    """``{data, report}``, or ``{leak: {row, page, where}}`` when a value cannot be taken out.

    ``pictures``: the ids of ``child_read`` to take out; ``read``: its pages (mode, words)."""
    doc, known = prepare(data)
    strict, loose = Finder(items), Finder(items, loose=True)
    wanted = set(pictures)
    built: dict[int, bytes] = {}
    modes: dict[int, str] = {}
    report: dict[str, Any] = {"pages": len(chosen), "replaced": 0, "marks": 0, "pictures": 0, "as_images": [],
                              "unread": [], "pictures_left": 0, "doubts": []}
    layers_off = any(not ocg.get("on", True) for ocg in doc.get_ocgs().values())
    counts: dict[int, int] = {}
    before = {n: [view[0] for view in PageText([Line(*line) for line in read[n]["lines"]]).views] for n in chosen}
    other = any(foreign(item.raw) for item in items)
    names = biffage_formes.names_of(items)

    extra: dict[int, list[list[Line]]] = {}              # what the readings of the copy still saw
    blank: dict[int, set[bytes]] = {}                    # the small pictures where a value is read

    def held_pictures(page: pymupdf.Page, digests: set[bytes]) -> list[dict]:
        out = []
        for info in page.get_image_info(xrefs=True):
            if info["xref"] and pymupdf.Pixmap(page.parent, info["xref"]).digest in digests:
                rect = (pymupdf.Rect(info["bbox"]) * page.rotation_matrix).normalize()
                out.append({"xref": info["xref"], "rect": _round(rect)})
        return out

    small: set[int] = set()
    unsure: set[int] = set()                             # some letters of the page were not read

    def build(n: int, force: bool) -> None:
        with_words = read[n]["words"]
        one = alone(doc, n)
        page = one[0]
        seen = doc[n] if layers_off else page            # as in ``child_read``
        lines, _native = _raw(page)
        mode, trusted = read[n]["mode"], read[n]["trusted"]
        marks = known[n]["marks"]
        out_pictures = [p for p in _pictures(page, known[n]) if p["id"] in wanted]
        if n in blank:
            out_pictures += held_pictures(page, blank[n])
        if not trusted:
            lines = []
        if force and with_words is None:
            with_words = _beside(recognised(seen, tessdata, READ_DPI), lines)
        with_words = _named(seen, with_words, names)
        own = len(lines)
        lines = lines + lines_of(with_words or [], 100_000)
        found = page_hits(PageText(lines), loose if mode == "image" or force else strict)
        pieces = [(*piece, hit.item) for hit, some in found for piece in some]
        if any(p[0] >= own for p in pieces):             # a value inside a picture
            mode = "image"
        if mode == "text" and not force:
            try:
                new = text_page(one, pieces, marks, out_pictures)
            except Exception:  # noqa: BLE001 - whatever MuPDF cannot rewrite goes as an image
                mode = "image"
        if mode == "image" or force:
            mode = "image"
            if with_words is None:
                with_words = _named(seen, _beside(recognised(seen, tessdata, READ_DPI), lines), names)
                lines = lines + lines_of(with_words, 100_000)
                found = page_hits(PageText(lines), loose)
                pieces = [(*piece, hit.item) for hit, some in found for piece in some]
            for more in extra.get(n, ()):                # a value seen again, not where one was found
                spots = [_box_at(lines, p) for p in pieces]
                first = len(lines)
                lines = lines + more
                for hit, some in page_hits(PageText(more), _digits(loose)):
                    some = [(p[0] + first, *p[1:]) for p in some]
                    if not all(any(_covers(s, _box_at(lines, p)) for s in spots) for p in some):
                        pieces += [(*p, hit.item) for p in some]
            new = image_page(seen, lines, pieces, marks, out_pictures, sum(map(len, extra.get(n, ()))))
        built[n], modes[n], counts[n] = new.tobytes(), mode, len(found)
        (small.add if getattr(new, "small", False) else small.discard)(n)
        (unsure.add if getattr(new, "unsure", False) else unsure.discard)(n)
        new.close()
        one.close()

    for k, n in enumerate(chosen):
        say("ecriture", k, len(chosen))
        build(n, False)
    clean: set[int] = set()
    pictures_read: dict[bytes, str | None] = {}
    doubts: dict[int, set[str]] = {}
    for turn in range(TURNS + 1):
        copy = _assemble(doc, chosen, built, modes, strict)
        again = _check(say, copy, chosen, modes, strict, loose, tessdata, clean, pictures_read, doubts, before, names)
        if not again:
            break
        for done, (n, leak) in enumerate(again.items()):
            say("relecture", done, len(again))           # a long document has many pages to paint again
            if turn == TURNS or (leak.where == "text" and modes[n] == "image"):
                return {"leak": {"row": leak.row, "page": n, "where": leak.where}}
            if leak.lines:
                extra.setdefault(n, []).append(leak.lines)
            if leak.digest:
                blank.setdefault(n, set()).add(leak.digest)
            build(n, not leak.digest)
    try:
        with pymupdf.open(stream=copy, filetype="pdf") as made:
            wrong = _parts(made, copy)
            if wrong:
                raise Leak("", None, wrong)
            hit = _strings(made, strict)
            if hit:
                raise Leak(hit[0], None, "strings")
            for _level, title, _page in made.get_toc():
                for h in strict.hits(title):
                    raise Leak(h.item.row, None, "bookmark")
            titles = [title for _level, title, _page in made.get_toc()]
            row = pieces_left(titles, items, [title for _level, title, _page in doc.get_toc()])
            if row is not None:
                raise Leak(row, None, "bookmark")
            report["pictures_left"] = sum(modes[n] == "text" and any(i["width"] > 1 for i in made[k].get_image_info())
                                          for k, n in enumerate(chosen))
    except Leak as leak:
        return {"leak": {"row": leak.row, "page": leak.page, "where": leak.where}}
    report["blind"] = [n for n in chosen if other and read[n]["words"]]      # read in Latin letters only
    report.update(replaced=sum(counts.values()), as_images=[n for n in chosen if modes[n] == "image"],
                  unread=[n for n in chosen if read[n]["unread"]], pictures=sum(map(len, blank.values())),
                  marks=sum(len(known[n]["marks"]) for n in chosen),
                  doubts=[[n, sorted(doubts.get(n, ()))] for n in chosen if doubts.get(n) or n in unsure],
                  small=sorted(small), removed=len(wanted))
    return {"data": copy, "report": report}


def _check(say, copy: bytes, chosen: list[int], modes: dict[int, str], strict: Finder, loose: Finder, tessdata: str,
           clean: set[int], pictures_read: dict, doubts: dict[int, set[str]],
           before: dict[int, list[str]], names: list) -> dict[int, Leak]:
    """The pages of the copy where a value is read, by their number in the document. ``doubts`` takes
    what ``rests`` says of the others."""
    out: dict[int, Leak] = {}
    with pymupdf.open(stream=copy, filetype="pdf") as made:
        todo = [(k, n) for k, n in enumerate(chosen) if n not in clean]
        for done, (k, n) in enumerate(todo):
            say("relecture", done, len(todo))
            page = made[k]
            lines, _native = _raw(page)
            row = _found(lines, strict)
            if row is None:                              # then word by word, by another reading of the letters
                row = pieces_left([view[0] for view in PageText(lines).views], strict.items, before[n])
            if row is not None:
                out[n] = Leak(row, n, "text")
                continue
            image = modes[n] == "image"
            words = recognised(page, tessdata, READ_DPI if image else CHECK_DPI, image)
            seen = lines_of(_named(page, words, names) or [])
            row = _found(seen, _digits(loose))
            if row is not None:
                out[n] = Leak(row, n, "recognition", seen)
                continue
            if not image:
                for picture in made.get_page_images(k, full=True):
                    row = _picture_holds(made, picture[0], loose, tessdata, pictures_read)
                    if row is not None:
                        small = all(abs(pymupdf.Rect(i["bbox"])) < SMALL_IMAGE * abs(page.rect)
                                    for i in page.get_image_info(xrefs=True) if i["xref"] == picture[0])
                        out[n] = Leak(row, n, "picture", digest=pymupdf.Pixmap(made, picture[0]).digest if small else b"")
                        break
            if n not in out:
                clean.add(n)
                doubts[n] = rests(PageText(seen if image else lines), strict.items)
    return out


def writable(text: str) -> bool:
    """Whether the fonts that write a replacement can write ``text``: they have its letters, and these
    neither join nor go from the right."""
    if RTL.search(text):
        return False
    try:
        return all(fonts.replacement(text, flags) for flags in (0, fonts.FLAG_SERIF, fonts.FLAG_MONO))
    except DocumentError:
        return False


def seems(value: str, tessdata: str) -> dict[str, str]:
    """What the recognition reads of the words of ``value`` in a picture: {reading: word}. It only knows
    the Latin letters, and gives others by their shape, always nearly the same: each word is drawn in the
    usual fonts and read. Only for the alphabets whose letters look like the Latin ones."""
    out: dict[str, str] = {}
    words = [(w, raw) for w, raw in said(value) if foreign(raw) and len(w) > 2 and not RTL.search(raw) and not _DENSE.search(w)]
    files = [f for key in ("sans", "serif") for style in (0, 1) if (f := fonts.font_file(key, style))]
    shapes = [(w, text) for w, raw in words for text in dict.fromkeys((raw, raw.capitalize(), raw.upper()))]
    if not shapes or not files:
        return out
    with pymupdf.open() as doc:
        for file in files:
            page = doc.new_page(height=60 + 24 * len(shapes))
            for k, (_w, text) in enumerate(shapes):
                page.insert_text((60, 40 + 24 * k), text, fontsize=11, fontname="F0", fontfile=file)
            for dpi in (READ_DPI, CHECK_DPI):
                got: dict[int, str] = {}
                for rect, word, *_where in recognised(page, tessdata, dpi, False):
                    k = round(((rect[1] + rect[3]) / 2 - 36) / 24)
                    got[k] = got.get(k, "") + word
                for k, word in got.items():
                    flat = re.sub(r"[\W_]", "", fold(word)[0])
                    if 0 <= k < len(shapes) and len(flat) >= 4 and flat not in _STOP | _FIRST | _COMMON and not flat.isdigit():
                        out.setdefault(flat, shapes[k][0])
    return out


def _digits(loose: Finder) -> Finder:
    """The digits read as they may be misread, the names as they are: on the copy, a word one
    letter away from a name is most often another word, which its text has already shown."""
    finder = Finder(loose.items, loose=True)
    finder._near = lambda flat, found: []  # type: ignore[method-assign]
    return finder


def _picture_holds(doc: pymupdf.Document, xref: int, loose: Finder, tessdata: str, seen: dict) -> str | None:
    """A picture read whole, whatever the page shows of it: one may be cut or covered; its mask is
    read too, that may hold the letters."""
    found = None
    masks = [int(value.split()[0]) for kind, value in (doc.xref_get_key(xref, k) for k in ("SMask", "Mask"))
             if kind == "xref"]
    for one in [xref, *masks]:
        try:
            pix = pymupdf.Pixmap(doc, one)
        except Exception:  # noqa: BLE001 - what MuPDF cannot draw, it does not show either
            continue
        if min(pix.width, pix.height) < 12 or max(pix.width, pix.height) < 60:
            continue
        if pix.width * pix.height > MAX_PIXELS:          # too large to be read: the page goes as an image
            return ""
        key = pix.digest
        if key not in seen:
            if pix.colorspace is None:                   # a stencil: ink or nothing
                pix = pymupdf.Pixmap(pymupdf.csGRAY, pix.width, pix.height, bytes(pix.samples), False)
            scale = 72 / READ_DPI
            words = read_all(pix, pix.width * scale, pix.height * scale, tessdata, READ_DPI)
            seen[key] = _found(lines_of(words), _digits(loose)) if words else None
        found = found or seen[key]
    return found
