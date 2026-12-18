"""Step 30: « Détecter les champs », proposals of fields read from the strokes and the text of a page.

Pure reading of an open ``pymupdf.Document``: nothing is written, the document,
its revision and its history stay as they were (recette 30, point 4).

The detection works in points of the page AS SHOWN (``page.rotation_matrix``),
so that « left », « above » and « a horizontal stroke » are those of the screen
on a turned page; every rectangle answered is in points of the UNROTATED page,
as every rectangle of ``formprep``.

What is proposed (point 1):

* a text field over a thin horizontal stroke no vertical stroke touches (a stroke
  touched by one is a side of a frame or of a table), with no text right on it
  (an underlined title) or across it (a struck text);
* a text field over a run of at least four ``_`` in the text;
* a text field in an empty frame (a rectangle drawn with no text in it, at least
  40 x 12 points; one ``re`` of the drawing, or four strokes meeting at the
  corners), of several lines when the frame is two lines high or more;
* a check box on a small square drawn (6 to 20 points a side, nearly square,
  empty), or on a box character (U+2610 and its kin, or a square of a symbol font).

No proposal overlaps a field of the page, nor another proposal: the boxes come
first, then the underscores, then the frames from the smallest, then the strokes.
"""

from __future__ import annotations

import re
import unicodedata

import pymupdf

from app.engine import overlay

MIN_FRAME_W, MIN_FRAME_H = 40.0, 12.0
MIN_SQUARE, MAX_SQUARE = 6.0, 20.0
MIN_STROKE = 30.0  # points: a shorter horizontal stroke is a dash, not a line to write on
MAX_STROKE_WIDTH = 2.0  # a thicker stroke is a rule of the layout
LINE_FIELD_H = 18.0  # height of the text field proposed over a stroke
MULTILINE_H = 28.0  # a frame of this height or more holds two lines
MAX_NAME = 40
MAX_SEGMENTS = 600  # strokes of a page beyond which frames are not assembled from strokes

# Box characters (U+2610 ☐, U+274F ❏ to U+2752 ❒, U+25A1 □, U+25A2 ▢, U+25FB ◻, U+2B1C ⬜)
BOX_CHARS = set("☐❏❐❑❒□▢◻⬜")
# Squares of the symbol fonts, by the character code the font maps to them
_SYMBOL_BOXES = {"dingbat": set("nopqr"), "wingding": set("nopqr¨")}

_LABEL_END = re.compile(r"[\s:]+\Z")
_RUN = re.compile("_{4,}")


# Default_Ignorable_Code_Point of Unicode (DerivedCoreProperties.txt), which the standard
# library does not expose, plus U+2800 BRAILLE PATTERN BLANK: characters that draw nothing
# though some are classed letters (the Hangul fillers) or symbols (55 B01)
_BLANK = ((0x00AD, 0x00AD), (0x034F, 0x034F), (0x061C, 0x061C), (0x115F, 0x1160),
          (0x17B4, 0x17B5), (0x180B, 0x180F), (0x200B, 0x200F), (0x202A, 0x202E),
          (0x2060, 0x206F), (0x2800, 0x2800), (0x3164, 0x3164), (0xFE00, 0xFE0F),
          (0xFEFF, 0xFEFF), (0xFFA0, 0xFFA0), (0xFFF0, 0xFFF8), (0x1BCA0, 0x1BCA3),
          (0x1D173, 0x1D17A), (0xE0000, 0xE0FFF))


def _draws(ch: str) -> bool:
    cp = ord(ch)
    return (unicodedata.category(ch)[0] not in "CZM"
            and not any(lo <= cp <= hi for lo, hi in _BLANK))


def visible(text: str) -> bool:
    """True when ``text`` holds a character that draws something: neither a control, format,
    private, unassigned, separator nor combining mark, nor a filler or default ignorable
    character (step 55, 50 B05 and 55 B01)."""
    return any(_draws(ch) for ch in text)


def clean_name(label: str) -> str:
    """The name of point 3: no colon nor space at the end, no dot, no control
    character, at most 40 characters; empty without a visible character."""
    text = re.sub(r"[\x00-\x1f\x7f]", "", label or "")
    text = " ".join(text.replace(".", "").replace("_", " ").split())
    text = _LABEL_END.sub("", text)
    text = _LABEL_END.sub("", text[:MAX_NAME])
    return text if visible(text) else ""


def _box_char(ch: str, font: str) -> bool:
    if ch in BOX_CHARS:
        return True
    font = font.lower()
    return any(key in font and ch in chars for key, chars in _SYMBOL_BOXES.items())


