"""Step 91: the grid of a table put right from what the page shows.

``page.find_tables`` reads the lines of a page. Four pages of every day defeat it, their table coming
out in Excel empty, cut after its header, or with all its values in one cell:

* the shaded rows drawn as very thick strokes: each one was taken for a rule along its middle, and the
  rows went out of the table (``drawings`` gives them as the rectangles they paint);
* the rows without lines under a header with lines: they came as one cell over all the columns, or
  stayed out of the table (``refit`` finds their rows and columns by the alignment of their words);
* a table whose text goes up or down the page (``turned``);
* the paragraphs around a table without lines, taken in it (``refit`` too).

Nothing here is guessed: a line of text is cut in cells only where its words leave the edges of the
columns free; otherwise it stays whole, in a merged cell. Boxes are in points, on the displayed page.
"""

from __future__ import annotations

import re
from typing import Any

import pymupdf

THICK = 5.0      # points: a stroke wider than this paints a band, it is not a rule
SLACK = 2.0      # points a text may go over the edge of its column
SPACER = 8.0     # points: an empty row lower than this is a gap of the drawing
PROSE = 12       # words in the only cell of a row that make it a paragraph
FIGURE = re.compile(r"[-+(]?\s?\d[\d\s.,'’/  ]*\)?\s?(?:%|€|\$|£|EUR|USD)?|[-–—]|N\.?[CDS]\.?", re.I)


# ---- the drawings of the page --------------------------------------------------------------

def _band(item: tuple, width: float) -> pymupdf.Rect | None:
    """The rectangle a thick straight stroke paints, None for any other item."""
    if item[0] != "l":
        return None
    a, b = item[1], item[2]
    half = width / 2
    if abs(a.y - b.y) < 0.5:
        return pymupdf.Rect(min(a.x, b.x), a.y - half, max(a.x, b.x), a.y + half)
    if abs(a.x - b.x) < 0.5:
        return pymupdf.Rect(a.x - half, min(a.y, b.y), a.x + half, max(a.y, b.y))
    return None


def drawings(page: pymupdf.Page) -> list[dict] | None:
    """The drawings of the page with its thick strokes as filled rectangles, for the argument
    ``paths`` of ``find_tables``; None when it has none (``find_tables`` reads them itself)."""
    found, out = False, []
    for path in page.get_drawings():
        width = path.get("width") or 0
        if path["type"] == "s" and width > THICK and path["items"]:
            bands = [_band(item, width) for item in path["items"]]
            if all(b is not None for b in bands):
                whole = pymupdf.Rect(bands[0])
                for b in bands:
                    whole |= b
                path = {**path, "type": "f", "fill": path["color"], "color": None, "width": 0, "rect": whole,
                        "items": [("re", b, 1) for b in bands], "closePath": False}
                found = True
        out.append(path)
    return out if found else None


# ---- a page whose text goes up or down -----------------------------------------------------

def turn_of(page: pymupdf.Page) -> int:
    """The quarter turn, 90 or -90 degrees clockwise, that puts most of the text of the displayed
    page upright; 0 when it is, or for an upside down page."""
    m = page.rotation_matrix
    count = {0: 0, 90: 0, -90: 0}
    for block in page.get_text("dict", flags=pymupdf.TEXT_MEDIABOX_CLIP)["blocks"]:
        for line in block.get("lines", ()):
            letters = sum(len(s["text"].strip()) for s in line["spans"])
            dx, dy = line["dir"]
            y = dx * m.b + dy * m.d
            count[90 if y < -0.7 else -90 if y > 0.7 else 0] += letters
    best = max(count, key=lambda k: count[k])
    return best if best and count[best] > 2 * count[0] else 0


def upright(page: pymupdf.Page, turn: int) -> pymupdf.Document:
    """A document of one page: the displayed page, turned by ``turn`` degrees clockwise."""
    shown = page.rect
    wide, high = (shown.height, shown.width) if turn else (shown.width, shown.height)
    out = pymupdf.open()
    flat = out.new_page(width=wide, height=high)
    kept = page.rotation
    page.set_rotation(0)  # show_pdf_page takes the crop of a straight page only
    try:
        flat.show_pdf_page(flat.rect, page.parent, page.number, rotate=-(kept + turn))
    finally:
        page.set_rotation(kept)
    return out


def back(box: Any, turn: int, wide: float, high: float) -> tuple:
    """A box of the turned page on the displayed one, ``wide`` by ``high``."""
    x0, y0, x1, y1 = box
    if turn == 90:
        return (y0, high - x1, y1, high - x0)
    if turn == -90:
        return (wide - y1, x0, wide - y0, x1)
    return (x0, y0, x1, y1)


# ---- the lines of text of a zone -----------------------------------------------------------

def _figure(text: str) -> bool:
    return bool(FIGURE.fullmatch(text.strip()))


def text_of(words: list) -> str:
    """The words (x0, y0, x1, y1, text) in their lines."""
    lines: list[list] = []
    for w in sorted(words, key=lambda w: ((w[1] + w[3]) / 2, w[0])):
        middle = (w[1] + w[3]) / 2
        if lines and abs(middle - lines[-1][0]) <= (w[3] - w[1]) / 2:
            lines[-1][1].append(w)
        else:
            lines.append([middle, [w]])
    return "\n".join(" ".join(w[4] for w in sorted(line)) for _, line in lines)


