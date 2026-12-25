"""Step 99-ecrans: « Écrire dans le PDF », the table read by an optional reader put in the text of a scan.

A scan shows a picture; what is searched and copied there is a text without ink, laid by a recognition
(``ocr``). ``write`` puts the table the user has read again in the place of that text, inside the box of
the table: the picture does not change by one pixel, and the operation is undone by Ctrl+Z.

* ``placed(rows, lines, boxes, size)``: where each cell lies on the picture set upright. The readers of
  the tables give no place for their cells: the lines seen by the small reader do. A cell whose text is
  one of those lines, or holds some, takes their boxes; any other one is laid at the crossing of its row
  and of its column, known by their other cells.
* ``csv(rows)``, ``save_csv(rows, path)``: the table as corrected, no cell a formula (``tableaux.csv_bytes``).
* ``write(page, rect, rows, places, revision)``: ``rows`` the texts, None for the rest of a merged cell;
  ``places`` the quads of each cell, in points of the page as displayed. Only the text where the cells
  are leaves the page: a title inside a frame drawn too large, or in « Toute la page », stays. A scan
  never recognized is read by the OCR in the same operation (``_rest``): with the table alone in its
  text, the selection, « Chercher et masquer » and the sharing would take the page for wholly read.

Refused, nothing being changed: ``ia_visible_text`` when the box holds a table with ink (a page written by
a software: its text is right already, and would be there twice), ``ia_pending_redaction``, ``stale_revision``,
``ocr_unavailable`` (a scan never recognized, and no language files), and
``ia_not_written`` when what was written does not read back, or changed anything else.
"""

from __future__ import annotations

import math
import unicodedata
from bisect import bisect_left, bisect_right
from collections import Counter
from statistics import median
from typing import Any

import pymupdf

from app.engine import document, fonts, ocr, selection, structure, tableaux, textedit
from app.engine.document import DocumentError

LABEL = "Écriture du tableau lu"
MAX_CELLS = 20_000
MAX_TEXT = 200_000   # letters of a table
INKED = 0.2          # letters with ink in the box, for one of the table: beyond, the table is not a scan
_THIN = 0.01         # points: a space after each word, so that two near cells never read as one word


# ---- where the cells are -------------------------------------------------------------------------

def _rising(pairs: list[tuple[int, float]]) -> list[tuple[int, float]]:
    """The longest part of ``pairs`` (sorted by index) whose values go up: a wrong anchor is left out."""
    ends: list[float] = []
    last: list[int] = []
    before: list[int] = []
    for n, (_, value) in enumerate(pairs):
        k = bisect_left(ends, value)
        before.append(last[k - 1] if k else -1)
        if k == len(ends):
            ends.append(value)
            last.append(n)
        else:
            ends[k], last[k] = value, n
    out, n = [], last[-1] if last else -1
    while n >= 0:
        out.append(pairs[n])
        n = before[n]
    return out[::-1]


def _along(known: dict[int, list[float]], count: int, length: float) -> list[float]:
    """The middle of each of ``count`` rows (or columns) of a side ``length``: that of its anchors, or
    between its neighbours."""
    fixed = _rising(sorted((n, median(v)) for n, v in known.items()))
    fixed = [(-0.5, min(0.0, fixed[0][1] - 1e-6) if fixed else 0.0), *fixed,
             (count - 0.5, max(length, fixed[-1][1] + 1e-6) if fixed else length)]
    out, k = [], 0
    for n in range(count):
        while fixed[k + 1][0] < n:
            k += 1
        (a, u), (b, v) = fixed[k], fixed[k + 1]
        out.append(u + (v - u) * (n - a) / (b - a))
    return out


def _middle(box) -> tuple[float, float]:
    return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2