def _symbol_font(font: str) -> bool:
    font = font.lower()
    return any(key in font for key in _SYMBOL_BOXES)


def _area(r: pymupdf.Rect) -> float:
    return max(0.0, r.width) * max(0.0, r.height)


def _overlap(a: pymupdf.Rect, b: pymupdf.Rect, tol: float = 0.5) -> bool:
    return min(a.x1, b.x1) - max(a.x0, b.x0) > tol and min(a.y1, b.y1) - max(a.y0, b.y0) > tol


def _text(page: pymupdf.Page, m: pymupdf.Matrix) -> tuple[list, list, list]:
    """(words, boxes, underscores) of the page as shown: words are (Rect, text)
    with the box characters and the runs of underscores cut out; boxes and
    underscores are Rects."""
    words, boxes, runs = [], [], []
    raw = page.get_text("rawdict", flags=0)
    for block in raw.get("blocks", ()):
        for line in block.get("lines", ()):
            current: list = []  # [(Rect, char)]

            def flush() -> None:
                if not current:
                    return
                # runs of 4 or more underscores are fields, the rest is words
                text, start = "".join(c[1] for c in current), 0
                for run in [*_RUN.finditer(text), None]:
                    end = run.start() if run else len(text)
                    if text[start:end].strip("_"):
                        words.append((_union(c[0] for c in current[start:end]), text[start:end]))
                    if run:
                        runs.append(_union(c[0] for c in current[run.start():run.end()]))
                        start = run.end()
                current.clear()

            for span in line.get("spans", ()):
                font = span.get("font", "")
                symbol = _symbol_font(font)
                for c in span.get("chars", ()):
                    ch = c["c"]
                    r = pymupdf.Rect(c["bbox"]) * m
                    if _box_char(ch, font):
                        flush()
                        boxes.append(_glyph_square(c, line.get("dir", (1, 0)), m))
                    elif ch.isspace() or symbol or r.is_empty and ch != "_":
                        flush()
                    else:
                        current.append((r, ch))
            flush()
    return words, boxes, runs


def _glyph_square(char: dict, direction, m: pymupdf.Matrix) -> pymupdf.Rect:
    """The square a box character draws: as wide as its advance, standing on its
    base line (the box of a character is the height of the line, not of the glyph)."""
    dx, dy = direction
    box = pymupdf.Rect(char["bbox"])
    side = box.width if abs(dx) >= abs(dy) else box.height
    o = pymupdf.Point(char["origin"])
    along, up = pymupdf.Point(dx, dy) * side, pymupdf.Point(dy, -dx) * side
    corners = [p * m for p in (o, o + along, o + up, o + along + up)]
    return pymupdf.Rect(min(p.x for p in corners), min(p.y for p in corners),
                        max(p.x for p in corners), max(p.y for p in corners))


def _union(rects) -> pymupdf.Rect:
    out = None
    for r in rects:
        out = pymupdf.Rect(r) if out is None else out | r
    return out


def _strokes(page: pymupdf.Page, m: pymupdf.Matrix) -> tuple[list, list, list, bool]:
    """(horizontal strokes, vertical strokes, rectangles, anything drawn) as shown.

    A stroke is (x0, x1, y) or (y0, y1, x); a rectangle is a Rect."""
    hs, vs, rects = [], [], []
    drawn = False
    for path in page.get_drawings():
        drawn = True
        width = path.get("width")
        thin = width is None or width <= MAX_STROKE_WIDTH
        for item in path.get("items", ()):
            op = item[0]
            if op == "l":
                a, b = item[1] * m, item[2] * m
                if abs(a.y - b.y) < 1 and abs(a.x - b.x) >= 1:
                    if thin:
                        hs.append((min(a.x, b.x), max(a.x, b.x), (a.y + b.y) / 2))
                elif abs(a.x - b.x) < 1 and abs(a.y - b.y) >= 1:
                    vs.append((min(a.y, b.y), max(a.y, b.y), (a.x + b.x) / 2))
            elif op in ("re", "qu"):
                r = (item[1].rect if op == "qu" else pymupdf.Rect(item[1])) * m
                r.normalize()
                if op == "qu" and not item[1].is_rectangular:
                    continue
                if r.height <= 2 and r.width >= 1:
                    hs.append((r.x0, r.x1, (r.y0 + r.y1) / 2))
                elif r.width <= 2 and r.height >= 1:
                    vs.append((r.y0, r.y1, (r.x0 + r.x1) / 2))
                else:
                    rects.append(r)
    return _merged(hs), _merged(vs), rects, drawn