class _Block:
    """Lines of text that share a height, cut in the columns ``xs``."""

    def __init__(self, words: list, xs: list):
        self.words = words
        self.y0, self.y1 = min(w[1] for w in words), max(w[3] for w in words)
        self.line = sorted(w[3] - w[1] for w in words)[len(words) // 2]  # height of its text
        self.cells: dict[int, list] = {}
        self.span: tuple[int, int] | None = None  # columns that a text runs over, first and last
        for run in _runs(words):
            x0, x1 = run[0][0], run[-1][2]
            first = _column(x0 + SLACK, xs)
            last = max(first, _column(x1 - SLACK, xs))
            if first != last:
                self.span = (min(first, self.span[0]), max(last, self.span[1])) if self.span else (first, last)
            self.cells.setdefault(first if first != last else _column((x0 + x1) / 2, xs), []).extend(run)

    def aligned(self) -> bool:
        return self.span is None and len(self.cells) >= 2

    def valued(self) -> bool:
        """Do figures fill half of its cells at least, the first column apart?"""
        cells = [words for c, words in self.cells.items() if c]
        figures = sum(1 for words in cells if any(_figure(w[4]) for w in words))
        return self.aligned() and 2 * figures >= len(cells) and figures > 0

    def left(self) -> float | None:
        return min(w[0] for w in self.cells[0]) if 0 in self.cells else None

    def add(self, other: "_Block", xs: list) -> "_Block":
        return _Block(self.words + other.words, xs)


def _column(x: float, xs: list) -> int:
    for c in range(len(xs) - 2, -1, -1):
        if x >= xs[c]:
            return c
    return 0


def _runs(words: list) -> list[list]:
    """The words of each line, cut where the gap is wider than a space."""
    rows: list[list] = []
    for w in sorted(words, key=lambda w: (w[1] + w[3]) / 2):
        middle = (w[1] + w[3]) / 2
        row = next((r for r in rows[-3:] if abs(r[0] - middle) <= 0.3 * (w[3] - w[1])), None)
        if row:
            row[1].append(w)
        else:
            rows.append([middle, [w]])
    out = []
    for _, row in rows:
        row.sort()
        run = [row[0]]
        for w in row[1:]:
            if w[0] - run[-1][2] > 0.6 * (w[3] - w[1]):
                out.append(run)
                run = []
            run.append(w)
        out.append(run)
    return out


def _blocks(words: list, xs: list) -> list[_Block]:
    """The words in blocks from top to bottom: words whose heights overlap are in the same one."""
    groups: list[list] = []  # [bottom, words]
    for w in sorted(words, key=lambda w: w[1]):
        inset = 0.2 * (w[3] - w[1])
        if groups and w[1] + inset < groups[-1][0]:
            groups[-1][0] = max(groups[-1][0], w[3] - inset)
            groups[-1][1].append(w)
        else:
            groups.append([w[3] - inset, [w]])
    return [_Block(g[1], xs) for g in groups]


def _records(words: list, xs: list) -> list[_Block]:
    """The rows of a zone without lines between them. A block with a single cell belongs to the row
    it is close to, and further from the other one; else it is a row (the title of a group)."""
    rows: list[_Block] = []
    blocks = _blocks(words, xs)
    for i, b in enumerate(blocks):
        if rows and len(b.cells) == 1 and b.span is None:
            column = next(iter(b.cells))
            before = b.y0 - rows[-1].y1
            after = blocks[i + 1].y0 - b.y1 if i + 1 < len(blocks) else None
            same = column in rows[-1].cells and (
                column > 0 or abs(b.left() - (rows[-1].left() or 0)) <= SLACK)
            if same and rows[-1].aligned() and before <= 0.6 * b.line and (
                    column > 0 or after is None or before < 0.6 * after):
                rows[-1] = rows[-1].add(b, xs)
                continue
        if (rows and b.aligned() and len(rows[-1].cells) == 1 and rows[-1].span is None
                and 0 in rows[-1].cells and 0 in b.cells and abs(b.left() - rows[-1].left()) <= SLACK):
            gap = b.y0 - rows[-1].y1
            before = rows[-1].y0 - rows[-2].y1 if len(rows) > 1 else None
            if gap <= 0.6 * b.line and before is not None and gap < 0.6 * before:
                rows[-1] = rows[-1].add(b, xs)
                continue
        rows.append(b)
    return rows


# ---- the table put right -------------------------------------------------------------------

def _edges(values: list[float]) -> list[float]:
    out: list[list[float]] = []
    for v in sorted(values):
        if out and v - out[-1][-1] <= 3:
            out[-1].append(v)
        else:
            out.append([v])
    return [sum(g) / len(g) for g in out]


def _inside(words: list, box: Any) -> list:
    return [w for w in words if box[0] <= (w[0] + w[2]) / 2 <= box[2] and box[1] <= (w[1] + w[3]) / 2 <= box[3]]


def _rows_of(blocks: list[_Block], xs: list, y0: float, y1: float) -> list[tuple[list, list]]:
    """(row, boxes) of each block, the zone from y0 to y1 shared between them."""
    out = []
    cuts = [y0] + [(a.y1 + b.y0) / 2 for a, b in zip(blocks, blocks[1:])] + [y1]
    last = len(xs) - 1
    for b, top, bottom in zip(blocks, cuts, cuts[1:]):
        row: list = []
        boxes: list = []
        c = 0
        while c < last:
            end = c
            if b.span and c == b.span[0]:
                end = b.span[1]
            box = (xs[c], top, xs[end + 1], bottom)
            words = [w for k in range(c, end + 1) for w in b.cells.get(k, ())]
            row += [{"text": text_of(words), "cs": end - c + 1, "rs": 1}] + [None] * (end - c)
            boxes += [box] + [None] * (end - c)
            c = end + 1
        out.append((row, boxes))
    return out


def _filled(row: list) -> list:
    return [c for c in row if c and c["text"]]


def _has_values(rows: list) -> bool:
    return any(_figure(line) for row in rows for c in row[1:] if c for line in c["text"].split("\n"))


def refit(table: dict, words: list, floor: float) -> dict:
    """The table with its rows cut where its text asks it. ``words``: (x0, y0, x1, y1, text) of the
    page; ``floor``: the y that a table goes on to at most (the next table, or the end of the page)."""
    rows, cells = table["rows"], table["cells"]
    if not rows or not rows[0] or any(len(r) != len(rows[0]) or len(b) != len(r) for r, b in zip(rows, cells)):
        return table
    boxes = [b for row in cells for b in row if b]
    xs = _edges([x for b in boxes for x in (b[0], b[2])])
    if len(xs) != len(rows[0]) + 1 or len(xs) < 3:
        return table
    out: list[tuple[list, list]] = []
    for r, (row, line) in enumerate(zip(rows, cells)):
        known = [b for b in line if b]
        fresh = None
        # a cell that comes from the row above, or goes on in the next one, leaves its rows alone
        if known and all(c is None or c["rs"] == 1 for c in row) and sum(c["cs"] for c in row if c) == len(row):
            y0, y1 = min(b[1] for b in known), max(b[3] for b in known)
            fresh = _cut(row, _inside(words, (xs[0], y0, xs[-1], y1)), xs, first=r == 0)
        if fresh:
            out += _rows_of(fresh, xs, y0, y1)
        elif _filled(row) or not known or max(b[3] for b in known) - min(b[1] for b in known) >= SPACER \
                or any(c is None for c in row) or any(c["rs"] > 1 for c in row if c):
            out.append((row, line))
    bottom = max(b[3] for b in boxes)
    if out and not _has_values([row for row, _ in out]):
        more = _below(words, xs, bottom, floor)
        if more:
            bottom = more[-1].y1 + 2
            out += _rows_of(more, xs, max(b[3] for b in boxes), bottom)
    if not table.get("lined"):
        while len(out) > 2 and _prose(out[0][0]):
            del out[0]
        while len(out) > 2 and _prose(out[-1][0]):
            del out[-1]
    kept = [b for _, line in out for b in line if b]
    if not kept:
        return table
    x0, x1 = table["bbox"][0], table["bbox"][2]
    y0, y1 = min(b[1] for b in kept), max(b[3] for b in kept)
    return {**table, "rows": [r for r, _ in out], "cells": [c for _, c in out], "bbox": (x0, y0, x1, y1)}


def joined(tables: list[dict]) -> list[dict]:
    """The tables cut at a shaded row put together again: same columns, one under the other."""
    out: list[dict] = []
    for t in sorted(tables, key=lambda t: (t["bbox"][1], t["bbox"][0])):
        a = next((o for o in out if abs(t["bbox"][1] - o["bbox"][3]) <= 4 and len(o["rows"][0]) == len(t["rows"][0])
                  and all(abs(x - y) <= 2 for x, y in zip(_sides(o), _sides(t)))), None)
        if a is None:
            out.append(t)
        else:
            a.update(rows=a["rows"] + t["rows"], cells=a["cells"] + t["cells"],
                     bbox=(*a["bbox"][:3], t["bbox"][3]))
    return out


def _sides(table: dict) -> list[float]:
    return _edges([x for row in table["cells"] for b in row if b for x in (b[0], b[2])])


def _prose(row: list) -> bool:
    full = _filled(row)
    return len(full) == 1 and len(full[0]["text"].split()) >= PROSE


def _cut(row: list, words: list, xs: list, first: bool) -> list[_Block] | None:
    """The rows held by a row of the grid, None when it is one row as it is."""
    if not words:
        return None
    blocks = _records(words, xs)
    valued = [b for b in blocks if b.valued()]
    if any(c and c["cs"] > 1 and c["text"] for c in row) and not first:
        # one cell over several columns, whose words stand in these columns
        if any(b.aligned() for b in blocks):
            return blocks
        return None
    if len(blocks) < 2 or len(valued) < 2:
        return None
    # every value at the height of another one: rows, not a cell of several lines beside a value
    if first and not blocks[0].aligned():
        return None
    return blocks


def _below(words: list, xs: list, bottom: float, floor: float) -> list[_Block]:
    """The rows without lines that follow a header: aligned in its columns, close to each other."""
    under = [w for w in words if bottom - 1 <= (w[1] + w[3]) / 2 <= floor]
    out: list[_Block] = []
    held: list[_Block] = []  # the title of a group, a row only if values follow it
    last = bottom
    for b in _records(under, xs):
        x0, x1 = min(w[0] for w in b.words), max(w[2] for w in b.words)
        if b.y0 - last > 2.5 * b.line or x0 < xs[0] - SLACK or x1 > xs[-1] + SLACK:
            break
        if b.valued():
            out += held + [b]
            held = []
        elif b.span is None and list(b.cells) == [0] and not held and len(b.words) < PROSE:
            held = [b]
        else:
            break
        last = b.y1
    return out


# ---- the table drawn in a picture ----------------------------------------------------------
#
# A scan or a photo is put upright (sheet, tilt, quarter turn) in memory only, its lines are found by
# OpenCV and wiped out, then Tesseract reads the whole page once and, a second time, the cells whose
# ink gave no word. Measured on the pages of the user (tmp/banc-91, 2026-12-23) against img2table,
# which found fewer tables and wants another build of OpenCV than the one of the application.
# Numbers below are pixels unless said; ``unit`` is the width of the picture over 100.

LONGEST = 4200    # pixels of the longest side of a picture read: a phone gives 4 000, A4 at 300 dpi 3 508
SHADE = 130       # a level darker than this makes a band when it fills a zone
TILT = 8.0        # degrees put right on each side
LARGER = 1.5      # how much larger a cell is read the second time
KNOWN = set("le la les de des du et en au aux un une pour par sur dans vous votre vos nous total date "
            "montant prix nom est sont avec que qui the of and to in for".split())


def dpi_of(rect: Any, wanted: int) -> int:
    """The resolution a page is drawn at to be read: ``wanted``, less for a page as large as a photo."""
    return max(1, min(wanted, int(72 * LONGEST / max(rect.width, rect.height, 1))))


def _array(pix: pymupdf.Pixmap):
    import numpy as np

    if pix.n != 1:
        pix = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.Pixmap(pix, 0) if pix.alpha else pix)
    return np.frombuffer(pix.samples_mv, np.uint8).reshape(pix.height, pix.stride)[:, :pix.width].copy()