def placed(rows: list[list], lines: list[str], boxes: list[list[float]], size) -> list[list]:
    """``[[box, …] or None for each cell]`` (see the head), in the pixels of the picture."""
    from app.engine.ia import _norm, plain

    wide, high = float(size[0]), float(size[1])
    count = max(map(len, rows), default=0)
    out: list[list] = [[None] * len(row) for row in rows]
    cells = {(r, c): _norm(plain(text)) for r, row in enumerate(rows) for c, text in enumerate(row) if text}
    seen = [_norm(plain(t)) for t in lines]
    once_cells, once_lines = Counter(cells.values()), Counter(seen)
    where = {t: n for n, t in enumerate(seen)}
    taken: set[int] = set()
    found: dict[tuple[int, int], list[int]] = {}
    for at, text in cells.items():
        if text and once_cells[text] == 1 and once_lines[text] == 1:
            found[at] = [where[text]]
            taken.add(where[text])

    def sides() -> tuple[list[float], list[float]]:
        down: dict[int, list[float]] = {}
        across: dict[int, list[float]] = {}
        for (r, c), held in found.items():
            x, y = _middle(boxes[held[0]])
            down.setdefault(r, []).append(y)
            across.setdefault(c, []).append(x)
        return _along(down, len(rows), high), _along(across, count, wide)

    tall = median([b[3] - b[1] for b in boxes]) if boxes else high / max(1, len(rows))
    order = sorted(range(len(boxes)), key=lambda n: _middle(boxes[n])[1])
    levels = [_middle(boxes[n])[1] for n in order]
    ys, xs = sides()

    def pitch(at: list[float], n: int, whole: float) -> float:
        near = [abs(at[k] - at[n]) for k in (n - 1, n + 1) if 0 <= k < len(at)]
        return min(near) if near else whole

    for (r, c), text in cells.items():
        if (r, c) in found or not text:
            continue
        reach_y, reach_x = max(tall, 0.8 * pitch(ys, r, high)), max(tall, 0.8 * pitch(xs, c, wide))
        near = []
        for n in (order[k] for k in range(bisect_left(levels, ys[r] - reach_y), bisect_right(levels, ys[r] + reach_y))):
            x, y = _middle(boxes[n])
            if n in taken or not seen[n] or abs(x - xs[c]) > reach_x:
                continue
            if seen[n] == text:
                near.append((0, abs(y - ys[r]) / reach_y + abs(x - xs[c]) / reach_x, n))
            elif len(seen[n]) > 1 and seen[n] in text:
                near.append((1, abs(y - ys[r]) / reach_y + abs(x - xs[c]) / reach_x, n))
        if not near:
            continue
        near.sort()
        if near[0][0] == 0:
            held = [near[0][2]]
        else:   # the lines of a cell of several lines, as many letters as it has
            held, left = [], len(text)
            for _, _, n in near:
                if len(seen[n]) <= left:
                    held.append(n)
                    left -= len(seen[n])
        found[r, c] = sorted(held, key=lambda n: (round(_middle(boxes[n])[1] / tall), boxes[n][0]))
        taken.update(held)
    ys, xs = sides()
    for (r, c) in cells:
        if (r, c) in found:
            out[r][c] = [[float(v) for v in boxes[n]] for n in found[r, c]]
            continue
        room = pitch(xs, c, wide)
        broad = min(0.9 * room, max(tall, 0.5 * tall * len(rows[r][c])))
        half = min(tall, 0.9 * pitch(ys, r, high)) / 2
        x = min(max(xs[c], broad / 2), max(broad / 2, wide - broad / 2))
        out[r][c] = [[x - broad / 2, ys[r] - half, x + broad / 2, ys[r] + half]]
    return out


def quads(places: list[list], home: list[list[float]], scale) -> list[list]:
    """``placed`` in points of the page as displayed: each box as its four corners, in the order of the
    reading (top left, top right, bottom right, bottom left), through ``home``, the way back to the page."""
    def back(x: float, y: float) -> tuple[float, float]:
        a, b, w = (m[0] * x + m[1] * y + m[2] for m in home)
        return round(a / w / scale[0], 2), round(b / w / scale[1], 2)

    def quad(box) -> list[float]:
        x0, y0, x1, y1 = box
        around = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        if y1 - y0 > 1.5 * (x1 - x0):   # a line that stands up is read going up
            around = [(x0, y1), (x0, y0), (x1, y0), (x1, y1)]
        return [v for p in around for v in back(*p)]
    return [[None if cell is None else [quad(b) for b in cell] for cell in row] for row in places]