def _merged(segments: list) -> list:
    """Collinear strokes end to end (a dotted or cut line) made one."""
    out: list = []
    for s0, s1, c in sorted(segments, key=lambda s: (round(s[2]), s[0])):
        if out and abs(out[-1][2] - c) < 1 and s0 <= out[-1][1] + 3:
            p0, p1, pc = out[-1]
            out[-1] = (p0, max(p1, s1), pc)
        else:
            out.append((s0, s1, c))
    return out


def _touched(h: tuple, vs: list) -> bool:
    x0, x1, y = h
    return any(x0 - 2 <= x <= x1 + 2 and v0 - 2 <= y <= v1 + 2 for v0, v1, x in vs)


def _frames_of_strokes(hs: list, vs: list) -> list:
    """Rectangles drawn as four strokes: two horizontal strokes of the same span,
    and a vertical stroke at each end covering the height between them."""
    if len(hs) + len(vs) > MAX_SEGMENTS:
        return []
    found = []
    for i, (a0, a1, ay) in enumerate(hs):
        for b0, b1, by in hs[i + 1:]:
            if by - ay < MIN_SQUARE - 1 or abs(a0 - b0) > 2 or abs(a1 - b1) > 2:
                continue
            ends = [any(abs(x - end) <= 2 and v0 <= ay + 2 and v1 >= by - 2 for v0, v1, x in vs)
                    for end in (a0, a1)]
            if all(ends):
                found.append(pymupdf.Rect(min(a0, b0), ay, max(a1, b1), by))
    return found


def _holds_text(r: pymupdf.Rect, words: list) -> bool:
    inner = pymupdf.Rect(r.x0 + 1, r.y0 + 1, r.x1 - 1, r.y1 - 1)
    for w, _t in words:
        cx, cy = (w.x0 + w.x1) / 2, (w.y0 + w.y1) / 2
        if inner.x0 <= cx <= inner.x1 and inner.y0 <= cy <= inner.y1:
            return True
    return False


def _same_line(w: pymupdf.Rect, r: pymupdf.Rect) -> bool:
    """The word ``w`` stands on the line of the zone ``r`` (its middle within the zone,
    or most of its height across it)."""
    cy = (w.y0 + w.y1) / 2
    across = min(w.y1, r.y1) - max(w.y0, r.y0)
    return r.y0 - 2 <= cy <= r.y1 + 2 or across >= 0.5 * min(w.height, r.height)


def _phrase(words: list, start: int, step: int, zones: list, gap: float) -> str:
    """From the word ``start`` of ``words`` (sorted left to right on one line), the
    neighbours in direction ``step`` closer than ``gap`` points, up to a zone."""
    chosen = [start]
    i = start
    while 0 <= i + step < len(words):
        a, b = words[i][0], words[i + step][0]
        space = b.x0 - a.x1 if step > 0 else a.x0 - b.x1
        between = pymupdf.Rect(min(a.x1, b.x1), a.y0, max(a.x0, b.x0), a.y1)
        if space > gap or any(_overlap(between, z, 0) for z in zones):
            break
        i += step
        chosen.append(i)
    chosen.sort()
    return " ".join(words[k][1] for k in chosen)


def _label(zone: pymupdf.Rect, kind: str, words: list, zones: list) -> str:
    """The label next to ``zone`` (point 3): same line just left (just right first for
    a check box, whose label most often follows it), else just above."""
    others = [z for z in zones if z is not zone]
    line = sorted((w for w in words if _same_line(w[0], zone)), key=lambda w: w[0].x0)
    sides = (("right", "left") if kind == "checkbox" else ("left",))
    for side in sides:
        if side == "left":
            near = [i for i, w in enumerate(line) if w[0].x1 <= zone.x0 + 1 and zone.x0 - w[0].x1 <= 120]
            if near:
                i = max(near, key=lambda k: line[k][0].x1)
                if not any(_overlap(pymupdf.Rect(line[i][0].x1, zone.y0, zone.x0, zone.y1), z, 0)
                           for z in others):
                    name = clean_name(_phrase(line, i, -1, others, 6))
                    if name:
                        return name
        else:
            near = [i for i, w in enumerate(line) if w[0].x0 >= zone.x1 - 1 and w[0].x0 - zone.x1 <= 20]
            if near:
                i = min(near, key=lambda k: line[k][0].x0)
                name = clean_name(_phrase(line, i, 1, others, 6))
                if name:
                    return name
    above = [w for w in words if w[0].y1 <= zone.y0 + 2 and zone.y0 - w[0].y1 <= 20
             and w[0].x0 < zone.x1 and w[0].x1 > zone.x0 - 2]
    if not above:
        return ""
    closest = max(above, key=lambda w: w[0].y1)
    row = sorted((w for w in words if abs((w[0].y0 + w[0].y1) / 2 - (closest[0].y0 + closest[0].y1) / 2) <= 3),
                 key=lambda w: w[0].x0)
    first = min((i for i, w in enumerate(row) if w[0].x1 > zone.x0 - 2 and w[0].x0 < zone.x1),
                default=None)
    if first is None:
        return ""
    return clean_name(_phrase(row, first, 1, others, 6))