def _pixmap(gray) -> pymupdf.Pixmap:
    return pymupdf.Pixmap(pymupdf.csGRAY, gray.shape[1], gray.shape[0], gray.tobytes(), False)


def _dark(gray, block: int | None = None, faint: int = 12):
    """The ink: what is darker than the paper around it, 255 on 0."""
    import cv2

    size = (block or max(15, gray.shape[1] // 80)) | 1
    return cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, size, faint)


def _paper(gray):
    """The level of the paper around each point, far wider than a band or a letter."""
    import cv2

    h, w = gray.shape
    tiny = cv2.resize(gray, (max(1, w // 32), max(1, h // 32)), interpolation=cv2.INTER_AREA)
    return cv2.resize(cv2.medianBlur(tiny, 21), (w, h), interpolation=cv2.INTER_LINEAR)


def _bands(within):
    """The zones that ``within`` (a picture of booleans) fills: a dark or a coloured row, 255 on 0."""
    import cv2
    import numpy as np

    unit = within.shape[1] / 100
    dark = within.astype(np.float32)
    size = int(max(9, 1.4 * unit)) | 1
    full = (cv2.boxFilter(dark, -1, (size, size)) > 0.5).astype(np.uint8)
    full = cv2.morphologyEx(full, cv2.MORPH_OPEN, np.ones((int(max(5, unit)), int(max(9, 3 * unit))), np.uint8))
    _, _, stats, _ = cv2.connectedComponentsWithStats(full)
    for x, y, w, h, area in stats[1:].tolist():
        if area < 0.75 * w * h:
            continue
        # a rectangle: its sides are where the picture turns dark, which the letters blurred
        x0, y0 = max(0, x - size), max(0, y - size)
        zone = dark[y0:y + h + size, x0:x + w + size]
        down = np.flatnonzero(zone[:, x - x0:x - x0 + w].mean(1) > 0.5)
        across = np.flatnonzero(zone[y - y0:y - y0 + h].mean(0) > 0.5)
        if len(down) and len(across):
            full[y:y + h, x:x + w] = 0
            full[y0 + down[0]:y0 + down[-1] + 1, x0 + across[0]:x0 + across[-1] + 1] = 1
            # the white between two rows is none of them
            full[y0:y0 + zone.shape[0], x0:x0 + zone.shape[1]][zone[:, x - x0:x - x0 + w].mean(1) < 0.2] = 0
    return full * 255


def even(gray, *zones):
    """The picture as on white paper: shadows gone, and in the ``zones`` (``_bands``), whose ground is
    darker than the paper, the light letters made dark."""
    import cv2
    import numpy as np

    h, w = gray.shape
    k = 4
    small = cv2.resize(gray, (max(1, w // k), max(1, h // k)), interpolation=cv2.INTER_AREA)
    ground = cv2.medianBlur(small, max(3, min(255, w // k // 24)) | 1)
    ground = np.maximum(cv2.resize(ground, (w, h), interpolation=cv2.INTER_LINEAR), 1).astype(np.float32)
    g = gray.astype(np.float32)
    out = g / ground
    for bands in zones:
        labels = cv2.connectedComponents(bands)[1]
        for n in range(1, int(labels.max()) + 1):
            inside = labels == n
            level = float(np.median(gray[inside]))
            light = 1 - (g[inside] - level) / (256 - level)
            out[inside] = np.minimum(light, g[inside] / max(level, 1)) if level > SHADE else light
    return (np.clip(out, 0, 1) * 255).astype(np.uint8)


# ---- upright

def _sheet(gray):
    """The 3x3 matrix and the size that put flat a sheet photographed on something darker, else None."""
    import cv2
    import numpy as np

    h, w = gray.shape
    k = 800 / max(h, w)
    small = cv2.GaussianBlur(cv2.resize(gray, None, fx=k, fy=k, interpolation=cv2.INTER_AREA), (0, 0), 3)
    level, light = cv2.threshold(small, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    light = cv2.morphologyEx(light, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
    light = cv2.morphologyEx(light, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    shapes, _ = cv2.findContours(light, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not shapes:
        return None
    shape = cv2.convexHull(max(shapes, key=cv2.contourArea))
    area = cv2.contourArea(shape) / small.size
    if not 0.12 <= area <= 0.92:
        return None
    corners = next((c for e in (0.02, 0.03, 0.05, 0.08)
                    if len(c := cv2.approxPolyDP(shape, e * cv2.arcLength(shape, True), True)) == 4), None)
    if corners is None or cv2.contourArea(corners) < 0.85 * cv2.contourArea(shape):
        return None
    inside = np.zeros_like(small)
    cv2.fillConvexPoly(inside, corners, 255)
    if float(np.median(small[inside > 0])) - float(np.median(small[inside == 0])) < 40:
        return None  # a pale picture, not a sheet on a table
    p = corners.reshape(4, 2).astype(np.float32) / k
    total, apart = p.sum(1), p[:, 1] - p[:, 0]
    quad = np.float32([p[total.argmin()], p[apart.argmin()], p[total.argmax()], p[apart.argmax()]])
    wide = int(max(np.linalg.norm(quad[1] - quad[0]), np.linalg.norm(quad[2] - quad[3])))
    high = int(max(np.linalg.norm(quad[3] - quad[0]), np.linalg.norm(quad[2] - quad[1])))
    if min(wide, high) < 200 or len({tuple(q) for q in quad.tolist()}) < 4:
        return None
    return cv2.getPerspectiveTransform(quad, np.float32([[0, 0], [wide, 0], [wide, high], [0, high]])), (wide, high)


def _sharp(ink, angle: float) -> float:
    """How well the lines of text and the rules lie flat once the ink is turned by ``angle``."""
    import cv2
    import numpy as np

    h, w = ink.shape
    turned = cv2.warpAffine(ink, cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1), (w, h))
    rows = turned.sum(1, dtype=np.float64) / 255
    return float(((rows[1:] - rows[:-1]) ** 2).sum())


def _tilt(gray) -> float:
    """The angle, in degrees, that puts the lines of the picture flat; 0 when nothing says it."""
    import cv2

    k = min(1.0, 1000 / max(gray.shape))
    ink = _dark(cv2.resize(gray, None, fx=k, fy=k, interpolation=cv2.INTER_AREA), 15)
    if not ink.any():
        return 0.0
    steps = int(TILT * 2)
    best = max((n / 2 for n in range(-steps, steps + 1)), key=lambda a: _sharp(ink, a))
    best = max((best + n / 10 for n in range(-4, 5)), key=lambda a: _sharp(ink, a))
    return best if abs(best) >= 0.2 and _sharp(ink, best) > 1.1 * _sharp(ink, 0) else 0.0


def _lying(gray) -> bool:
    """Do the lines of text go up or down the picture? Its letters are joined into lines each way:
    along the text, they make long thin strips."""
    import cv2
    import numpy as np

    k = min(1.0, 1400 / max(gray.shape))
    small = cv2.resize(gray, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    ink = _dark(small, 15)
    unit = max(small.shape) // 25
    drawn = [cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones(size, np.uint8)) for size in ((1, unit), (unit, 1))]
    for one in drawn:  # without the rules of the table, which go both ways
        ink = cv2.subtract(ink, cv2.dilate(one, np.ones((3, 3), np.uint8)))
    # the letters are joined by less than their height, whatever the size of the picture
    letters = [max(s[2], s[3]) for s in cv2.connectedComponentsWithStats(ink)[2][1:].tolist() if min(s[2], s[3]) >= 3]
    if not letters:
        return False
    near = max(3, int(0.6 * float(np.median(letters)))) | 1

    def strips(size) -> int:
        joined = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones(size, np.uint8))
        _, _, stats, _ = cv2.connectedComponentsWithStats(joined)
        long, thin = (2, 3) if size[0] == 1 else (3, 2)
        return int(sum(s[4] for s in stats[1:] if s[long] > 3 * s[thin] and s[long] > 25))

    flat, tall = strips((1, near)), strips((near, 1))
    return tall > 1.5 * flat and tall > 0.1 * int((ink > 0).sum())


def _sense(words: list) -> float:
    """How much of what the OCR read is words and figures: near 0 for a page upside down or a hand."""
    letters = [w[4].strip(".,;:()'’\"«»*").lower() for w in words]
    letters = [w for w in letters if w]
    if not letters:
        return 0.0
    good = sum(3 if w in KNOWN else 1 for w in letters if w in KNOWN or len(w) > 2 and _figure(w) or len(w) > 4 and w.isalpha())
    return good / (len(letters) + 10)


# ---- the lines

def rules(gray, bare, bands) -> tuple[list[dict], Any]:
    """The grids drawn in an upright picture and by the edges of its bands, and the mask of their lines. Each grid: ``xs`` and
    ``ys``, its lines, and ``cells``, rows of (column span, row span) or None where a merged cell lies."""
    import cv2
    import numpy as np

    h, w = bare.shape
    unit = w / 100
    ink = np.where(bands > 0, _dark(bare, faint=8), _dark(gray, faint=8))
    ink = cv2.bitwise_or(ink, cv2.morphologyEx(bands, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)))
    length = int(max(24, 2.6 * unit))
    lines, parts = [], []
    for flat in (True, False):
        # a line a little bent or tilted steps from a row of pixels to the next: made thicker first
        near = cv2.dilate(ink, np.ones((3, 1) if flat else (1, 3), np.uint8))
        size = (1, length) if flat else (length, 1)
        found = cv2.morphologyEx(near, cv2.MORPH_OPEN, np.ones(size, np.uint8))
        found = cv2.morphologyEx(found, cv2.MORPH_CLOSE, np.ones((1, length // 2) if flat else (length // 2, 1), np.uint8))
        _, _, stats, _ = cv2.connectedComponentsWithStats(found)
        labels = cv2.connectedComponents(found)[1]
        for n, (x, y, wide, high, area) in enumerate(stats.tolist()):
            along, across = (wide, high) if flat else (high, wide)
            if n == 0 or along < length or area / along > max(8, 0.6 * unit):
                continue
            part = labels[y:y + high, x:x + wide] == n
            parts.append((x, y, part))
            at = float((part.sum(1 if flat else 0) * (np.arange(across) + 0.5)).sum() / part.sum())
            lines.append((flat, (y if flat else x) + at, x if flat else y, (x if flat else y) + along, len(lines)))
    slack = max(4.0, 0.7 * unit)
    grids, wiped = [], {s[4] for s in lines if s[3] - s[2] > 6 * unit}
    for group in _crossing(lines, slack):
        group = _held(group, slack, 6 * unit)
        grid = _grid(group, 1.6 * slack)
        if grid and grid["xs"][-1] - grid["xs"][0] > 12 * unit and grid["ys"][-1] - grid["ys"][0] >= 3 * unit:
            grid["lines"] = group
            grids.append(grid)
            wiped |= {s[4] for s in group}
    mask = np.zeros_like(bare)  # the strokes of the letters stay out of it
    for n in wiped:
        x, y, part = parts[n]
        mask[y:y + part.shape[0], x:x + part.shape[1]][part] = 255
    # a frame inside a cell of a table is no table of its own
    grids = [g for g in grids if not any(o is not g and o["xs"][0] <= g["xs"][0] and g["xs"][-1] <= o["xs"][-1]
                                         and o["ys"][0] <= g["ys"][0] and g["ys"][-1] <= o["ys"][-1] for o in grids)]
    return sorted(grids, key=lambda g: (g["ys"][0], g["xs"][0])), mask


def _held(lines: list, slack: float, short: float) -> list:
    """The lines without the short ones that end nowhere: a side of a cell goes from a line to another
    one, the foot of a big letter or an underline does not."""
    while True:
        kept = [s for s in lines
                if s[3] - s[2] > short or all(any(o[0] != s[0] and abs(o[1] - end) <= 2 * slack and o[2] - slack <= s[1] <= o[3] + slack
                           for o in lines) for end in s[2:4])]
        if len(kept) == len(lines):
            return kept
        lines = kept


def _crossing(lines: list, slack: float) -> list[list]:
    """The lines in groups that cross or touch each other."""
    parent = list(range(len(lines)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, (fa, a, a0, a1, _) in enumerate(lines):
        for j in range(i):
            fb, b, b0, b1, _ = lines[j]
            if fa != fb and a0 - slack <= b <= a1 + slack and b0 - slack <= a <= b1 + slack:
                parent[root(i)] = root(j)
    groups: dict[int, list] = {}
    for i, line in enumerate(lines):
        groups.setdefault(root(i), []).append(line)
    return list(groups.values())


def _axis(lines: list, slack: float) -> tuple[list[float], list[list]]:
    """The places of parallel lines, those of the same place together, with the parts they cover."""
    places: list[list] = []
    for _, at, a, b, _ in sorted(lines, key=lambda s: s[1]):
        if places and at - places[-1][0][-1] <= slack:
            places[-1][0].append(at)
            places[-1][1].append((a, b))
        else:
            places.append([[at], [(a, b)]])
    return [sum(p[0]) / len(p[0]) for p in places], [p[1] for p in places]


def _covered(parts: list, a: float, b: float) -> bool:
    return sum(max(0, min(b, q) - max(a, p)) for p, q in parts) >= 0.6 * (b - a)


def _main(at: list, parts: list, other: list) -> tuple[list, list]:
    """The lines without a mark in one low row alone, a letter more often than a side of a cell."""
    if len(at) < 4 or len(other) < 2:
        return at, parts
    whole = other[-1] - other[0]
    kept = [n for n, cover in enumerate(parts)
            if n in (0, len(at) - 1) or sum(b - a for a, b in cover) >= 0.2 * whole]
    return [at[n] for n in kept], [parts[n] for n in kept]


def _long(grid: dict, unit: float) -> dict:
    """The grid by its long lines alone: a hand draws frames and arrows in the cells."""
    whole = {True: grid["xs"][-1] - grid["xs"][0], False: grid["ys"][-1] - grid["ys"][0]}
    slack = max(4.0, 0.7 * unit)
    lines = [s for s in grid["lines"] if s[3] - s[2] >= 0.5 * whole[s[0]]]
    return _grid(lines, 1.6 * slack) or grid


def _open_side(at: list, parts: list, other: list, others: list, slack: float) -> None:
    """The sides a table has not: its lines go on past the last one across them, and end together."""
    if len(other) < 3 or not at:
        return
    starts, ends = [min(a for a, _ in p) for p in others], [max(b for _, b in p) for p in others]
    low, high = other[0], other[-1]
    for first, tips in ((True, starts), (False, ends)):
        middle = sorted(tips)[len(tips) // 2]
        out = at[0] - middle if first else middle - at[-1]
        if out > 4 * slack and 3 * sum(1 for t in tips if abs(t - middle) <= 2 * slack) >= 2 * len(tips):
            at.insert(0 if first else len(at), middle)
            parts.insert(0 if first else len(parts), [(low, high)])


def _grid(lines: list, slack: float) -> dict | None:
    xs, downs = _axis([s for s in lines if not s[0]], slack)
    ys, acrosses = _axis([s for s in lines if s[0]], slack)
    xs, downs = _main(xs, downs, ys)
    before = list(ys), list(acrosses)
    _open_side(ys, acrosses, xs, downs, slack)
    _open_side(xs, downs, *before, slack)
    cols, rows = len(xs) - 1, len(ys) - 1
    if cols < 1 or rows < 1:
        return None
    # the cells without a line between them are one
    seen: dict[tuple[int, int], tuple] = {}
    cells: list[list] = [[(1, 1)] * cols for _ in range(rows)]
    for r in range(rows):
        for c in range(cols):
            if (r, c) in seen:
                continue
            group, todo = {(r, c)}, [(r, c)]
            while todo:
                i, j = todo.pop()
                for ni, nj, parts, a, b in (
                        (i, j + 1, downs[j + 1], ys[i], ys[i + 1]), (i, j - 1, downs[j], ys[i], ys[i + 1]),
                        (i + 1, j, acrosses[i + 1], xs[j], xs[j + 1]), (i - 1, j, acrosses[i], xs[j], xs[j + 1])):
                    if 0 <= ni < rows and 0 <= nj < cols and (ni, nj) not in group and not _covered(parts, a, b):
                        group.add((ni, nj))
                        todo.append((ni, nj))
            seen.update(dict.fromkeys(group, (r, c)))
            deep, wide = max(i for i, _ in group) - r + 1, max(j for _, j in group) - c + 1
            if len(group) == deep * wide and min(j for _, j in group) == c:
                for i, j in group:
                    cells[i][j] = None
                cells[r][c] = (wide, deep)
    grid = _closed_up(xs, ys, cells)
    return grid if len(grid["xs"]) > 2 or len(grid["ys"]) > 2 else None


def _closed_up(xs: list, ys: list, cells: list) -> dict:
    """The grid without the lines where no cell starts: the parts of a bent line, seen as several."""
    rows, cols = len(cells), len(cells[0])
    ry = [r for r in range(rows) if any(cells[r])] + [rows]
    cx = [c for c in range(cols) if any(row[c] for row in cells)] + [cols]
    out = [[cells[r][c] and (sum(1 for x in cx if c <= x < c + cells[r][c][0]), sum(1 for y in ry if r <= y < r + cells[r][c][1]))
            for c in cx[:-1]] for r in ry[:-1]]
    return {"xs": [xs[c] for c in cx], "ys": [ys[r] for r in ry], "cells": out}


def wiped(gray, mask):
    """The picture with the lines of ``mask`` made white."""
    import cv2
    import numpy as np

    out = gray.copy()
    out[cv2.dilate(mask, np.ones((5, 5), np.uint8)) > 0] = 255
    return out


# ---- the reading

def _ocr(gray, tessdata: str) -> list:
    """The words of the picture, in its pixels."""
    from app.engine import ocr

    k = 72 / ocr.DPI
    h, w = gray.shape
    with pymupdf.open() as doc:
        page = doc.new_page(width=w * k, height=h * k)
        page.insert_image(page.rect, pixmap=_pixmap(gray))
        return [(r.x0 / k, r.y0 / k, r.x1 / k, r.y1 / k, word) for r, word in ocr._ocr_words(page, tessdata)]


def _inked(clean, box: tuple) -> bool:
    """Is something written in the box: a mark as high as a small letter, not a speck?"""
    import cv2

    x0, y0, x1, y1 = (int(v) for v in box)
    edge = max(3, clean.shape[1] // 300)
    zone = clean[y0 + edge:y1 - edge, x0 + edge:x1 - edge]
    if zone.size == 0:
        return False
    least = max(6, clean.shape[1] // 330)
    _, _, stats, _ = cv2.connectedComponentsWithStats((zone < 150).astype("uint8"))
    return any((s[3] >= least or s[2] >= 1.5 * least) and s[4] >= 2 * least for s in stats[1:].tolist())


def _again(clean, boxes: list, tessdata: str) -> dict[int, list]:
    """The words, in the pixels of ``clean``, of a second reading of cells whose ink gave no word, one
    under the other on a sheet of their own, larger: a figure alone in its cell is often left out of
    the reading of a page."""
    import cv2
    import numpy as np

    pieces = []
    for x0, y0, x1, y1 in ((int(v) for v in b) for b in boxes):
        pieces.append(cv2.resize(clean[y0 + 3:y1 - 3, x0 + 3:x1 - 3], None, fx=LARGER, fy=LARGER,
                                 interpolation=cv2.INTER_CUBIC))
    gap = 60
    wide = max(p.shape[1] for p in pieces) + 2 * gap
    sheet = np.full((sum(p.shape[0] + gap for p in pieces) + gap, wide), 255, np.uint8)
    y, places = gap, []
    for p in pieces:
        sheet[y:y + p.shape[0], gap:gap + p.shape[1]] = p
        places.append((0, y - gap / 2, wide, y + p.shape[0] + gap / 2))
        y += p.shape[0] + gap
    words = _ocr(sheet, tessdata)
    out = {}
    for n, place in enumerate(places):
        x, y = int(boxes[n][0]) + 3 - gap / LARGER, int(boxes[n][1]) + 3 - (place[1] + gap / 2) / LARGER
        found = [(x + w[0] / LARGER, y + w[1] / LARGER, x + w[2] / LARGER, y + w[3] / LARGER, w[4])
                 for w in _inside(words, place)]
        if found:
            out[n] = found
    return out


def _bars(words: list, xs: list, ys: list) -> list:
    """The words without what the OCR reads in the rest of a line of the grid: a bar, a bracket."""
    out = []
    for w in words:
        near = 0.35 * (w[3] - w[1]) + 1
        text = w[4]
        if ys[0] <= (w[1] + w[3]) / 2 <= ys[-1]:
            if any(abs(w[0] - x) <= near for x in xs):
                text = text.lstrip("|[]¦")
            if any(abs(w[2] - x) <= near for x in xs):
                text = text.rstrip("|[]¦")
        if text:
            out.append((*w[:4], text))
    return out


def _parted(row: list, line: list, words: list, xs: list) -> None:
    """The cells over several columns cut where each of their texts stands in one: the white lines
    between the titles of a dark header are often too thin to be seen."""
    for c, cell in enumerate(row):
        if not cell or cell["cs"] == 1 or cell["rs"] > 1 or not cell["text"]:
            continue
        x0, y0, _, y1 = line[c]
        texts: dict[int, list] = {}
        for run in _runs(_inside(words, line[c])):
            first, last = _column(run[0][0] + SLACK, xs), _column(run[-1][2] - SLACK, xs)
            if first != last:
                break
            texts.setdefault(first, []).extend(run)
        else:
            if len(texts) > 1:
                for k in range(c, c + cell["cs"]):
                    row[k] = {"text": text_of(texts.get(k, [])), "cs": 1, "rs": 1}
                    line[k] = (xs[k], y0, xs[k + 1], y1)


def _table(grid: dict, words: list, clean, tessdata: str | None) -> dict:
    """The table of a grid: its cells read, those whose ink stays unread marked ``unread``."""
    from app.engine import ocr

    k = 72 / ocr.DPI  # in points, as the sizes that ``refit`` knows
    xs, ys = [x * k for x in grid["xs"]], [y * k for y in grid["ys"]]
    words = _bars([(*(v * k for v in w[:4]), w[4]) for w in words], xs, ys)
    rows, cells = [], []
    for r, spans in enumerate(grid["cells"]):
        row, line = [], []
        for c, span in enumerate(spans):
            box = span and (xs[c], ys[r], xs[c + span[0]], ys[r + span[1]])
            row.append(span and {"text": text_of(_inside(words, box)), "cs": span[0], "rs": span[1]})
            line.append(box)
        rows.append(row)
        cells.append(line)
        _parted(row, line, words, xs)
    table = refit({"bbox": (xs[0], ys[0], xs[-1], ys[-1]), "rows": rows, "cells": cells, "lined": True},
                  words, ys[-1])
    table["bbox"] = tuple(v / k for v in table["bbox"])
    table["cells"] = [[b and tuple(v / k for v in b) for b in line] for line in table["cells"]]
    empty = [(cell, box) for row, line in zip(table["rows"], table["cells"]) for cell, box in zip(row, line)
             if cell and not cell["text"] and _inked(clean, box)]
    read = _again(clean, [box for _, box in empty], tessdata) if empty and tessdata else {}
    for n, (cell, _) in enumerate(empty):
        text = text_of(read.get(n, []))
        if _sure(text):
            cell["text"] = text
        else:
            cell["unread"] = True
    return table


def _sure(text: str) -> bool:
    """Is a text read apart, without a page around it, one to keep? Figures and plain words."""
    words = text.split()
    return bool(words) and all(_figure(w) or w.strip(".,;:()'’-/").isalpha() and len(w) > 1 for w in words)


def _by_hand(tables: list, words: list) -> bool:
    """Are these cells written by hand? What Tesseract reads of a hand is no word nor figure."""
    inside = [w for t in tables for w in _inside(words, t["bbox"])]
    return bool(inside) and _sense(inside) < 0.25


def scaled(got: dict, sx: float, sy: float) -> dict:
    """The answer of ``read`` with its boxes in points."""
    def at(b):
        return b and (b[0] * sx, b[1] * sy, b[2] * sx, b[3] * sy)

    return {**got, "words": [(at(b), w) for b, w in got["words"]],
            "tables": [{**t, "bbox": at(t["bbox"]), "cells": [[at(b) for b in line] for line in t["cells"]]}
                       for t in got["tables"]]}


def lines_of(pix: pymupdf.Pixmap) -> tuple[list[dict], pymupdf.Pixmap]:
    """The grids of an upright picture, and the picture without their lines."""
    gray = _array(pix)
    grids, clean = _drawn(gray)
    return grids, _pixmap(clean)


def _drawn(gray) -> tuple[list[dict], Any]:
    bands = _bands(gray < SHADE)
    bare = even(gray, bands, _bands((gray >= SHADE) & (gray < 0.88 * _paper(gray))))
    grids, mask = rules(gray, bare, bands)
    return grids, wiped(bare, mask)


def _straight(gray, way) -> tuple[Any, Any]:
    """The picture with its small tilt undone, and ``way`` followed by that turn."""
    import cv2
    import numpy as np

    angle = _tilt(gray)
    if not angle:
        return gray, way
    h, w = gray.shape
    lean = np.vstack([cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1), [0, 0, 1]])
    return cv2.warpPerspective(gray, lean, (w, h), borderMode=cv2.BORDER_REPLICATE), lean @ way


def _moved(box: Any, way) -> tuple:
    """The box that holds ``box`` once moved by the matrix ``way``."""
    import cv2
    import numpy as np

    x0, y0, x1, y1 = box
    p = cv2.perspectiveTransform(np.array([[[x0, y0], [x1, y0], [x1, y1], [x0, y1]]], np.float64), way)[0]
    return (float(p[:, 0].min()), float(p[:, 1].min()), float(p[:, 0].max()), float(p[:, 1].max()))


def _returned(table: dict, undo) -> dict:
    return {**table, "bbox": _moved(table["bbox"], undo),
            "cells": [[b and _moved(b, undo) for b in line] for line in table["cells"]]}


def words_by_cells(pix: pymupdf.Pixmap, tessdata: str) -> list | None:
    """The words (box, text) of a picture that holds a table with lines, in its pixels; None without
    one. The recognition of the text reads it so: the lines of the tables wiped first, for the OCR
    leaves out much of what they surround, then the cells still without a word read apart. The rest
    of the page is read as it is."""
    import numpy as np

    from app.engine import ocr

    if max(pix.width, pix.height) > 1.25 * LONGEST:
        return None  # a plan: too large to look for its lines
    gray, way = _straight(_array(pix), np.eye(3))
    grids, clean = _drawn(gray)
    if not grids:
        return None
    sheet = gray.copy()
    for g in grids:
        x0, y0 = max(0, int(g["xs"][0]) - 8), max(0, int(g["ys"][0]) - 8)
        x1, y1 = int(g["xs"][-1]) + 9, int(g["ys"][-1]) + 9
        sheet[y0:y1, x0:x1] = clean[y0:y1, x0:x1]
    words = _ocr(sheet, tessdata)
    boxes = []
    for g in grids:
        xs, ys = g["xs"], g["ys"]
        words = _bars(words, xs, ys)
        boxes.append([(xs[c], ys[r], xs[c + span[0]], ys[r + span[1]])
                      for r, spans in enumerate(g["cells"]) for c, span in enumerate(spans) if span])
    empty = [b for table in boxes for b in table if not _inside(words, b) and _inked(clean, b)]
    read = _again(clean, empty, tessdata) if empty else {}
    more = {empty[n]: found for n, found in read.items() if _sure(text_of(found))}
    for table in boxes:  # row by row, cell by cell: the order in which the text of the page is copied
        placed = list(dict.fromkeys(w for b in table for w in _inside(words, b) + more.get(b, [])))
        known = set(placed)
        first = next((n for n, w in enumerate(words) if w in known), len(words))
        words = words[:first] + placed + [w for w in words[first:] if w not in known]
    undo = np.linalg.inv(way)
    return [(_moved(w[:4], undo), w[4]) for w in words]


def outlines(page: pymupdf.Page) -> bool:
    """Is every letter seen on the page an outline, under the hidden words of a recognition? So is a
    page of « Microsoft Print to PDF » whose text was recognised."""
    from app.engine import ocr

    spans = page.get_texttrace()
    return bool(spans) and all(s["type"] == 3 for s in spans) and ocr._draws_letters(page)


def under_text(page: pymupdf.Page) -> list[dict]:
    """The tables drawn in the image that fills a page, or among its outlined letters, read with the
    text laid over it: a page whose text was recognised. Nothing for another page."""
    import numpy as np

    from app.engine import ocr, tableaux

    whole = page.rect.get_area()
    if (not any((pymupdf.Rect(i["bbox"]) & page.rect).get_area() >= 0.7 * whole for i in page.get_image_info())
            and not outlines(page)):
        return []
    words = page.get_text("words")
    if not words:
        return []
    pix = page.get_pixmap(dpi=dpi_of(page.rect, ocr.DPI), colorspace=pymupdf.csGRAY, alpha=False, annots=False)
    sx, sy = pix.width / page.rect.width, pix.height / page.rect.height
    gray, way = _straight(_array(pix), np.eye(3))
    grids, clean = _drawn(gray)
    placed = [(*_moved((w[0] * sx, w[1] * sy, w[2] * sx, w[3] * sy), way), w[4]) for w in words]
    tables = [_returned(_table(g, placed, clean, None), np.linalg.inv(way)) for g in grids]
    return scaled({"words": [], "tables": [t for t in tables if tableaux.is_table(t["rows"])]}, 1 / sx, 1 / sy)["tables"]


def read(pix: pymupdf.Pixmap, tessdata: str, loose: bool = False) -> dict:
    """What a picture of a page holds: ``words`` (box, text) and ``tables``, in its pixels, whatever
    the way it lies. The tables without lines are looked for in a turned picture, or when ``loose``:
    in the others, the caller finds them from the words."""
    import cv2
    import numpy as np

    gray = _array(pix)
    h, w = gray.shape
    way = np.eye(3)
    flat = _sheet(gray)
    if flat:
        way, (w, h) = flat
        gray = cv2.warpPerspective(gray, way, (w, h), borderValue=255)
    quarter = _lying(gray)
    if quarter:
        way, gray = _quarter(h) @ way, cv2.rotate(gray, cv2.ROTATE_90_CLOCKWISE)
        h, w = gray.shape
    gray, way = _straight(gray, way)
    grids, clean = _drawn(gray)
    words = _ocr(clean, tessdata)
    over = False
    if _sense(words) < 0.6 and (quarter or len(words) > 8):
        other = _ocr(cv2.rotate(clean, cv2.ROTATE_180), tessdata)
        if _sense(other) > 1.3 * _sense(words):
            over, words = True, other
            way = np.array([[-1, 0, w], [0, -1, h], [0, 0, 1]], float) @ way
            clean = cv2.rotate(clean, cv2.ROTATE_180)
    tables = [_table(_reversed(g, w, h) if over else g, words, clean, tessdata) for g in grids[::-1 if over else 1]]
    if _by_hand(tables, words):
        plain = [_long(g, w / 100) for g in grids]
        tables = [_table(_reversed(g, w, h) if over else g, [], clean, None) for g in plain[::-1 if over else 1]]
        words = [x for x in words if not any(_inside([x], t["bbox"]) for t in tables)]
        words = words if _sense(words) >= 0.35 else []
    if (quarter or over or loose) and not tables and len(words) >= 4:
        tables = _without_lines(words, clean)
    undo = np.linalg.inv(way)

    return {"words": [(_moved(x[:4], undo), x[4]) for x in words], "tables": [_returned(t, undo) for t in tables]}


def _quarter(high: int):
    """The matrix of a quarter turn clockwise of a picture ``high`` pixels high."""
    import numpy as np

    return np.array([[0, -1, high], [1, 0, 0], [0, 0, 1]], float)


def _reversed(grid: dict, w: int, h: int) -> dict:
    """The grid of the picture upside down."""
    rows, cols = len(grid["cells"]), len(grid["cells"][0])
    cells: list[list] = [[None] * cols for _ in range(rows)]
    for r, row in enumerate(grid["cells"]):
        for c, span in enumerate(row):
            if span:
                cells[rows - r - span[1]][cols - c - span[0]] = span
    return {"xs": [w - x for x in reversed(grid["xs"])], "ys": [h - y for y in reversed(grid["ys"])], "cells": cells}


def _without_lines(words: list, clean) -> list[dict]:
    """The tables without lines of a picture, from its words laid over it on a page of its own: the
    layout analyser looks at both."""
    from app.engine import ocr, selection

    k = 72 / ocr.DPI
    high, wide = clean.shape
    with pymupdf.open() as doc:
        page = doc.new_page(width=wide * k, height=high * k)
        page.insert_image(page.rect, pixmap=_pixmap(clean))
        if not ocr._write_layer(page, [(pymupdf.Rect(w[:4]) * k, w[4]) for w in words], lenient=True):
            return []
        with pymupdf.open("pdf", doc.tobytes()) as again:
            found = selection._tables_of(again[0])
    return [{**t, "bbox": tuple(v / k for v in t["bbox"]),
             "cells": [[b and tuple(v / k for v in b) for b in line] for line in t["cells"]]} for t in found]