# ---- the writing ---------------------------------------------------------------------------------

def _refuse(code: str, detail: str, status: int = 422) -> DocumentError:
    return DocumentError(code, detail, status=status)


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and abs(value) <= 1e6


def _asked(rect, rows, places) -> list[tuple[str, list[list[float]]]]:
    """The cells to write, ``(text, quads)``; ``ia_bad_request`` for anything else than a table."""
    if not (isinstance(rect, list) and len(rect) == 4 and all(map(_number, rect)) and rect[0] < rect[2] and rect[1] < rect[3]):
        raise _refuse("ia_bad_request", "rect")
    if not (isinstance(rows, list) and isinstance(places, list) and len(rows) == len(places)):
        raise _refuse("ia_bad_request", "rows")
    out, cells, letters = [], 0, 0
    for row, spots in zip(rows, places):
        if not (isinstance(row, list) and isinstance(spots, list) and len(row) == len(spots)):
            raise _refuse("ia_bad_request", "rows")
        cells += len(row)
        for text, spot in zip(row, spots):
            if text is not None and not isinstance(text, str):
                raise _refuse("ia_bad_request", "a cell is a text")
            if text and any("\ud800" <= c <= "\udfff" for c in text):
                raise _refuse("ia_bad_request", "half a letter")
            letters += len(text or "")
            if cells > MAX_CELLS or letters > MAX_TEXT:
                raise _refuse("ia_bad_request", "a table too large")
            if spot is not None and not (isinstance(spot, list) and 0 < len(spot) <= 200 and all(
                    isinstance(q, list) and len(q) == 8 and all(map(_number, q)) for q in spot)):
                raise _refuse("ia_bad_request", "places")
            if text and text.strip():
                out.append((text, spot))
    if not out:
        raise _refuse("ia_bad_request", "an empty table")
    return out


def csv(rows) -> bytes:
    places = [[None] * len(row) if isinstance(row, list) else None for row in rows] if isinstance(rows, list) else None
    _asked([0, 0, 1, 1], rows, places)
    return tableaux.csv_bytes([[None if text is None else {"text": text} for text in row] for row in rows])


def save_csv(rows, path) -> dict:
    data = csv(rows)
    return selection._write(selection._target(path, (".csv",)), data)


def _filled(cells: list, rows: list, places: list, rect: list[float]) -> list[tuple[str, list]]:
    """The cells with a place: one the reader left empty and the user filled takes the crossing of its
    row and of its column, of which the other cells tell where they are."""
    if all(spot for _, spot in cells):
        return cells
    down: dict[int, list[float]] = {}
    across: dict[int, list[float]] = {}
    sizes = []
    for r, row in enumerate(places):
        for c, spot in enumerate(row):
            for q in spot or ():
                down.setdefault(r, []).append((q[1] + q[5]) / 2)
                across.setdefault(c, []).append((q[0] + q[4]) / 2)
                sizes.append(abs(q[5] - q[1]))
    high = min(median(sizes), 40.0) if sizes else 10.0
    ys = _along({r: [y - rect[1] for y in v] for r, v in down.items()}, len(rows), rect[3] - rect[1])
    xs = _along({c: [x - rect[0] for x in v] for c, v in across.items()}, max(map(len, rows)), rect[2] - rect[0])
    out = []
    for r, (row, spots) in enumerate(zip(rows, places)):
        for c, (text, spot) in enumerate(zip(row, spots)):
            if not (text and text.strip()):
                continue
            if not spot:
                near = [abs(xs[k] - xs[c]) for k in (c - 1, c + 1) if 0 <= k < len(xs)]
                half = min(0.25 * high * len(text), 0.45 * min(near, default=rect[2] - rect[0]))
                x, y = rect[0] + xs[c], rect[1] + ys[r]
                spot = [[x - half, y - high / 2, x + half, y - high / 2, x + half, y + high / 2, x - half, y + high / 2]]
            out.append((text, spot))
    return out