def detect_page(page: pymupdf.Page) -> tuple[list[dict], str | None]:
    """(proposals, none) of one page: see the module docstring."""
    m, back = page.rotation_matrix, page.derotation_matrix
    shown = page.rect
    words, boxes, runs = _text(page, m)
    hs, vs, rects, drawn = _strokes(page, m)
    taken = [pymupdf.Rect(w.rect) * m for w in overlay._widgets(page)]

    candidates: list[tuple[str, pymupdf.Rect, bool]] = []
    for b in boxes:
        candidates.append(("checkbox", b, False))
    for r in sorted(rects, key=_area):
        if MIN_SQUARE <= r.width <= MAX_SQUARE and MIN_SQUARE <= r.height <= MAX_SQUARE \
                and abs(r.width - r.height) <= 0.25 * max(r.width, r.height) and not _holds_text(r, words):
            candidates.append(("checkbox", r, False))
    for r in runs:
        candidates.append(("text", r, False))
    frames = rects + _frames_of_strokes(hs, vs)
    for r in sorted(frames, key=_area):
        if r.width < MIN_FRAME_W or r.height < MIN_FRAME_H:
            continue
        if r.width >= 0.9 * shown.width and r.height >= 0.9 * shown.height:
            continue  # the border of the page
        if not _holds_text(r, words):
            candidates.append(("text", r, r.height >= MULTILINE_H))
    for h in hs:
        x0, x1, y = h
        if x1 - x0 < MIN_STROKE or _touched(h, vs):
            continue
        over = [w for w, _t in words if min(w.x1, x1) - max(w.x0, x0) > 0]
        if any(y - 6 <= w.y1 <= y + 1.5 or w.y0 < y < w.y1 for w in over):
            continue  # an underlined or struck text
        top = max([y - LINE_FIELD_H] + [w.y1 + 1 for w in over if w.y1 <= y - 6 and w.y1 > y - LINE_FIELD_H])
        if y - top < MIN_SQUARE:
            continue
        candidates.append(("text", pymupdf.Rect(x0, top, x1, y), False))

    kept: list[tuple[str, pymupdf.Rect, bool]] = []
    for kind, r, multiline in candidates:
        r = r & shown
        if r.is_empty or any(_overlap(r, t) for t in taken) or any(_overlap(r, k[1]) for k in kept):
            continue
        kept.append((kind, r, multiline))

    zones = [k[1] for k in kept]
    proposals = []
    for kind, r, multiline in kept:
        rect = pymupdf.Rect(r) * back
        proposals.append({"kind": kind, "rect": [round(v, 2) for v in rect], "multiline": multiline,
                          "name": _label(r, kind, words, zones)})
    proposals.sort(key=lambda p: (round((pymupdf.Rect(p["rect"]) * m).y0 / 4),
                                  (pymupdf.Rect(p["rect"]) * m).x0))
    none = None
    if not proposals and not words:
        if page.get_image_info():
            none = "scan"
        elif not drawn:
            none = "empty"
    return proposals, none


def detect_one(doc: pymupdf.Document, page_no: int) -> dict:
    """``GET /api/formprep/detect?page=N`` (step 50): the proposals of one page, as one item of
    ``detect``. A page the detection cannot read answers no proposal and ``none`` « unreadable »,
    so that a run over the whole document counts it and goes on with the other pages."""
    page = doc[page_no]
    try:
        proposals, none = detect_page(page)
    except Exception as exc:  # noqa: BLE001  one page PyMuPDF cannot read never stops the others
        overlay.log.warning("detection of page %s failed: %s: %s", page_no, type(exc).__name__, exc)
        proposals, none = [], "unreadable"
    return {"page": page_no, "proposals": proposals, "none": none}


def detect(doc: pymupdf.Document) -> dict:
    """``GET /api/formprep/detect``: the proposals of every page; writes nothing."""
    pages, total = [], 0
    for page_no in range(doc.page_count):
        page = doc[page_no]
        proposals, none = detect_page(page)
        pages.append({"page": page_no, "proposals": proposals, "none": none})
        total += len(proposals)
    return {"pages": pages, "total": total}