def _shares(text: str, spots: list[list[float]]) -> list[tuple[str, list[pymupdf.Point]]]:
    """The words of a cell, each with its part of the lines of the cell."""
    words = text.split()
    corners = [[pymupdf.Point(q[k], q[k + 1]) for k in (0, 2, 4, 6)] for q in spots]
    lengths = [abs(q[1] - q[0]) for q in corners]
    whole, total = sum(lengths) or 1.0, sum(len(w) + 1 for w in words)
    out, line, held = [], 0, [[] for _ in corners]
    past = 0.0
    for word in words:
        middle = (past + (len(word) + 1) / 2) / total * whole
        while line < len(corners) - 1 and middle > sum(lengths[:line + 1]):
            line += 1
        held[line].append(word)
        past += len(word) + 1
    for (a, b, c, d), mine in zip(corners, held):
        letters = sum(len(w) + 1 for w in mine) - 1
        at = 0
        for word in mine:
            u, v = at / letters, (at + len(word)) / letters
            out.append((word, [a + (b - a) * u, a + (b - a) * v, d + (c - d) * v, d + (c - d) * u]))
            at += len(word) + 1
    return out


def _of_word(word) -> tuple[str, list[pymupdf.Point]]:
    """A word of the page as it is written again: its box, in the way it is read."""
    box = pymupdf.Rect(word.chars[0]["bbox"])
    for ch in word.chars[1:]:
        box |= pymupdf.Rect(ch["bbox"])
    corners = [box.tl, box.tr, box.br, box.bl]
    dx, dy = word.dir
    turn = (0 if dx > 0 else 2) if abs(dx) >= abs(dy) else (1 if dy > 0 else 3)
    return word.text, corners[turn:] + corners[:turn]


def _content(words: list, plan, resource: str, to_pdf, low: dict[int, float]) -> bytes:
    """The stream of ``words``; ``low``: the part of its height a word is written at, by its number."""
    asc, desc = plan.font.ascender, plan.font.descender
    ops = ["q BT 3 Tr 0 Tc 0 Tw 0 Ts 0 0 0 rg"]
    for n, (text, (tl, _tr, br, bl)) in enumerate(words):
        size = max(0.5, low.get(n, 1.0) * abs(tl - bl) / (asc - desc))
        base = bl + (tl - bl) * (-desc / (asc - desc))
        o, e = base * to_pdf, (base + (br - bl)) * to_pdf
        length = math.hypot(e.x - o.x, e.y - o.y)
        ux, uy = ((e.x - o.x) / length, (e.y - o.y) / length) if length > 1e-6 else (1.0, 0.0)
        length = max(length, 0.1)
        for x, y, broad, part in ((o.x, o.y, length, text), (o.x + ux * length, o.y + uy * length, _THIN, " ")):
            ops.append(f"/{resource} {size:.4f} Tf {100 * broad / plan.width(part, size):.4f} Tz "
                       f"{ux:.6f} {uy:.6f} {-uy:.6f} {ux:.6f} {x:.4f} {y:.4f} Tm <{plan.encode(part)}> Tj")
    ops.append("ET Q\n")
    return "\n".join(ops).encode("ascii")


def _erased(page: pymupdf.Page, words: list, belongs, letters: int):
    """What leaves the page for a table of ``letters`` letters: the area to erase (None: nothing there), the
    words of beside that go with it and are laid again, and the count of all those words.

    A word belongs to the table by its middle, a point ``belongs`` answers for. A text with ink is never erased; a stamp over the scan
    (the name of the town, a number of page) stays beside the table, a table of ink refuses it."""
    inkless = ocr._inkless(page)
    boxes = [[pymupdf.Rect(ch["bbox"]) for ch in word.chars] for word in words]
    wholes = [pymupdf.Rect(min(b.x0 for b in one), min(b.y0 for b in one), max(b.x1 for b in one), max(b.y1 for b in one))
              for one in boxes]
    mine = [belongs((w.tl + w.br) / 2) for w in wholes]

    def bare(n: int) -> bool:
        return all(inkless(ch, ((b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2)) for ch, b in zip(words[n].chars, boxes[n]))

    hidden = {n: bare(n) for n in range(len(words)) if mine[n]}
    if sum(len(words[n].text) for n, one in hidden.items() if not one) > INKED * letters:
        raise _refuse("ia_visible_text", "the box holds a table with ink", status=409)
    area = None
    for n, one in hidden.items():
        if one:
            area = pymupdf.Rect(wholes[n]) if area is None else area | wholes[n]
    if area is None:
        return None, [], Counter()
    while True:   # a word partly under the area goes whole
        under = [n for n in range(len(words)) if any(structure._covered(b, area) for b in boxes[n])]
        larger = pymupdf.Rect(area)
        for n in under:
            larger |= wholes[n]
        if larger == area:
            break
        area = larger
    if not all(hidden[n] if n in hidden else bare(n) for n in under):
        raise _refuse("ia_visible_text", "a text with ink lies on the text to erase", status=409)
    return area, [_of_word(words[n]) for n in under if not mine[n]], Counter(words[n].text for n in under)


def _taken(rect, places: list, shown: pymupdf.Rect):
    """Is a point of the page as displayed where the cells are, inside the frame? Those the user emptied
    count too. The box round the cells leans with them: beside a table askew, a title stays."""
    frame = pymupdf.Rect(rect) & shown
    if frame.is_empty:
        raise _refuse("ia_bad_request", "the box is outside the page")
    spots = [q for row in places for spot in row for q in spot or ()]
    if not spots:
        return lambda p: p in frame
    room = min(6.0, median([math.dist(q[0:2], q[6:8]) for q in spots]) / 2)
    ways = [4 * math.atan2(q[3] - q[1], q[2] - q[0]) for q in spots]   # a heading lying on its side leans as much
    lean = math.atan2(sum(map(math.sin, ways)), sum(map(math.cos, ways))) / 4
    flat = pymupdf.Matrix(math.cos(lean), -math.sin(lean), math.sin(lean), math.cos(lean), 0, 0)
    at = [pymupdf.Point(q[k], q[k + 1]) * flat for q in spots for k in (0, 2, 4, 6)]
    hull = pymupdf.Rect(min(p.x for p in at) - room, min(p.y for p in at) - room,
                        max(p.x for p in at) + room, max(p.y for p in at) + room)
    return lambda p: p in frame and p * flat in hull


def _checked(page_no, revision) -> pymupdf.Page:
    """The page to write on. Under the document lock."""
    doc = document._require()
    if revision != document.info()["revision"]:
        raise _refuse("stale_revision", "the document changed since the reading", status=409)
    if not 1 <= page_no <= doc.page_count:
        raise _refuse("no_such_page", f"no page {page_no}", status=404)
    page = doc[page_no - 1]
    if any(True for _a in page.annots(types=[pymupdf.PDF_ANNOT_REDACT])):
        raise _refuse("ia_pending_redaction", "the page has a redaction not applied yet", status=409)
    return page


def _rest(page_no: int, revision: int) -> list[tuple]:
    """``(rectangle on the displayed page, word)`` of a page never recognized: without any text (its letters
    may be drawn as shapes, no picture), or a scan with a stamp over it. Nothing for any other page. The
    document is free while the OCR reads."""
    with document.locked() as doc:
        page = _checked(page_no, revision)
        if ocr._needs_ocr(page) == "text" and not structure._scan_not_read(page):
            return []
        tessdata = ocr._tessdata()
        known = selection._current_read(doc, page_no - 1)   # read already for the selection
        if known is not None:
            return [(pymupdf.Rect(r), word) for r, word in known["words"]]
        shot = ocr._Shot(page)
    found = ocr._ocr_words(shot, tessdata)
    with document.locked():
        return ocr._new_words(_checked(page_no, revision), found)


def write(page_no, rect, rows, places, revision) -> dict:
    """See the head. ``page_no`` counts from 1. Returns ``{info, words, lost, read}``: ``lost`` the cells of
    which a sign cannot be written, ``read`` whether the rest of the page was recognized for it."""
    cells = _filled(_asked(rect, rows, places), rows, places, rect)
    if isinstance(page_no, bool) or not isinstance(page_no, int):
        raise _refuse("ia_bad_request", "page")
    if isinstance(revision, bool) or not isinstance(revision, int):
        raise _refuse("ia_bad_request", "revision")
    with document.locked():
        _taken(rect, places, _checked(page_no, revision).rect)   # refused before the OCR
    rest = _rest(page_no, revision)
    with document.locked():
        page = _checked(page_no, revision)
        space = textedit.page_space(page)
        shown = page.rect
        taken = _taken(rect, places, shown)
        # a soft hyphen of the OCR does not read back, and would refuse the table with it
        rest = [(r, word.replace("\u00ad", "-")) for r, word in rest if not taken((r.tl + r.br) / 2)]
        there = textedit.page_words(page)
        area, again, gone = _erased(page, there, lambda p: taken(p * ~space.derotation),
                                    sum(len("".join(text.split())) for text, _ in cells))
        arial = fonts.replacement("a").font
        new, lost = [], 0
        for text, spot in cells:
            letters = [c for c in unicodedata.normalize("NFC", text)
                       if unicodedata.category(c) not in ("Cc", "Cf", "Cs", "Co", "Cn") or c.isspace()]
            drawn = "".join(c for c in letters if c.isspace() or arial.has_glyph(ord(c)))
            lost += len(drawn) < len(letters)
            for word, quad in _shares(drawn, spot):
                inside = [pymupdf.Point(min(max(p.x, 0), shown.width), min(max(p.y, 0), shown.height)) for p in quad]
                new.append((word, [p * space.derotation for p in inside]))
        words = again + new
        if not new:
            raise _refuse("ia_bad_request", "no letter of the table can be written")
        plan = fonts.replacement("".join(w for w, _ in words) + " ")
        reads = plan.read(" ".join(w for w, _ in words)).split(" ")

        def run(d: pymupdf.Document) -> None:
            p = d[page_no - 1]
            objects, before = textedit._page_objects(p), p.get_pixmap(dpi=72).samples
            if area is not None:
                textedit.erase(p, area)
            expected = Counter(w.text for w in there) - gone + Counter(reads)
            if rest:   # nothing was erased: this page had no hidden text
                ocr._write_layer(p, rest, lenient=bool(there))   # as ``ocr.recognise``
                expected = Counter(w.text for w in textedit.page_words(p)) + Counter(reads)
            resource, to_pdf, low = fonts.install(p, plan), ~textedit.page_space(p).to_page, {}
            xref = ocr._append_stream(p, _content(words, plan, resource, to_pdf, low))
            for _ in range(4):
                got = Counter(w.text for w in textedit.page_words(p))
                if got == expected:
                    break
                # two same letters nearer than a part of their height read as one (« ll » in a narrow
                # place): the words that do not read back are written lower, on the same place
                for n, read in enumerate(reads):
                    if read in expected - got:
                        low[n] = 0.6 * low.get(n, 1.0)
                d.update_stream(xref, _content(words, plan, resource, to_pdf, low))
            else:
                raise RuntimeError("the table does not read back")
            if textedit._page_objects(p) != objects:
                raise RuntimeError("an annotation, a link or a form field changed")
            if p.get_pixmap(dpi=72).samples != before:
                raise RuntimeError("the picture of the page changed")

        try:
            document.apply("ia_write", run, label=LABEL, pages=[page_no - 1])
        except document.OperationFailed as error:   # put back as it was by ``apply``
            raise _refuse("ia_not_written", type(error.__cause__ or error).__name__, status=409) from error
        return {"info": document.info(), "words": len(new), "lost": lost, "read": bool(rest)}
