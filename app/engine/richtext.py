"""Editing the text of a page as in a word processor (step 07).

No user interface here: nothing imports fastapi or webview. Reads go through
``document.locked()``, writes through ``document.apply("richtext", fn, label)``,
so every edit is undoable and a failure inside ``fn`` restores the document.

Analysis (``analyze(page_no)``)
-------------------------------
By rules on the characters of the page content (``textedit._text(page, "rawdict")``,
no OCR, neither ``pymupdf4llm`` nor ``pymupdf.layout``: the executable leaves them
out). The block of MuPDF is never trusted alone (it may join a title and a close
paragraph, or two columns):

1. each line of MuPDF is cut at a gap of more than ``GUTTER`` sizes: a segment;
2. reading order by recursive cuts: a vertical gutter (a gap of the along
   intervals of at least ``GUTTER`` times the median size, with at least two
   rows on each side) splits columns, read left to right; otherwise the widest
   horizontal gap splits top from bottom. Every segment keeps the path of the
   vertical cuts above it: its column;
3. segments of one column on one baseline make a line;
4. a line is a title when its size is at least ``TITLE_RATIO`` times the median
   size of the page, or when it is short and bold throughout; ``titre1`` for the
   largest title size of the page, ``titre2`` for the others. A line that starts
   with a bullet or a number (``1.``, ``a)``) starts a list item, the next indented
   lines of the same size continue it. Consecutive lines of the same column,
   size and kind, at a regular baseline step, make one block. The size of a line
   is the size of its letters closest to the median size of the page: a passage
   of another size inside a paragraph line leaves it a paragraph line. The step
   between two lines is measured without what a larger passage adds to the
   reach of a line above or below its baseline (``_step``), which is also the
   spacing written (``_layout``);
5. the rules of a drawn table (``_Rules``, read by ``page.get_cdrawings()``) bound the
   paragraphs of its cells: a rule along the text, wider than two lines on both sides,
   ends the block between them; a rule down the page that meets such a rule cuts the
   line of MuPDF and gives each side its own column, read whole (``_with_cells``). A
   page without such rules reads as without this point. An edited cell of one line may
   fill its cell up to the side (``_cell_span``).

Coordinates are those of the unrotated page (``Editor.onPageClick``), as in step
04; ``display_rect`` is the rectangle on the displayed (rotated) page.

Writing (``edit``, ``insert``)
------------------------------
The old lines are erased by ``textedit.erase`` on a band tight on their letters
(as ``textedit._band``), then the new text is cut into lines at the width of the
block, with the width of each passage measured by its ``fonts.FontPlan``, and each
word written at its place along the baseline. A passage keeps the original font
of its span when that font has its letters and its variant (``fonts.choose``);
another variant is taken from a span of the page of the same family, or else from
``fonts.replacement`` (a font of Windows, reported as a substitution).

The words of a line are written in one text object by ``_write_line``, with the
font resources and codes of ``fonts.install`` and ``FontPlan.encode`` as
``textedit.write`` does. ``textedit.write`` itself is not called per passage: it
writes an invisible space before a text that starts closer than its size to a
letter of the baseline, which would split a word whose style changes in its
middle ("gras," would read "gras ,").

A text longer than the block makes it grow downwards over an empty band (no
character, drawing nor image), otherwise every size is reduced by one factor, never
under half; a text that does not fit even then is refused (``richtext_too_long``).
After writing, inside ``fn``: the old text is gone from its bands, the new text
reads back, every other word keeps its text and rectangle, annotations, links and
form fields are unchanged, and every letter changed the pixels of its place.
"""

from __future__ import annotations

import math
import re
import statistics
import unicodedata
from dataclasses import dataclass, field

import pymupdf

from app.engine import document, fonts, overlay, pinceau, structure, textedit
from app.engine.document import DocumentError

LABEL_PARAGRAPH = "Modification du paragraphe"
LABEL_LINE = "Modification de la ligne"
LABEL_INSERT = "Ajout de texte"
MAX_TEXT = 5000
MAX_PASSAGES = 2000
MAX_LINES = 500
MIN_SIZE, MAX_SIZE = 2.0, 144.0
MIN_LINE_HEIGHT, MAX_LINE_HEIGHT = 0.5, 5.0
ALIGNS = ("gauche", "centre", "droite", "justifie")
GUTTER = 1.5  # of the median size: a gap at least this wide splits columns and segments
TITLE_RATIO = 1.2
SHORT_LINE = 80  # characters: a bold line not longer is a title
BULLETS = "•-–◦▪"
_NUMBERED = re.compile(r"^(\d{1,3}[.)]|[a-zA-Z][.)])\s")
_LIGATURES = {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl",
              "ﬅ": "st", "ﬆ": "st"}
_COLOR = re.compile(r"\A#[0-9a-fA-F]{6}\Z")  # the whole string, as overlay._COLOR (B21)
_REFUSED = {"Cc", "Cf", "Cs", "Zl", "Zp", "Co", "Cn"}
_UNDERLINE_AT = 0.12  # of the size, under the baseline
_UNDERLINE_WIDTH = 0.06
# Step 45: the line of a struck passage lies at the middle of the x-height of its font (this
# fraction of the size when the font gives no « x »), as thick as an underline; the fill of a
# highlighted passage spans the line, from this fraction of its largest size above the baseline
# to this one below, so that the fills of lines one size apart join without covering a letter
_STRIKE_AT = 0.26
_HIGHLIGHT_UP = 0.8
_HIGHLIGHT_DOWN = 0.2
# Step 45: each fill and line the editor draws for a highlight or a strike is marked content of
# this tag, its properties naming the kind (/K /fill or /line), the colour (/C) and the rectangle in
# page points (/R). A PDF of origin never carries it: the editor finds, erases and reads back its
# own drawings by this mark alone, never by their shape (B01, B04 of step 45). MuPDF keeps marked
# content through the redactions that rewrite the page.
STYLE_MARK = "EditeurPDFStyle"
_MARK_COLOR = re.compile(rb"\((#[0-9a-f]{6})\)")
# what a mark may hold, once MuPDF has rewritten it or not: one fill (``re`` then ``f``) or one line
# (``m``, ``l`` then ``S``), in its colour and width, inside ``q`` ... ``Q`` (B07 of step 45)
_MARK_STATE = {b"q", b"Q", b"cm", b"w", b"rg", b"RG", b"g", b"G", b"k", b"K", b"J", b"j", b"M", b"h"}
_MARK_PAINT = {"fill": [b"re", b"f"], "line": [b"m", b"l", b"S"]}


def _refuse(code: str, detail: str, status: int = 422, **extra) -> DocumentError:
    return DocumentError(code, detail, status=status, **extra)


# ---- text helpers -------------------------------------------------------------------

def unfold(text: str) -> str:
    """Ligatures unfolded, no-break and soft hyphen read as space and hyphen."""
    out = "".join(_LIGATURES.get(c, c) for c in text)
    return out.replace("\xa0", " ").replace(" ", " ").replace("\xad", "-")


def norm(text: str) -> str:
    return " ".join(unfold(text).split())


def _hex(value: int) -> str:
    return "#%06x" % (int(value) & 0xFFFFFF)


def _style(span: dict) -> tuple[bool, bool]:
    _key, style = fonts.family(span.get("flags", 0), fonts.strip_prefix(span.get("font", ""))[0])
    return bool(style & 1), bool(style & 2)


_STYLE_WORDS = re.compile(r"(bold|black|heavy|semibold|demibold|italic|oblique|regular|roman|normal|"
                          r"book|medium|mt|ps|gras|italique)", re.I)


def _family_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", _STYLE_WORDS.sub("", fonts.strip_prefix(name)[0].lower()))


# ---- analysis -----------------------------------------------------------------------

@dataclass
class Segment:
    dir: tuple
    chars: list  # (char dict, span dict)
    size: float
    a0: float
    a1: float
    base: float
    path: tuple = ()


@dataclass
class Line:
    dir: tuple
    path: tuple
    chars: list  # (char dict, span dict), along order
    size: float
    base: float
    a0: float
    a1: float
    c0: float  # across extent of the letter boxes
    c1: float
    kind: str = ""

    @property
    def text(self) -> str:
        return "".join(c["c"] for c, _s in self.chars)

    @property
    def bold(self) -> bool:
        letters = [s for c, s in self.chars if not c["c"].isspace()]
        return bool(letters) and all(_style(s)[0] for s in letters)

    def rect(self) -> pymupdf.Rect:
        r = pymupdf.Rect(self.chars[0][0]["bbox"])
        for c, _s in self.chars[1:]:
            r |= pymupdf.Rect(c["bbox"])
        return r


@dataclass
class Block:
    kind: str
    lines: list
    level_size: float = 0.0
    size: float = 0.0  # body size: of its first line, never of a line that holds no letter of it

    @property
    def dir(self) -> tuple:
        return self.lines[0].dir


@dataclass
class Analysis:
    page: pymupdf.Page
    blocks: list
    lines: list  # every Line, reading order
    spans: list = field(default_factory=list)  # every raw span of the page content


def _axis(d: tuple) -> bool:
    return abs(abs(d[0]) - 1) < 1e-3 or abs(abs(d[1]) - 1) < 1e-3


RULE_THIN = 2.0  # a filled rectangle not thicker is a rule
RULE_TOUCH = 1.5  # two rules not further from each other meet
RULE_BEYOND = 1.0  # a rule of a table goes this far beyond the text on both sides, an underline does not


def _merged(rules: list) -> list:
    """``rules`` (position, start, end) with those of one position that touch made one."""
    out: list = []
    for pos, lo, hi in sorted(rules, key=lambda r: (round(r[0]), r[1])):
        if out and abs(out[-1][0] - pos) <= 0.75 and lo <= out[-1][2] + RULE_TOUCH:
            out[-1] = (out[-1][0], out[-1][1], max(out[-1][2], hi))
        else:
            out.append((pos, lo, hi))
    return out


class _Rules:
    """The straight rules drawn on the page (stroked lines, edges of stroked rectangles, thin
    filled rectangles): what a drawn table is made of. Read once per analysis; a page
    without drawing costs one call of ``get_cdrawings``.

    Along the reading direction ``d``, a rule across two lines of text, wider than both on
    each side, ends a paragraph (``between``: an underline or a strike is never wider than
    its line). A rule down the page that meets such a rule is the side of a cell: it cuts
    a line of MuPDF (``wall``) and gives the segments beside it their own column
    (``lane``), whatever the gap, so the glyph of a narrow column (a tick box) is neither
    in the line of text of the next cell nor between two of its lines."""

    def __init__(self, page: pymupdf.Page):
        self.raw: list = []  # (x0, y0, x1, y1)
        self._frames: dict = {}
        for path in page.get_cdrawings():
            # stroked only: a shape filled and stroked is a patch (the paper « Corriger le scan »
            # paints under a corrected word, B16 of step 35), not the frame of a cell
            stroked = path.get("type") == "s"
            for item in path["items"]:
                if item[0] == "l" and stroked:
                    self.raw.append((*item[1], *item[2]))
                elif item[0] == "re":
                    x0, y0, x1, y1 = item[1]
                    if min(x1 - x0, y1 - y0) <= RULE_THIN:
                        if x1 - x0 >= y1 - y0:
                            self.raw.append((x0, (y0 + y1) / 2, x1, (y0 + y1) / 2))
                        else:
                            self.raw.append(((x0 + x1) / 2, y0, (x0 + x1) / 2, y1))
                    elif stroked:
                        self.raw += [(x0, y0, x1, y0), (x0, y1, x1, y1), (x0, y0, x0, y1), (x1, y0, x1, y1)]

    def _frame(self, d: tuple) -> tuple[list, list]:
        """(rules along ``d``: (across, start, end); sides of cells: (along, top, bottom,
        start, end of the rules along ``d`` they meet))."""
        if d not in self._frames:
            along, down = [], []
            if self.raw and _axis(d):
                for x0, y0, x1, y1 in self.raw:
                    a = sorted((textedit._along(d, x0, y0), textedit._along(d, x1, y1)))
                    c = sorted((textedit._across(d, x0, y0), textedit._across(d, x1, y1)))
                    if c[1] - c[0] <= 0.5 and a[1] - a[0] > RULE_THIN:
                        along.append(((c[0] + c[1]) / 2, a[0], a[1]))
                    elif a[1] - a[0] <= 0.5 and c[1] - c[0] > RULE_THIN:
                        down.append(((a[0] + a[1]) / 2, c[0], c[1]))
            along, sides = _merged(along), []
            for a, c0, c1 in _merged(down):
                met = [(lo, hi) for c, lo, hi in along
                       if c0 - RULE_TOUCH <= c <= c1 + RULE_TOUCH and lo - RULE_TOUCH <= a <= hi + RULE_TOUCH]
                if met:
                    sides.append((a, c0, c1, min(m[0] for m in met), max(m[1] for m in met)))
            self._frames[d] = (along, sides)
        return self._frames[d]

    def _sides(self, d: tuple, base: float, size: float, a0: float, a1: float):
        """Positions along of the sides of cells that stand beside a text of baseline
        ``base`` reaching from ``a0`` to ``a1``, under or over a rule that covers it."""
        for a, c0, c1, lo, hi in self._frame(d)[1]:
            if c0 <= base - 0.5 * size + 1.0 and c1 >= base - 1.0 and lo <= a0 + RULE_TOUCH and hi >= a1 - RULE_TOUCH:
                yield a

    def wall(self, d: tuple, base: float, size: float, a0: float, a1: float) -> bool:
        """Does the side of a cell stand in the gap from ``a0`` to ``a1`` of a baseline?"""
        return any(a0 <= a <= a1 for a in self._sides(d, base, size, a0, a1))

    def lane(self, s: Segment) -> tuple | None:
        """(side on the left, side on the right) of the cell of ``s``, None out of a table."""
        left = right = None
        for a in self._sides(s.dir, s.base, s.size, s.a0, s.a1):
            if a <= s.a0 + 1.0:
                left = a if left is None else max(left, a)
            elif a >= s.a1 - 1.0:
                right = a if right is None else min(right, a)
        if left is None and right is None:
            return None
        return (None if left is None else round(left, 1), None if right is None else round(right, 1))

    def between(self, a: Line, b: Line) -> bool:
        """Is a rule drawn between the line ``a`` and the line ``b`` under it, wider than both?"""
        rules = self._frame(a.dir)[0]
        if not rules:
            return False
        lo, hi = min(a.a0, b.a0) - RULE_BEYOND, max(a.a1, b.a1) + RULE_BEYOND
        return any(a.base < c < b.base - 0.5 * b.size and r0 <= lo and r1 >= hi for c, r0, r1 in rules)


def _segments(raw: dict, rules: _Rules | None = None) -> tuple[list, list]:
    segments, spans = [], []
    for block in raw["blocks"]:
        for line in block.get("lines", []):
            d = tuple(round(v, 6) for v in line["dir"])
            chars = []
            for span in line["spans"]:
                spans.append(span)
                for ch in span["chars"]:
                    chars.append((ch, span))
            if not chars:
                continue
            chars.sort(key=lambda cs: textedit._along(d, *cs[0]["origin"]))
            current = []
            for cs in chars:
                if current and not cs[0]["c"].isspace():
                    last = max(textedit._extent(d, c["bbox"])[1] for c, _s in current if not c["c"].isspace()) \
                        if any(not c["c"].isspace() for c, _s in current) else None
                    start = textedit._extent(d, cs[0]["bbox"])[0]
                    if last is not None and start > last and (
                            start - last > GUTTER * cs[1]["size"]
                            # the side of a cell of a drawn table cuts the line as a gutter does
                            or (rules is not None and rules.wall(d, textedit._across(d, *cs[0]["origin"]),
                                                                 cs[1]["size"], last, start))):
                        segments.append(current)
                        current = []
                current.append(cs)
            segments.append(current)
    out = []
    for chars in segments:
        while chars and chars[-1][0]["c"].isspace():
            chars = chars[:-1]
        while chars and chars[0][0]["c"].isspace():
            chars = chars[1:]
        if not chars:
            continue
        d = tuple(round(v, 6) for v in _dir_of(chars))
        sizes = [s["size"] for c, s in chars]
        size = statistics.mode(round(v, 1) for v in sizes)
        ext = [textedit._extent(d, c["bbox"]) for c, _s in chars]
        base = statistics.median(textedit._across(d, *c["origin"]) for c, _s in chars)
        out.append(Segment(d, chars, size, min(e[0] for e in ext), max(e[1] for e in ext), base))
    return out, spans


def _dir_of(chars: list) -> tuple:
    return chars[0][1].get("_dir", (1.0, 0.0))


def _gaps(intervals: list, minimum: float) -> list:
    """(start, end) of the gaps of at least ``minimum`` between merged ``intervals``."""
    out, end = [], None
    for lo, hi in sorted(intervals):
        if end is not None and lo - end >= minimum:
            out.append((end, lo))
        end = hi if end is None else max(end, hi)
    return out


def _rows(items: list) -> int:
    bases = sorted(s.base for s in items)
    return 1 + sum(1 for a, b in zip(bases, bases[1:]) if b - a > 0.3 * max(s.size for s in items))


def _order(items: list, gutter: float, path: tuple, out: list, depth: int = 0) -> None:
    """Reading order of the segments ``items`` by recursive cuts (see the module doc)."""
    if len(items) == 1 or depth > 200:
        for s in sorted(items, key=lambda s: (s.base, s.a0)):
            s.path = path
            out.append(s)
        return
    for lo, hi in sorted(_gaps([(s.a0, s.a1) for s in items], gutter), key=lambda g: g[0] - g[1]):
        cut = (lo + hi) / 2
        left = [s for s in items if s.a1 <= cut]
        right = [s for s in items if s.a0 >= cut]
        if _rows(left) >= 2 and _rows(right) >= 2:
            _order(left, gutter, path + ((depth, 0, round(cut, 1)),), out, depth + 1)
            _order(right, gutter, path + ((depth, 1, round(cut, 1)),), out, depth + 1)
            return
    core = [(s.base - 0.75 * s.size, s.base + 0.2 * s.size) for s in items]
    gaps = _gaps(core, 1e-6)
    if gaps:
        lo, hi = max(gaps, key=lambda g: g[1] - g[0])
        cut = (lo + hi) / 2
        _order([s for s in items if s.base < cut], gutter, path, out, depth + 1)
        _order([s for s in items if s.base >= cut], gutter, path, out, depth + 1)
        return
    for s in sorted(items, key=lambda s: (s.base, s.a0)):
        s.path = path
        out.append(s)


def _second_print(a: tuple, b: tuple, d: tuple) -> bool:
    """Is the letter ``b`` (char dict, span dict) a second print of ``a``, the fake bold
    of some programs: the same letter, font and size, on the same baseline, shifted along
    by less than a third of its advance? A real doubled letter (« ll ») starts a whole
    advance further."""
    (ca, sa), (cb, sb) = a, b
    if ca["c"] != cb["c"] or sa["font"] != sb["font"] or abs(sa["size"] - sb["size"]) > 0.05:
        return False
    size = max(sa["size"], 0.1)
    if abs(textedit._across(d, *ca["origin"]) - textedit._across(d, *cb["origin"])) > 0.05 * size:
        return False
    lo, hi = textedit._extent(d, ca["bbox"])
    shift = abs(textedit._along(d, *cb["origin"]) - textedit._along(d, *ca["origin"]))
    return shift < max(hi - lo, 0.1 * size) / 3


def _lines(segments: list) -> list:
    lines: list = []
    for s in segments:
        prev = lines[-1] if lines else None
        if prev and prev.path == s.path and prev.dir == s.dir and abs(prev.base - s.base) <= 0.3 * s.size:
            prev.chars.extend(s.chars)
            prev.a0, prev.a1 = min(prev.a0, s.a0), max(prev.a1, s.a1)
            continue
        lines.append(Line(s.dir, s.path, list(s.chars), s.size, s.base, s.a0, s.a1, 0, 0))
    for line in lines:
        d = line.dir
        line.chars.sort(key=lambda cs: textedit._along(d, *cs[0]["origin"]))
        # a text printed twice at the same place (fake bold) reads once (B47 of step 25)
        kept: list = []
        for cs in line.chars:
            if not (kept and _second_print(kept[-1], cs, d)):
                kept.append(cs)
        line.chars = kept
        sizes = [s["size"] for c, s in line.chars if not c["c"].isspace()] or [line.size]
        line.size = max(set(round(v, 1) for v in sizes), key=lambda v: (sizes.count(v), v))
        across = [textedit._across(d, x, y) for c, _s in line.chars for x in (c["bbox"][0], c["bbox"][2])
                  for y in (c["bbox"][1], c["bbox"][3])]
        line.c0, line.c1 = min(across), max(across)
    return lines


def _is_item(line: Line) -> bool:
    # a glyph of a symbol font (Wingdings box of a cerfa, U+F0A1) has a private-use code: it
    # marks an item as a bullet does, so the paragraph above it is not merged with the list
    text = unfold(line.text).lstrip()
    marker = bool(text) and (text[0] in BULLETS or unicodedata.category(text[0]) == "Co")
    return bool(text) and ((marker and (len(text) == 1 or text[1] == " "))
                           or bool(_NUMBERED.match(text)))


def _wrapped(prev: Line, ln: Line, rules: _Rules | None = None) -> bool:
    """Is ``ln``, which starts like a list item marked by a letter (« L. 100 », « M. Durand »),
    the rest of the sentence of the paragraph line ``prev`` above it: same column and left
    edge, the next baseline, and ``prev`` stops on a letter, a digit or a comma? A true item
    comes after a full stop, a colon, another item or an indented line."""
    text = unfold(ln.text).lstrip()
    above = unfold(prev.text).rstrip()
    return (text[:1].isalpha() and prev.kind == "paragraphe" and prev.path == ln.path and prev.dir == ln.dir
            and abs(prev.a0 - ln.a0) <= 0.5 and 0 < ln.base - prev.base <= 2.0 * ln.size
            and abs(prev.size - ln.size) <= 0.5 and bool(above) and (above[-1].isalnum() or above[-1] == ",")
            and not (rules is not None and rules.between(prev, ln)))


def _letter_sizes(ln: Line) -> list:
    return [round(s["size"], 1) for c, s in ln.chars if not c["c"].isspace()]


def _reach(ln: Line, size: float | None = None) -> tuple:
    """(up, down) of the letters of ``ln`` from its baseline: of those of ``size`` (the
    size of the line by default), and of all of them (a larger passage reaches further).
    The first pair is (None, None) when ``size`` is given and the line holds no letter of
    it: a word set larger, or smaller, alone on its line (B05 of step 08)."""
    own_size = ln.size if size is None else size
    letters = [(c, s) for c, s in ln.chars if not c["c"].isspace()] or ln.chars
    ext = []
    for c, s in letters:
        b = c["bbox"]
        vals = [textedit._across(ln.dir, x, y) for x in (b[0], b[2]) for y in (b[1], b[3])]
        ext.append((abs(round(s["size"], 1) - own_size) < 0.05, min(vals), max(vals)))
    main = [e for e in ext if e[0]] or (None if size is not None else ext)
    every = (ln.base - min(e[1] for e in ext), max(e[2] for e in ext) - ln.base)
    if main is None:
        return (None, None) + every
    return (ln.base - min(e[1] for e in main), max(e[2] for e in main) - ln.base) + every


def _own(r: tuple, other: tuple) -> tuple:
    """``r`` of ``_reach`` with its first pair filled for a line without a letter of the
    body size: the reach of the body letters of its neighbour ``other``, as ``_line_reach``
    writes it, never beyond the line's own letters."""
    if r[0] is not None:
        return r
    if other[0] is None:
        return (r[2], r[3], r[2], r[3])
    return (min(other[0], r[2]), min(other[1], r[3]), r[2], r[3])


def _step(a: Line, b: Line, size: float | None = None) -> float:
    """Baseline step from ``a`` to ``b`` without what larger passages add: the part of
    ``b`` above, and of ``a`` below, beyond the reach of letters of their own size, or,
    given ``size`` (the body size of the block), of the letters of that size."""
    ra, rb = _reach(a, size), _reach(b, size)
    ra, rb = _own(ra, rb), _own(rb, ra)
    a_up, a_down, a_up_all, a_down_all = ra
    b_up, b_down, b_up_all, b_down_all = rb
    return (b.base - a.base) - (b_up_all - b_up) - (a_down_all - a_down)


def _blocks(lines: list, rules: _Rules | None = None) -> list:
    sizes = [v for ln in lines for v in _letter_sizes(ln)]
    median = statistics.median(sizes) if sizes else 0
    for ln in lines:
        own = _letter_sizes(ln)
        if own:  # the size of the line: of its letters, the closest to the body size
            ln.size = min(set(own), key=lambda v: (abs(v - median), -own.count(v)))
    for i, ln in enumerate(lines):
        if ln.size >= TITLE_RATIO * median - 1e-6 or (ln.bold and len(ln.text) <= SHORT_LINE and
                                                       ln.size >= median - 0.05):
            ln.kind = "titre"
        elif _is_item(ln) and not (i and _wrapped(lines[i - 1], ln, rules)):
            ln.kind = "liste"
        else:
            ln.kind = "paragraphe"
    blocks: list = []
    for i, ln in enumerate(lines):
        cur = blocks[-1] if blocks else None
        if cur and _continues(cur, ln, lines[i + 1] if i + 1 < len(lines) else None, rules):
            cur.lines.append(ln)
        else:
            blocks.append(Block(ln.kind, [ln], size=ln.size))
    titles = [b.lines[0].size for b in blocks if b.kind == "titre"]
    top = max(titles) if titles else 0
    for b in blocks:
        if b.kind == "titre":
            b.kind = "titre1" if abs(b.lines[0].size - top) < 0.05 else "titre2"
    return blocks


def _lone(ln: Line, size: float) -> bool:
    """True when ``ln`` holds no letter within 0.5 pt of ``size``."""
    return not any(abs(v - size) <= 0.5 for v in _letter_sizes(ln))


def _continues(block: Block, ln: Line, nxt: Line | None = None, rules: _Rules | None = None) -> bool:
    """True when ``ln`` continues ``block``. Sizes are compared to the body size of the
    block, not to the line above: a line holding only a word set larger (or smaller)
    continues a paragraph when its spacing, read without what the word adds, is the step
    of the paragraph, before it and before the line after it (``nxt``), B05 of step 08.
    A rule of a table drawn between the two lines ends the block (``_Rules.between``)."""
    last = block.lines[-1]
    size = block.size
    if ln.path != last.path or ln.dir != last.dir:
        return False
    if rules is not None and rules.between(last, ln):
        return False
    lone = _lone(ln, size)
    if lone:
        if block.kind != "paragraphe" or ln.kind == "liste":
            return False
    elif abs(ln.size - size) > 0.5:
        return False
    elif ln.kind == "liste" or ln.kind == "titre" and block.kind != "titre":
        return False
    elif block.kind == "liste":
        if ln.kind != "paragraphe" or ln.a0 < block.lines[0].a0 + 0.5:
            return False
    elif ln.kind != block.kind:
        return False
    step = _step(last, ln, size)
    if not 0.8 * size <= step <= 2.0 * size:
        return False
    first = _step(block.lines[0], block.lines[1], size) if len(block.lines) >= 2 else None
    if first is not None and abs(step - first) > max(0.1 * first, 1.0):
        return False
    if lone:
        # the paragraph goes on after it at the same step, or its step is already known:
        # a heading between two paragraphs stands further from one of them
        if nxt is not None and nxt.path == ln.path and nxt.dir == ln.dir and not _lone(nxt, size):
            if abs(_step(ln, nxt, size) - step) > max(0.1 * step, 1.0):
                return False
        elif first is None:
            return False
    # the line must lie under the block, not beside it
    return ln.a0 < max(x.a1 for x in block.lines) and ln.a1 > min(x.a0 for x in block.lines)


def _analysis(page: pymupdf.Page) -> Analysis:
    raw = textedit._text(page, "rawdict")
    for block in raw["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                span["_dir"] = tuple(line["dir"])
    rules = _Rules(page)
    segments, spans = _segments(raw, rules)
    by_dir: dict = {}
    for s in segments:
        by_dir.setdefault(s.dir, []).append(s)
    ordered: list = []
    for d in sorted(by_dir, key=lambda d: (d != (1.0, 0.0), -len(by_dir[d]))):
        items = by_dir[d]
        median = statistics.median(s.size for s in items)
        # the segments of each column of a drawn table are read apart, as a column of their own
        lanes: dict = {}
        for s in items:
            lanes.setdefault(rules.lane(s), []).append(s)
        out: list = []
        if None in lanes:
            _order(lanes.pop(None), GUTTER * median, (d,), out)
        if lanes:
            ordered.extend(_with_cells(out, lanes, GUTTER * median, d))
        else:
            ordered.extend(out)
    lines = _lines(ordered)
    return Analysis(page, _blocks(lines, rules) if lines else [], lines, spans)


def _with_cells(flow: list, lanes: dict, gutter: float, d: tuple) -> list:
    """``flow`` (segments out of any table, in reading order) with the segments of each
    column of a table (``lanes``, by ``_Rules.lane``) put in, each column whole and in its
    own order, before the first segment of the flow that lies under its top."""
    cells = []
    for lane, group in lanes.items():
        out: list = []
        _order(group, gutter, (d, ("cell",) + lane), out)
        top = min(s.base for s in group)
        at = next((i for i, s in enumerate(flow) if s.base > top), len(flow))
        cells.append((at, top, -math.inf if lane[0] is None else lane[0], out))
    cells.sort(key=lambda c: c[:3])
    merged: list = []
    for i, s in enumerate(flow + [None]):
        while cells and cells[0][0] == i:
            merged.extend(cells.pop(0)[3])
        if s is not None:
            merged.append(s)
    return merged


def _span_out(page: pymupdf.Page, span: dict, text: str) -> dict:
    info = fonts.describe(page, span)
    bold, italic = _style(span)
    return {"text": text, "font": info["name"], "font_id": "page:" + info["name"],
            "partial": bool(info["partial"]), "size": round(float(span["size"]), 1),
            "bold": bold, "italic": italic, "color": _hex(span["color"])}


def _line_spans(page: pymupdf.Page, line: Line, marks: list = ()) -> list:
    """The passages of ``line``; struck and highlighted (step 45) letter by letter from the
    ``marks`` of the page (``_marks``), written in a passage only when they serve."""
    out: list = []
    prev_span, prev_end, prev_styles = None, None, None
    d = line.dir
    mine = [m for m in marks if _on_line(m[1], line)]
    for ch, span in line.chars:
        start = textedit._extent(d, ch["bbox"])[0]
        text = unfold(ch["c"])
        styles = _char_styles(ch, line, mine) if mine else (False, None)
        # a gap without a space character (words written apart) reads as a space
        if prev_end is not None and start - prev_end > 0.15 * span["size"] and not ch["c"].isspace() \
                and out and not out[-1]["text"].endswith(" "):
            out[-1]["text"] += " "
        if out and prev_span is not None and _same_style(prev_span, span) and styles == prev_styles:
            out[-1]["text"] += text
        else:
            out.append(_span_out(page, span, text))
            if styles[0]:
                out[-1]["strike"] = True
            if styles[1]:
                out[-1]["highlight"] = styles[1]
        prev_span, prev_styles = span, styles
        prev_end = textedit._extent(d, ch["bbox"])[1]
    for s in out:
        s["text"] = re.sub(r"\s+", " ", s["text"])
    return [s for s in out if s["text"]]


def _same_style(a: dict, b: dict) -> bool:
    return (a["font"] == b["font"] and abs(a["size"] - b["size"]) < 0.05 and a["color"] == b["color"]
            and a.get("flags", 0) == b.get("flags", 0))


def _join(spans: list) -> list:
    out: list = []
    for s in spans:
        if out and all(out[-1][k] == s[k] for k in ("font", "size", "bold", "italic", "color")) \
                and all(out[-1].get(k) == s.get(k) for k in ("strike", "highlight")):
            out[-1]["text"] += s["text"]
        else:
            out.append(dict(s))
    return out


def _alignment(lines: list) -> str:
    if len(lines) < 2:
        return "gauche"
    lefts = [ln.a0 for ln in lines]
    rights = [ln.a1 for ln in lines]
    lo, hi = min(lefts), max(rights)
    same_left = all(abs(v - lo) <= 1.0 for v in lefts)
    full = all(abs(v - hi) <= 1.0 for v in rights[:-1])
    # two lines cannot tell a justified block from a left aligned one: left is kept
    if same_left and full and rights[-1] < hi - 1.0 and len(lines) >= 3:
        return "justifie"
    if same_left:
        return "gauche"
    if all(abs(v - hi) <= 1.0 for v in rights):
        return "droite"
    mid = [(a + b) / 2 for a, b in zip(lefts, rights)]
    if max(mid) - min(mid) <= 2.0:
        return "centre"
    return "gauche"


def _line_height(lines: list, size: float | None = None) -> float | None:
    """Mean baseline step over ``size`` (the body size of the block; of its first line by default)."""
    if len(lines) < 2:
        return None
    size = size or lines[0].size
    steps = [_step(a, b, size) for a, b in zip(lines, lines[1:])]
    return round(statistics.mean(steps) / size, 2)


def _rect_of(lines: list) -> pymupdf.Rect:
    r = lines[0].rect()
    for ln in lines[1:]:
        r |= ln.rect()
    return r


def _readable(lines: list) -> bool:
    return all(textedit._readable(c["c"]) for ln in lines for c, _s in ln.chars)


def _scan_test(page: pymupdf.Page):
    """``is_scan(lines)``: does a letter of these lines lie on an image without ink of its own?

    The rule of the word tool (``ocr.scan_word``, B40 of step 25): a text layer drawn invisible over a scan, or
    covered by an image drawn after it, belongs to the scan. Visible text over an image (a banner, a framed box or a
    background picture of a PDF written by Word) has its own ink and is edited like any text; ``textedit.erase``
    keeps the images under it. Before the fix of 2026-11-25, any letter on an image made a scan block."""
    from app.engine import ocr  # the OCR module, not the OCR itself: nothing heavy is loaded here
    images = [ocr.rect32(i["bbox"]) for i in page.get_image_info()]
    if not images:
        return lambda lines: False
    inkless = ocr._inkless(page)
    # step 39: a letter is judged once per page analysis, however many lines and blocks ask
    judged: dict = {}

    def left(c) -> bool:
        b = c["bbox"]
        key = (c["origin"], c["c"], b[0], b[1], b[2], b[3])
        hit = judged.get(key)
        if hit is None:
            centre = ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
            x, y = ocr.f32(centre[0]), ocr.f32(centre[1])
            hit = judged[key] = any(ocr.inside(x, y, im) for im in images) and inkless(c, centre)
        return hit

    def is_scan(lines: list) -> bool:
        return any(left(c) for ln in lines for c, _s in ln.chars)

    def parts(lines: list) -> tuple:
        """(letters without ink of their own on an image, letters with their own ink) of ``lines``,
        spaces left out (step 35: a page made editable keeps in its image the words it could not read
        surely, invisible over it, among the words written as text)."""
        kept = own = 0
        for ln in lines:
            for c, _s in ln.chars:
                if c["c"].isspace():
                    continue
                if left(c):
                    kept += 1
                else:
                    own += 1
        return kept, own
    is_scan.parts = parts
    return is_scan


def _pure_scan(is_scan, lines: list) -> bool:
    """A block (or line) of a scan: letters without ink of their own, none with its own ink."""
    if not is_scan(lines):
        return False
    parts = getattr(is_scan, "parts", None)
    return parts is None or parts(lines)[1] == 0


def _cell_room(page: pymupdf.Page, block: Block, obstacles: dict) -> dict | None:
    """Displayed rectangle an edit of ``block`` may fill, per alignment, for a block of
    one line in a cell of a drawn table (``_cell_span``, as ``edit`` reads it); None for
    any other block. ``obstacles`` keeps those of the page from one block to the next."""
    line = block.lines[0]
    if len(block.lines) != 1 or _lane(line) is None:
        return None
    d = line.dir
    if d not in obstacles:
        obstacles[d] = _obstacles(page, d, set())
    space, out = textedit.page_space(page), {}
    for align in ("gauche", "centre", "droite"):
        a0, width = _cell_span(page, line, align, line.a0, line.a1 - line.a0, obstacles[d])
        r = pymupdf.Rect(_point(d, a0, line.c0), _point(d, a0 + width, line.c1))
        r.normalize()
        out[align] = list(space.shown(r))
    return out


def _describe_block(page: pymupdf.Page, index: int, block: Block, is_scan, marks: list = (),
                    obstacles: dict | None = None) -> dict:
    room = _cell_room(page, block, obstacles) if obstacles is not None else None
    space = textedit.page_space(page)
    out_lines = []
    spans: list = []
    for i, ln in enumerate(block.lines):
        ls = _line_spans(page, ln, marks)
        r = ln.rect()
        out_lines.append({"rect": list(r), "display_rect": list(space.shown(r)),
                          "text": norm("".join(s["text"] for s in ls)), "spans": ls,
                          "baseline": round(ln.base, 2), "scan": _pure_scan(is_scan, [ln]),
                          "kept_in_image": is_scan([ln]) and not _pure_scan(is_scan, [ln])})
        if i and spans:
            spans.append({**spans[-1], "text": " "})
        spans.extend(ls)
    spans = _join(spans)
    rect = _rect_of(block.lines)
    lh = _line_height(block.lines, block.size)
    return {
        # the width an edit may fill, wider than the text: only for a cell of one line
        **({"room": room} if room else {}),
        "index": index, "type": block.kind, "rect": list(rect), "display_rect": list(space.shown(rect)),
        "text": norm(" ".join(x["text"] for x in out_lines)), "lines": out_lines, "spans": spans,
        "align": _alignment(block.lines), "line_height": lh, "dir": list(block.dir),
        "column": repr(block.lines[0].path), "editable": _readable(block.lines),
        # step 35: a block of a scan proposes « Rendre le texte modifiable »; a block of a page made
        # editable that keeps words in its image is edited, those words erased from the image
        "scan": _pure_scan(is_scan, block.lines),
        "kept_in_image": is_scan(block.lines) and not _pure_scan(is_scan, block.lines),
    }


def _page_fonts(page: pymupdf.Page, analysis: Analysis) -> list:
    out, seen = [], set()
    for span in analysis.spans:
        if not span.get("chars") or all(c["c"].isspace() for c in span["chars"]):
            continue
        name = fonts.describe(page, span)["name"]
        if name in seen or not name:
            continue
        seen.add(name)
        bold, italic = _style(span)
        out.append({"id": "page:" + name, "name": name, "family": fonts.family(span.get("flags", 0), name)[0],
                    "bold": bold, "italic": italic})
    return out


def analyze(page_no) -> dict:
    """Blocks of the page in reading order, its fonts, and the revision they were read at.

    Every string is made readable (U+FFFD for half a UTF-16 character that a ToUnicode
    table gives, which no JSON reply can encode: B54 of step 23); such a block is not
    ``editable``."""
    with document.locked() as doc:
        _check_page(doc, page_no)
        page = doc[page_no]
        analysis = _analysis(page)
        is_scan = _scan_test(page)
        marks = _marks(page)  # step 45
        obstacles: dict = {}
        return structure._readable({
            "page": page_no, "revision": document.info()["revision"],
            "blocks": [_describe_block(page, i, b, is_scan, marks, obstacles)
                       for i, b in enumerate(analysis.blocks)],
            "fonts": _page_fonts(page, analysis),
            "pending_redaction": any(True for _a in page.annots(types=[pymupdf.PDF_ANNOT_REDACT])),
        })


# ---- input checks ---------------------------------------------------------------------

def _check_page(doc: pymupdf.Document, page_no) -> int:
    if isinstance(page_no, bool) or not isinstance(page_no, int) or not 0 <= page_no < doc.page_count:
        raise _refuse("richtext_bad_request", f"no page {page_no!r}")
    return page_no


def _number(value, what: str, low: float, high: float, code: str = "richtext_bad_request") -> float:
    try:
        number = float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None
    except OverflowError:
        number = None
    if number is None or not math.isfinite(number):
        raise _refuse("richtext_bad_request", f"{what} must be a finite number")
    if not low <= number <= high:
        raise _refuse(code, f"{what} must be within {low} and {high}")
    return number


def _check_text(text) -> str:
    if not isinstance(text, str):
        raise _refuse("richtext_bad_request", "text must be a string")
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
    for c in text:
        if c != "\n" and unicodedata.category(c) in _REFUSED:
            raise _refuse("richtext_control_char", f"refused character U+{ord(c):04X}")
    if textedit.right_to_left(text):
        raise _refuse("richtext_right_to_left", "a right-to-left text cannot be written")
    return text


def _check_bool(value, what: str) -> bool:
    if value is None:
        return False
    if not isinstance(value, bool):
        raise _refuse("richtext_bad_request", f"{what} must be true or false")
    return value


def check_highlight(value) -> str | None:
    """The colour of a highlight (step 45): absent or null for none, else ``#rrggbb``."""
    if value is None:
        return None
    if not isinstance(value, str) or not _COLOR.match(value):
        raise _refuse("richtext_bad_highlight", f"highlight must be null or #rrggbb: {value!r}")
    return value.lower()


def _check_color(value) -> str:
    if not isinstance(value, str) or not _COLOR.match(value):
        raise _refuse("richtext_bad_color", f"color must be #rrggbb: {value!r}")
    return value.lower()


def _check_font(value, analysis: Analysis) -> str:
    if not isinstance(value, str) or len(value) > 300:
        raise _refuse("richtext_unknown_font", "font must be a known font id")
    if value.startswith("page:"):
        # a font copied on another page of the document by the format painter (step 24)
        if _page_span(analysis, value[5:]) is None and not pinceau.known(
                analysis.page.parent, value[5:], analysis.page.number):
            raise _refuse("richtext_unknown_font", f"no font {value!r} in this document")
        return value
    try:
        overlay.font_by_id(value)
    except DocumentError:
        raise _refuse("richtext_unknown_font", f"unknown font {value!r}") from None
    return value


def check_passages(passages, analysis: Analysis) -> list:
    if not isinstance(passages, list) or not 1 <= len(passages) <= MAX_PASSAGES:
        raise _refuse("richtext_bad_request", f"passages must be a list of 1 to {MAX_PASSAGES} objects")
    out, total = [], 0
    for p in passages:
        if not isinstance(p, dict):
            raise _refuse("richtext_bad_request", "a passage is an object")
        text = _check_text(p.get("text"))
        total += len(text)
        if total > MAX_TEXT:
            raise _refuse("richtext_text_too_long", f"text longer than {MAX_TEXT} characters",
                          max_length=MAX_TEXT)
        out.append({
            "text": text, "font": _check_font(p.get("font"), analysis),
            "size": _number(p.get("size"), "size", MIN_SIZE, MAX_SIZE, "richtext_size_out_of_range"),
            "bold": _check_bool(p.get("bold"), "bold"), "italic": _check_bool(p.get("italic"), "italic"),
            "underline": _check_bool(p.get("underline"), "underline"), "color": _check_color(p.get("color")),
            "strike": _check_bool(p.get("strike"), "strike"), "highlight": check_highlight(p.get("highlight")),
        })
    if not "".join(p["text"] for p in out).strip():
        raise _refuse("richtext_empty_text", "the new text is empty")
    return out


def _check_align(value) -> str:
    if value is None:
        return "gauche"
    if not isinstance(value, str) or value not in ALIGNS:
        raise _refuse("richtext_bad_request", f"align must be one of {ALIGNS}")
    return value


def _check_line_height(value) -> float | None:
    if value is None:
        return None
    return _number(value, "line_height", MIN_LINE_HEIGHT, MAX_LINE_HEIGHT, "richtext_bad_line_height")


def _check_rects(value) -> list:
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_LINES:
        raise _refuse("richtext_bad_request", f"lines must be a list of 1 to {MAX_LINES} rectangles")
    out = []
    for r in value:
        if not isinstance(r, list) or len(r) != 4:
            raise _refuse("richtext_bad_request", "a line is [x0, y0, x1, y1]")
        out.append(pymupdf.Rect(*(_number(v, "coordinate", -1e6, 1e6) for v in r)))
    return out


# ---- fonts of the passages ----------------------------------------------------------

def _page_span(analysis: Analysis, name: str, bold=None, italic=None):
    for span in analysis.spans:
        if fonts.strip_prefix(span.get("font", ""))[0] != name:
            continue
        if bold is None or _style(span) == (bold, italic):
            return span
    return None


def _family_span(analysis: Analysis, name: str, bold: bool, italic: bool):
    family = _family_name(name)
    for span in analysis.spans:
        if _family_name(span.get("font", "")) == family and _style(span) == (bold, italic):
            return span
    return None


def _name_style(name: str) -> tuple[bool, bool]:
    low = name.lower()
    return (any(w in low for w in ("bold", "black", "heavy", "semibold", "demibold")),
            any(w in low for w in ("italic", "oblique")))


def _choose(page: pymupdf.Page, letters: str, span: dict) -> fonts.FontPlan:
    """``fonts.choose``, and when it finds no font object for the span (its name in
    the content, the PostScript name of the file, differs from the BaseFont of the
    object, as ``insert_font`` writes it), the object of the page of the same family
    and style, so that the original font is kept."""
    plan = fonts.choose(page, letters, span)
    if not plan.substituted or fonts.describe(page, span)["entry"] is not None:
        return plan
    name = fonts.strip_prefix(span.get("font", ""))[0]
    family, style = _family_name(name), _style(span)
    for entry in page.get_fonts(full=True):
        base = fonts.strip_prefix(entry[3])[0]
        if entry[1] == "n/a" or _family_name(base) != family or _name_style(base) != style:
            continue
        found = fonts._resource_plan(page.parent, entry, letters, name)
        if found is None:
            try:
                buffer = page.parent.extract_font(entry[0])[3]
            except Exception:
                buffer = b""
            found = fonts._buffer_plan(buffer, letters, name, name, False) if buffer else None
        if found is not None:
            return found
    return plan


_BASE14_STYLES = {code: codes for _k, (_n, _f, codes) in fonts.FAMILIES.items() for code in codes}


def _plan(page: pymupdf.Page, analysis: Analysis, font_id: str, bold: bool, italic: bool,
          text: str) -> fonts.FontPlan:
    """The font plan that writes ``text`` (letters and a space) in ``font_id`` and that variant."""
    letters = "".join(sorted(set(c for c in text if not c.isspace()))) + " "
    style = (1 if bold else 0) + (2 if italic else 0)
    flags = (fonts.FLAG_BOLD if bold else 0) | (fonts.FLAG_ITALIC if italic else 0)
    try:
        if font_id.startswith("page:"):
            name = font_id[5:]
            span = _page_span(analysis, name)
            if span is None:  # a font of another page of the document (step 24)
                return pinceau.plan(page, name, bold, italic, letters)
            if _style(span) == (bold, italic):
                return _choose(page, letters, span)
            other = _family_span(analysis, name, bold, italic)
            if other is not None:
                return _choose(page, letters, other)
            hints = span.get("flags", 0) & (fonts.FLAG_SERIF | fonts.FLAG_MONO)
            return fonts.replacement(letters, hints | flags, name)
        chosen = overlay.font_by_id(font_id)
        if chosen["standard"]:
            code = _BASE14_STYLES[chosen["id"]][style]
            plan = fonts._base14_plan(code, letters, fonts._BASE14_NAMES[code].title(), chosen["name"], False)
            if plan is not None:
                return plan
            return fonts.replacement(letters, flags, chosen["family"])
        for f in overlay.list_fonts():
            if (not f["standard"] and f["family"] == chosen["family"] and f["bold"] == bold
                    and f["italic"] == italic):
                with open(f["file"], "rb") as fh:
                    plan = fonts._buffer_plan(fh.read(), letters, f["name"], chosen["name"], False)
                if plan is not None:
                    return plan
                break
        return fonts.replacement(letters, flags, chosen["family"])
    except DocumentError as exc:
        if exc.code == "textedit_glyph_missing":
            raise _refuse("richtext_glyph_missing", exc.detail) from None
        raise


def _plans(page: pymupdf.Page, analysis: Analysis, passages: list) -> list:
    """The plan of each passage, each plan built once.

    The plan of a font and variant for the letters of all its passages serves every
    one of them when it keeps the font asked (not ``substituted``): each passage alone
    would get that font too. Otherwise each passage gets its own plan, as before, one
    per font, variant and set of letters. A thousand passages of one font then build
    one plan instead of a thousand (B34 of step 23).
    """
    groups: dict = {}
    for p in passages:
        groups.setdefault((p["font"], p["bold"], p["italic"]), []).append(p["text"])
    whole = {}
    for key, texts in groups.items():
        try:
            plan = _plan(page, analysis, *key, "".join(texts))
        except DocumentError:
            plan = None
        whole[key] = plan if plan is not None and not plan.substituted else None
    built: dict = {}
    out = []
    for p in passages:
        key = (p["font"], p["bold"], p["italic"])
        if whole[key] is not None:
            out.append(whole[key])
            continue
        own = key + (frozenset(c for c in p["text"] if not c.isspace()),)
        if own not in built:
            built[own] = _plan(page, analysis, *key, p["text"])
        out.append(built[own])
    return out


# ---- layout ---------------------------------------------------------------------------

@dataclass
class Piece:
    text: str
    passage: int
    plan: fonts.FontPlan
    size: float
    color: str
    underline: bool
    strike: bool = False  # step 45
    highlight: str | None = None  # step 45: the colour of its fill, None for none
    space: str = ""  # codes of the space glyph written after this piece (``_gap``)
    space_size: float = 0.0  # size the space glyph is written at (``_gap``)
    gap_highlight: str | None = None  # step 45: the highlight of the space that follows, None for none
    gap_strike: tuple | None = None  # step 65: (passage, plan, size, colour) of a struck space that follows


@dataclass
class Word:
    pieces: list
    space_after: float = 0.0  # width of the space that follows (0 at a break)

    def width(self) -> float:
        return sum(p.plan.width(p.text, p.size) for p in self.pieces)


def _space(plan: fonts.FontPlan, size: float) -> float:
    try:
        return plan.width(" ", size)
    except (KeyError, Exception):
        return 0.25 * size


# a reader that guesses a space from a gap (MuPDF) sees one past 0.15 times the size of
# the next letter; a gap meant as a space stays above that with a margin
SEEN_GAP = 0.2


def _gap(before: Piece, after: Piece, carrier: tuple) -> tuple[str, float, float]:
    """The one decision of the space between two words: (glyph codes, gap width, glyph size).

    ``before`` is the last piece of the first word, ``after`` the first piece of the next,
    ``carrier`` the (plan, size) of the passage that holds the space. The gap is the space
    of the carrier as the zone shows it (a space of a normal passage after a larger word
    stays normal, B40), never under what a reader that guesses a space from a gap (MuPDF)
    measures against the first letter of ``after`` (B31, B34, B37). The space glyph is
    written after ``before``, in its font, when that font has one that leaves no ink and
    reads U+0020 (``_space_code``), else none is; its size makes its advance the gap, so
    that the glyph and the gap never disagree."""
    width = max(_space(carrier[0], carrier[1]), SEEN_GAP * after.size)
    code = _space_code(before.plan) or ""
    unit = _space(before.plan, 1.0) if code else 0.0
    return code, width, (width / unit if unit > 0 else before.size)


def _words(passages: list, plans: list, factor: float) -> list:
    """Paragraphs (split at a hard break) of words, each word a list of styled pieces,
    each space between two words as ``_gap`` decides it."""
    paragraphs: list = [[]]
    word: Word | None = None
    before: Word | None = None  # the word whose space waits for the next word
    carrier = None  # (plan, size) of the passage that holds that space
    carrier_highlight = None  # and its highlight (step 45)
    carrier_strike = None  # and its strike (step 65)
    for i, p in enumerate(passages):
        size = round(p["size"] * factor, 2)
        for c in p["text"].replace("\xa0", " "):
            if c == "\n" or c.isspace():
                if word is not None:
                    before, word, carrier = word, None, (plans[i], size)
                    carrier_highlight = p.get("highlight")
                    carrier_strike = (i, plans[i], size, p["color"]) if p.get("strike") else None
                if c == "\n":
                    paragraphs.append([])
                    before = None
                continue
            if word is None:
                word = Word([])
                paragraphs[-1].append(word)
            last = word.pieces[-1] if word.pieces else None
            if last is not None and last.passage == i:
                last.text += c
                continue
            piece = Piece(c, i, plans[i], size, p["color"], p["underline"], p.get("strike", False),
                          p.get("highlight"))
            word.pieces.append(piece)
            if before is not None:
                end = before.pieces[-1]
                end.space, before.space_after, end.space_size = _gap(end, piece, carrier)
                end.gap_highlight = carrier_highlight
                end.gap_strike = carrier_strike
                before = None
    return paragraphs


def _break(paragraphs: list, width: float) -> list:
    """Lines of words: [(words, last of its paragraph)]."""
    lines = []
    for words in paragraphs:
        current, used = [], 0.0
        for w in words:
            ww = w.width()
            need = ww if not current else used + current[-1].space_after + ww
            if current and need > width + 0.05:
                lines.append((current, False))
                current, used = [w], ww
            else:
                current.append(w)
                used = need
        lines.append((current, True))
    return lines


@dataclass
class Layout:
    lines: list  # [(words, last, base, sizes max)]
    factor: float
    bottom: float
    fits_width: bool
    top: float = 0.0


def _layout(passages, plans, factor, width, top, asc, desc, line_height, first_base=None) -> Layout:
    """Lines of the text from ``top`` (or with the first baseline at ``first_base``).

    The step between baselines is ``line_height`` times the body size (the size of
    most letters), plus what a larger passage adds above the line and, below, to the
    line before: a line never reaches into its neighbour, and ``_step`` reads the same
    spacing back."""
    lines = _break(_words(passages, plans, factor), width)
    letters = [p.size for ws, _l in lines for w in ws for p in w.pieces for _c in p.text]
    body = max(set(letters), key=lambda v: (letters.count(v), v)) if letters \
        else round(passages[0]["size"] * factor, 2)
    out, base, fits = [], None, True
    prev = None  # (up, down, up of all, down of all) of the line before
    # reach of the body letters of the whole text: that of a line that holds none (a word
    # set larger alone on its line), as ``_step`` reads it from the neighbouring line
    every = [p for ws, _l in lines for w in ws for p in w.pieces]
    body_reach = _line_reach([p for p in every if abs(round(p.size, 1) - round(body, 1)) < 0.05],
                             body, asc, desc)
    for words, last in lines:
        pieces = [p for w in words for p in w.pieces]
        sizes = [p.size for p in pieces] or [body]
        size = max(sizes)
        reach = _line_reach(pieces, body, asc, desc)
        if pieces and not any(abs(round(p.size, 1) - round(body, 1)) < 0.05 for p in pieces):
            reach = (min(body_reach[0], reach[2]), min(body_reach[1], reach[3]), reach[2], reach[3])
        if base is None:
            base = top + reach[2] if first_base is None else first_base
            top = base - reach[2]
        else:
            base += line_height * body + (reach[2] - reach[0]) + (prev[3] - prev[1])
        used = sum(w.width() for w in words) + sum(w.space_after for w in words[:-1])
        if used > width + 0.05:
            fits = False
        out.append((words, last, base, size))
        prev = reach
    bottom = base + prev[3]
    return Layout(out, factor, bottom, fits, top)


def _line_reach(pieces: list, body: float, asc: float, desc: float) -> tuple:
    """(up, down) from the baseline of the pieces of a line of the body size, then of all
    of them, each in the ascender and descender of its own font (``asc`` and ``desc``, of
    the text being replaced, for a font of the page without metrics): the reach that
    ``_reach`` reads back, so that ``_step`` finds the line height again whatever the font
    of a larger passage (B15, B38)."""
    ext = []
    for p in pieces:
        font = p.plan.font if p.plan.kind != "resource" else None
        up = font.ascender if font is not None else asc
        down = -font.descender if font is not None else desc
        ext.append((abs(round(p.size, 1) - round(body, 1)) < 0.05, up * p.size, down * p.size))
    if not ext:
        ext = [(True, asc * body, desc * body)]
    own = [e for e in ext if e[0]] or ext
    return (max(e[1] for e in own), max(e[2] for e in own), max(e[1] for e in ext), max(e[2] for e in ext))


def _obstacles(page: pymupdf.Page, d: tuple, skip: set) -> list:
    """(a0, a1, c0, c1) of every letter not in ``skip`` (ids of char dicts), drawing and image."""
    out = []
    for block in textedit._text(page, "rawdict")["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                for ch in span["chars"]:
                    if ch["c"].isspace() or id(ch) in skip:
                        continue
                    out.append(_frame(d, ch["bbox"]))
    for item in page.get_drawings():
        out.append(_frame(d, item["rect"]))
    for info in page.get_image_info():
        out.append(_frame(d, info["bbox"]))
    return out


def _frame(d: tuple, bbox) -> tuple:
    a = textedit._extent(d, bbox)
    n = (-d[1], d[0])
    cs = [n[0] * x + n[1] * y for x in (bbox[0], bbox[2]) for y in (bbox[1], bbox[3])]
    return a[0], a[1], min(cs), max(cs)


def _room_below(page: pymupdf.Page, d: tuple, a0: float, a1: float, bottom: float, obstacles: list,
                margin: float = 1.0) -> float:
    """How far down (across) the block may grow from ``bottom`` without coming closer
    than ``margin`` to anything."""
    space = textedit.page_space(page).rect
    edge = max(-d[1] * x + d[0] * y for x in (space.x0, space.x1) for y in (space.y0, space.y1)) - 2.0
    limit = edge
    for o0, o1, c0, c1 in obstacles:
        if o1 > a0 + 0.01 and o0 < a1 - 0.01 and c1 > bottom + 0.5:
            limit = min(limit, max(c0, bottom) - margin)
    return max(limit, bottom)


def _room_above(page: pymupdf.Page, d: tuple, a0: float, a1: float, top: float, obstacles: list) -> float:
    """How far up (across) a line may reach from ``top`` without touching anything."""
    space = textedit.page_space(page).rect
    edge = min(-d[1] * x + d[0] * y for x in (space.x0, space.x1) for y in (space.y0, space.y1)) + 2.0
    limit = edge
    for o0, o1, c0, c1 in obstacles:
        if o1 > a0 + 0.01 and o0 < a1 - 0.01 and c0 < top - 0.5:
            limit = max(limit, min(c1, top) + 1.0)
    return min(limit, top)


CELL_MARGIN = 2.0  # kept from the side of a cell when the text gives no gap of its own
CELL_MARGIN_MIN = 1.0


def _lane(line: Line) -> tuple | None:
    """(side on the left, side on the right) of the cell of ``line``, None out of a table."""
    return next((p[1:] for p in line.path if len(p) == 3 and p[0] == "cell"), None)


def _cell_span(page: pymupdf.Page, line: Line, align: str, a0: float, width: float,
               obstacles: list | None = None) -> tuple:
    """(start along, width) a text of one line may fill in its cell of a drawn table.

    One line does not tell where its text would wrap: the width of the old text is no
    limit, the side of the cell is (``_Rules.lane``, kept in the path of the line), and
    before it anything else drawn or written beside the line. The text grows away from
    its aligned side, as far as the gap it keeps on that side (a centred text: on both
    sides around its middle, ``CELL_MARGIN`` from the nearest limit). It never shrinks:
    out of a table, or without a limit on the side it grows to, the span is unchanged.
    ``obstacles``: those of the whole page when the caller has them (``_cell_room``)."""
    lane = _lane(line)
    if lane is None:
        return a0, width
    lo, hi = lane
    a1 = a0 + width
    # what stands beside the line before the side of the cell is kept two gutters away:
    # nearer, the analysis would read it and the text as one line
    keep = 2 * GUTTER * line.size
    near_lo, near_hi = -math.inf, math.inf
    own = {_frame(line.dir, c["bbox"]) for c, _s in line.chars}  # the letters of the line itself
    for o0, o1, c0, c1 in (_obstacles(page, line.dir, set()) if obstacles is None else obstacles):
        if (o0, o1, c0, c1) in own:
            continue
        if c1 <= line.c0 + 0.5 or c0 >= line.c1 - 0.5:
            continue
        if o0 >= a1 - 0.5 and (hi is None or o0 < hi - CELL_MARGIN):
            near_hi = min(near_hi, o0 - keep)
        elif o1 <= a0 + 0.5 and (lo is None or o1 > lo + CELL_MARGIN):
            near_lo = max(near_lo, o1 + keep)
    if align == "centre":
        if lo is None or hi is None:
            return a0, width
        mid = (a0 + a1) / 2
        half = min(mid - lo - CELL_MARGIN, hi - CELL_MARGIN - mid, mid - near_lo, near_hi - mid)
        half = max(width / 2, half)
        return mid - half, 2 * half
    if align == "droite":
        if lo is None:
            return a0, width
        margin = max(CELL_MARGIN_MIN, hi - a1) if hi is not None else CELL_MARGIN
        start = min(a0, max(lo + margin, near_lo))
        return start, a1 - start
    if hi is None:
        return a0, width
    margin = max(CELL_MARGIN_MIN, a0 - lo) if lo is not None else CELL_MARGIN
    return a0, max(a1, min(hi - margin, near_hi)) - a0


def _fit(passages, plans, width, top, asc, desc, line_height, bottom, room, first_base=None,
         ceiling=None) -> Layout:
    """The layout at the largest factor (1 down to 0.5) that fits in width, above
    ``max(bottom, room)`` and, with ``first_base`` (line mode), below ``ceiling``."""
    for step in range(100, 49, -1):
        layout = _layout(passages, plans, step / 100, width, top, asc, desc, line_height, first_base)
        if ceiling is not None and layout.top < ceiling - 0.01:
            continue
        if layout.fits_width and layout.bottom <= max(bottom, room) + 0.01:
            return layout
    raise _refuse("richtext_too_long", "the text does not fit even at half its size", min_factor=0.5)


def _placed(layout: Layout, a0: float, width: float, align: str) -> list:
    """[(base, [(along, Piece)])] of every line of ``layout``."""
    out = []
    for words, last, base, _size in layout.lines:
        widths = [w.width() for w in words]
        used = sum(widths) + sum(w.space_after for w in words[:-1])
        gaps = [w.space_after for w in words[:-1]]
        start = a0
        if align == "centre":
            start = a0 + (width - used) / 2
        elif align == "droite":
            start = a0 + width - used
        elif align == "justifie" and not last and len(words) > 1:
            extra = (width - sum(widths)) / (len(words) - 1)
            gaps = [extra] * (len(words) - 1)
        runs, x = [], start
        for i, w in enumerate(words):
            for p in w.pieces:
                runs.append((x, p))
                x += p.plan.width(p.text, p.size)
            if i < len(gaps):
                x += gaps[i]
        out.append((base, runs))
    return out


# ---- writing ----------------------------------------------------------------------------

def _point(d: tuple, a: float, c: float) -> tuple:
    return (a * d[0] - c * d[1], a * d[1] + c * d[0])


def _space_code(plan: fonts.FontPlan) -> str | None:
    """The code of the space glyph of ``plan`` that ``_settle_spaces`` kept, else None."""
    return getattr(plan, "space_code", None)


def _blank_space(plan: fonts.FontPlan, source: pymupdf.Document) -> str | None:
    """The code of a space glyph of ``plan`` that leaves no ink and reads U+0020, else None.

    A malformed ToUnicode may name a visible glyph (a bullet) a space, and a font may read
    its space glyph U+00A0, to which MuPDF adds its own space in a wide gap: only a glyph
    drawn by MuPDF as nothing and read back as U+0020 is written (B34, B33)."""
    try:
        if plan.kind == "buffer" and not plan.font.has_glyph(32):
            return None
        code = plan.encode(" ")
    except (KeyError, UnicodeEncodeError):
        return None
    size = 20.0
    probe = pymupdf.open()
    try:
        page = probe.new_page(width=4 * size, height=3 * size)
        if plan.kind == "resource":
            copied = fonts.mupdf.pdf_graft_object(pymupdf._as_pdf_document(probe),
                                                  fonts.mupdf.pdf_new_indirect(
                                                      pymupdf._as_pdf_document(source), plan.xref, 0))
            fonts._add_font_resource(page, plan.resource, fonts.mupdf.pdf_to_num(copied))
            resource = plan.resource
        else:
            resource = fonts.install(page, plan)
        xref = probe.get_new_xref()
        probe.update_object(xref, "<<>>")
        probe.update_stream(xref, f"BT /{resource} {size} Tf 1 0 0 1 {size} {size} Tm <{code}> Tj ET".encode())
        probe.xref_set_key(page.xref, "Contents", f"{xref} 0 R")
        drawn = [ch for span in page.get_texttrace() for ch in span["chars"]]
        if [ch[0] for ch in drawn] != [32]:
            return None
        pix = page.get_pixmap(colorspace=pymupdf.csGRAY, alpha=False)
        return code if min(pix.samples) == 255 else None
    except Exception:  # a font MuPDF cannot draw writes no space glyph
        return None
    finally:
        probe.close()


def _settle_spaces(plans: list, source: pymupdf.Document) -> None:
    """Probe once the space glyph of each plan (``_blank_space``) before the layout."""
    for plan in plans:
        if "space_code" not in vars(plan):
            plan.space_code = _blank_space(plan, source)


def _write_line(page: pymupdf.Page, d: tuple, base: float, runs: list, resources: dict) -> None:
    """Write the pieces ``runs`` [(along, Piece)] of one line in one text object.

    A piece that ends a word followed by another on the line ends with the space glyph
    ``_gap`` decided for it, if any; the last word of a line writes none."""
    if not runs:
        return
    if not page.is_wrapped:
        page.wrap_contents()
    doc = page.parent
    to_pdf = ~textedit.page_space(page).to_page
    u = pymupdf.Point(d) * to_pdf - pymupdf.Point(0, 0) * to_pdf
    length = math.hypot(u.x, u.y) or 1.0
    ux, uy = u.x / length, u.y / length
    ops = ["q BT 0 Tr 0 Tc 0 Tw 100 Tz 0 Ts"]
    for i, (along, piece) in enumerate(runs):
        key = id(piece.plan)
        if key not in resources:
            plan = piece.plan
            if plan.kind == "resource" and plan.resource not in {f[4] for f in page.get_fonts(full=True)}:
                # the erase dropped from the resources a font no other text of the page used
                fonts._add_font_resource(page, plan.resource, plan.xref)
            resources[key] = fonts.install(page, plan)
        o = pymupdf.Point(_point(d, along, base)) * to_pdf
        r, g, b = textedit._rgb(piece.color)
        codes = piece.plan.encode(piece.text)
        op = (f"{r:.5f} {g:.5f} {b:.5f} rg {ux:.6f} {uy:.6f} {-uy:.6f} {ux:.6f} {o.x:.4f} {o.y:.4f} Tm "
              f"/{resources[key]} {piece.size:.4f} Tf <{codes}> Tj")
        if i + 1 < len(runs) and piece.space:
            # the next piece has its own Tm: the space glyph only names the gap, at the
            # size whose advance is that gap (``_gap``)
            op += f" /{resources[key]} {piece.space_size:.4f} Tf <{piece.space}> Tj"
        ops.append(op)
    ops.append("ET Q\n")
    xref = doc.get_new_xref()
    doc.update_object(xref, "<<>>")
    doc.update_stream(xref, "\n".join(ops).encode("ascii"))
    kind, value = doc.xref_get_key(page.xref, "Contents")
    inner = value.strip()[1:-1] if kind == "array" else value if kind == "xref" else ""
    doc.xref_set_key(page.xref, "Contents", f"[{inner} {xref} 0 R]")


def _underlines(page: pymupdf.Page, d: tuple, placed: list) -> list:
    """Draw the line under each underlined passage of each line; return their page rectangles."""
    drawn = []
    for base, runs in placed:
        groups: list = []
        for along, p in runs:
            end = along + p.plan.width(p.text, p.size)
            if p.underline and groups and groups[-1][0] == p.passage:
                groups[-1][2] = end
                groups[-1][3] = max(groups[-1][3], p.size)
            elif p.underline:
                groups.append([p.passage, along, end, p.size, p.color])
        for _i, a0, a1, size, color in groups:
            c = base + _UNDERLINE_AT * size
            p0, p1 = pymupdf.Point(_point(d, a0, c)), pymupdf.Point(_point(d, a1, c))
            page.draw_line(p0, p1, color=textedit._rgb(color), width=max(0.4, _UNDERLINE_WIDTH * size))
            drawn.append(pymupdf.Rect(p0, p1).normalize())
    return drawn


def _x_middle(plan: fonts.FontPlan) -> float:
    """The middle of the x-height of the font of ``plan``, in sizes above the baseline."""
    try:
        if plan.font is not None and plan.font.has_glyph(ord("x")):
            top = plan.font.glyph_bbox(ord("x")).y1
            if 0.2 < top < 0.9:
                return top / 2
    except Exception:  # a font whose « x » cannot be measured strikes at the usual height
        pass
    return _STRIKE_AT


def _stretches(runs: list, of_piece, of_gap) -> list:
    """The groups of one line (step 65, 45 B05 and B15): each piece is a stretch of its key
    ``of_piece(p)``, each space between two pieces a stretch of the key ``of_gap(piece before)``;
    neighbouring stretches of one key, never None, make one group [start, end, key]. A style
    thus covers a space exactly when the space carries it, whatever its neighbours."""
    groups: list = []
    last, last_end = None, None
    for along, p in runs:
        end = along + p.plan.width(p.text, p.size)
        parts = [(along, end, of_piece(p))]
        if last is not None and along > last_end + 0.01:
            parts.insert(0, (last_end, along, of_gap(last)))
        for a0, a1, key in parts:
            if key is not None and groups and groups[-1][2] == key and a0 <= groups[-1][1] + 0.01:
                groups[-1][1] = max(groups[-1][1], a1)
            elif key is not None:
                groups.append([a0, a1, key])
        last, last_end = p, end
    return groups


def _strikes(page: pymupdf.Page, d: tuple, placed: list) -> list:
    """Draw the line through each struck passage of each line (step 45), of the colour of its
    text, at the middle of its x-height, as thick as an underline, over its struck spaces too
    (step 65); return their rectangles."""
    drawn = []
    for base, runs in placed:
        groups = _stretches(runs, lambda p: (p.passage, p.plan, p.size, p.color) if p.strike else None,
                            lambda p: p.gap_strike)
        for a0, a1, (_i, plan, size, color) in groups:
            c = base - _x_middle(plan) * size
            p0, p1 = pymupdf.Point(_point(d, a0, c)), pymupdf.Point(_point(d, a1, c))
            drawn.append(_draw_marked(page, "line", (p0, p1), color, max(0.4, _UNDERLINE_WIDTH * size)))
    return drawn


def _highlights(page: pymupdf.Page, d: tuple, placed: list) -> list:
    """Fill the place of each highlighted run of each line (step 45) before its letters are
    written, so that they lie over it: neighbouring highlighted pieces and spaces of one colour
    share one fill, over the height of the line (its largest size); a space is filled exactly
    when it is highlighted itself (B06: a space without highlight between two words keeps no
    fill; step 65, 45 B15: a highlighted space between two words without one keeps its fill).
    Return the rectangles filled; nothing is written when there is none."""
    drawn = []
    for base, runs in placed:
        if not runs:
            continue
        size = max(p.size for _a, p in runs)
        for a0, a1, color in _stretches(runs, lambda p: p.highlight, lambda p: p.gap_highlight):
            corners = [pymupdf.Point(_point(d, a, c)) for a in (a0, a1)
                       for c in (base - _HIGHLIGHT_UP * size, base + _HIGHLIGHT_DOWN * size)]
            rect = pymupdf.Rect(corners[0], corners[0])
            for q in corners[1:]:
                rect |= q
            drawn.append(_draw_marked(page, "fill", rect, color))
    return drawn


def _draw_marked(page: pymupdf.Page, kind: str, where, color: str, width: float = 0) -> pymupdf.Rect:
    """Draw the fill (``kind`` "fill", ``where`` its rectangle) or the line (``kind`` "line",
    ``where`` its two points) of a style of step 45 in the colour ``color`` (#rrggbb), wrapped in
    the marked content ``STYLE_MARK`` that names it; return its rectangle in page points."""
    shape = page.new_shape()
    if kind == "fill":
        rect = pymupdf.Rect(where)
        shape.draw_rect(rect)
        shape.finish(color=None, fill=textedit._rgb(color), width=0)
    else:
        rect = pymupdf.Rect(*where).normalize()
        shape.draw_line(*where)
        shape.finish(color=textedit._rgb(color), width=width, closePath=False)
    props = (f"<</K/{kind}/C({color.lower()})/R[{rect.x0:.3f} {rect.y0:.3f} {rect.x1:.3f} {rect.y1:.3f}]>>")
    shape.totalcont = f"\n/{STYLE_MARK} {props} BDC{shape.totalcont}EMC\n"
    shape.commit()
    return rect


def _style_mark(data: bytes, toks: list, k: int) -> tuple | None:
    """(start, end, next token, (kind, rectangle, colour)) of the mark ``STYLE_MARK`` whose name is
    the token ``k`` of ``data``, when it is one step 45 wrote: its dictionary holds /K (/fill or
    /line), /C (a string #rrggbb) and /R (four numbers) and nothing else, BDC follows, then one fill
    or one line in balanced ``q`` ... ``Q`` and the EMC that closes the mark. None for any other form."""
    n = len(toks)
    word = lambda j: data[toks[j][1]:toks[j][2]]  # noqa: E731
    if k + 1 >= n or word(k + 1) != b"<<":
        return None
    props, j = {}, k + 2
    while j + 1 < n and word(j) != b">>":
        key = word(j)
        if toks[j][0] != "name" or key in props:
            return None
        if word(j + 1) == b"[":
            end = next((e for e in range(j + 2, n) if toks[e][0] != "number"), n)
            if end >= n or word(end) != b"]":
                return None
            props[key], j = [float(word(e)) for e in range(j + 2, end)], end + 1
        elif toks[j + 1][0] in ("name", "string"):
            props[key], j = word(j + 1), j + 2
        else:
            return None
    if set(props) != {b"/K", b"/C", b"/R"} or j + 1 >= n or word(j) != b">>" or word(j + 1) != b"BDC":
        return None
    kind = {b"/fill": "fill", b"/line": "line"}.get(props[b"/K"]) if isinstance(props[b"/K"], bytes) else None
    color = _MARK_COLOR.fullmatch(props[b"/C"]) if isinstance(props[b"/C"], bytes) else None
    rect = props[b"/R"]
    if kind is None or color is None or not isinstance(rect, list) or len(rect) != 4:
        return None
    paint, level, j = [], 0, j + 2
    while j < n and word(j) != b"EMC":
        w = word(j)
        if toks[j][0] == "number":
            pass
        elif toks[j][0] != "op":
            return None  # a name, a string, an array or a dictionary: not what the step writes
        elif w == b"q":
            level += 1
        elif w == b"Q":
            level -= 1
            if level < 0:
                return None
        elif w not in _MARK_STATE:
            paint.append(w)
        j += 1
    if j >= n or level != 0 or paint != _MARK_PAINT[kind]:
        return None
    return toks[k][1], toks[j][2], j + 1, (kind, pymupdf.Rect(rect), color.group(1).decode())


_INLINE_END = re.compile(rb"\sEI(?=\s|$)")
# Bytes that may be the operator ID: never preceded by a regular character (or by / of a name),
# never followed by one; every operator ID of a stream matches, and maybe some text of a string.
_ID_AT = re.compile(rb"(?<![^\s\[\]()<>{}])ID(?![^\s/\[\]()<>{}%])")


def _stream_tokens(data: bytes) -> list | None:
    """``textedit._tokens`` of the whole stream ``data``, across its inline images: from each
    operator ``ID`` the reader skips the image data up to an ``EI`` preceded by a white space and
    followed by a white space or the end of the stream, then reads on by tokens, the offsets kept
    in ``data`` (B10 of step 45). None when an inline image has no such ``EI``.

    Each read stops at the next bytes that may be an operator ``ID`` (``_ID_AT``), never at the
    end of the stream, so the stream is read about once whatever the number of its inline images
    (B11 of step 45). When those bytes were not the operator (inside a string or a comment), the
    last token read, maybe cut, is read again with the next stretch."""
    out, pos, seek = [], 0, 0
    while True:
        cut = _ID_AT.search(data, seek)
        stop = cut.end() if cut else len(data)
        toks = [(k, s + pos, e + pos) for k, s, e in textedit._tokens(data[pos:stop])]
        rest = toks[-1][2] if toks else pos
        m = textedit._TOKEN.match(data, rest)
        while m is not None and m.lastgroup in ("ws", "comment"):
            m = textedit._TOKEN.match(data, m.end())
        if m is None or m.lastgroup != "op" or m.group() != b"ID" or (cut and m.start() != cut.start()):
            if cut is None:
                out.extend(toks)
                return out
            if toks:  # the last token may run past the stretch: read it again with the next
                out.extend(toks[:-1])
                pos = toks[-1][1]
            seek = stop
            continue
        out.extend(toks)
        end = _INLINE_END.search(data, m.end())
        if end is None:
            return None
        pos = seek = end.start() + 1


def _style_marks(data: bytes) -> list:
    """(start, end, (kind, rectangle, colour)) of each mark of step 45 in the content stream ``data``.

    The stream is read by PDF tokens (``textedit._tokens``: operators, strings, names, arrays,
    dictionaries), never searched as text: a mark is a name ``STYLE_MARK`` that begins the operands
    of an operator, out of any array or dictionary, in the form ``_style_mark`` accepts. Any other
    form, a mark without its own EMC, holding another marked content or anything but one fill or
    one line, is not ours: never read, never cut (B07 of step 45). An inline image is skipped whole
    (``_stream_tokens``): a mark after it is read and cut like any other, the image data never read
    as tokens; an inline image without its ``EI`` leaves the whole stream alone (B10)."""
    toks = _stream_tokens(data)
    if toks is None:
        return []
    name = b"/" + STYLE_MARK.encode()
    out, depth, operand, k = [], 0, False, 0
    while k < len(toks):
        kind, w = toks[k][0], data[toks[k][1]:toks[k][2]]
        if depth == 0 and not operand and kind == "name" and w == name:
            found = _style_mark(data, toks, k)
            if found is not None:
                out.append((found[0], found[1], found[3]))
                k = found[2]
                continue
        if w in (b"[", b"<<"):
            depth += 1
        elif w in (b"]", b">>"):
            depth = max(0, depth - 1)
        operand = depth > 0 or kind != "op"
        k += 1
    return out


def _marks(page: pymupdf.Page) -> list:
    """(kind, rectangle, colour) of every fill and line of step 45 on ``page``: those marked
    ``STYLE_MARK`` in its content, and nothing else (B01, B04, B07 of step 45)."""
    doc = page.parent
    return [mark for xref in page.get_contents() for _s, _e, mark in _style_marks(doc.xref_stream(xref) or b"")]


def _on_line(rect: pymupdf.Rect, line: Line) -> bool:
    """True when the mark of rectangle ``rect`` belongs to ``line``: it meets the line along, and
    its middle across lies between the baseline and 0.6 of the largest size above it, where step 45
    draws a fill or a line, not on the line above or below."""
    a0, a1, c0, c1 = _frame(line.dir, rect)
    size = max((s["size"] for _c, s in line.chars), default=0)
    middle = (c0 + c1) / 2
    return size > 0 and a1 >= line.a0 - 0.5 and a0 <= line.a1 + 0.5 and \
        line.base - 0.6 * size <= middle <= line.base


def _char_styles(ch: dict, line: Line, marks: list) -> tuple:
    """(strike, highlight colour) of the letter ``ch`` of ``line``: a marked line of the line over its
    middle along, a marked fill of the line holding its middle (step 45)."""
    a = textedit._extent(line.dir, ch["bbox"])
    middle = (a[0] + a[1]) / 2
    strike, highlight = False, None
    for kind, rect, color in marks:
        if not _on_line(rect, line):
            continue
        r0, r1, _c0, _c1 = _frame(line.dir, rect)
        if r0 <= middle <= r1:
            if kind == "line":
                strike = True
            else:
                highlight = color
    return strike, highlight


def _erase_styles(page: pymupdf.Page, lines: list) -> None:
    """Remove the fills and lines of step 45 on ``lines`` before they are written again, so that
    none is left orphan under the new text: the marked content ``STYLE_MARK`` of those lines is cut
    out of the page content, and nothing else; a drawing without the mark is never touched, whatever
    its shape, nor a mark of another form than the one the step writes (B07). An underline (step 07)
    is not marked: it stays as before this step.

    A stream another object uses too (another page, an XObject, another place of these /Contents)
    is never cut in place: the page gets a copy of its own, cut there, in /Contents of its own (B13)."""
    doc = page.parent
    contents = page.get_contents()
    for i, xref in enumerate(contents):
        raw = doc.xref_stream(xref) or b""
        cut, kept = [], 0
        for start, end, mark in _style_marks(raw):
            if any(_on_line(mark[1], ln) for ln in lines):
                cut.append(raw[kept:start])
                kept = end
        if not kept:
            continue
        if _stream_shared(doc, page, xref, contents):
            xref = contents[i] = doc.get_new_xref()
            doc.update_object(xref, "<<>>")
            doc.xref_set_key(page.xref, "Contents", "[" + " ".join(f"{x} 0 R" for x in contents) + "]")
        doc.update_stream(xref, b"".join(cut) + raw[kept:])


def _stream_shared(doc: pymupdf.Document, page: pymupdf.Page, xref: int, contents: list) -> bool:
    """True when the content stream ``xref`` of ``page`` is used by another object too: twice in
    its /Contents, in the /Contents of another page, or as an XObject (a /Subtype in its dictionary)."""
    if contents.count(xref) > 1 or doc.xref_get_key(xref, "Subtype")[0] != "null":
        return True
    return any(other.xref != page.xref and xref in other.get_contents() for other in doc)


def _band(line: Line) -> pymupdf.Rect:
    """As ``textedit._band``: tight on the letters of ``line``, touching no neighbour."""
    d = line.dir
    letters = [c for c, _s in line.chars if not c["c"].isspace()]
    first, last = letters[0], letters[-1]
    e0, e1 = textedit._extent(d, first["bbox"]), textedit._extent(d, last["bbox"])
    sizes = [s["size"] for c, s in line.chars]
    inset0 = min(0.25 * (e0[1] - e0[0]), 0.2 * line.size)
    inset1 = min(0.25 * (e1[1] - e1[0]), 0.2 * line.size)
    return textedit._box(d, e0[0] + inset0, e1[1] - inset1, line.base - 0.6 * max(sizes),
                         line.base + 0.05 * min(sizes))


def _letters(d: tuple, placed: list) -> list:
    out = []
    for base, runs in placed:
        for along, p in runs:
            out.extend(textedit._letter_boxes(_point(d, along, base), d, p.text, p.size, p.plan))
    return out


class _OffPage(RuntimeError):
    """The new text cannot be read back and some of its letters lie beyond the page: MuPDF
    reads no letter outside the page. ``_applied`` turns it into ``richtext_off_page``."""


def _applied(name: str, run, label: str) -> None:
    """``document.apply(name, run, label)``, a text that left the page refused by its own code."""
    try:
        document.apply(name, run, label=label)
    except document.OperationFailed as exc:
        if isinstance(exc.__cause__, _OffPage):
            raise _refuse("richtext_off_page", "the text goes beyond the edge of the page") from None
        raise


def _check_written(p: pymupdf.Page, objects, old_words, new_text: str, letters, before_ink, clip) -> None:
    if textedit._page_objects(p) != objects:
        raise RuntimeError("an annotation, a link or a form field changed")
    after = [(w.text, w.rect) for w in textedit.page_words(p)]
    for t, r in old_words:
        if not any(t == t2 and all(abs(a - b) <= 0.1 for a, b in zip(r, r2)) for t2, r2 in after):
            raise RuntimeError(f"neighbour word {t!r} changed")
    if norm(new_text) not in norm(textedit._text(p)):
        area = textedit.page_space(p).rect
        if any(not area.contains(r) for _c, r in letters):
            raise _OffPage("the new text cannot be read back: it goes beyond the page")
        raise RuntimeError("the new text cannot be read back")
    if clip is not None:
        after_ink = textedit._render(p, clip)
        blank = [c for c, r in letters if not textedit._inked(p, before_ink, after_ink, r)]
        if blank:
            raise RuntimeError(f"letters drawn as nothing: {''.join(blank)!r}")


def _read_text(placed: list) -> str:
    lines = []
    for _base, runs in placed:
        text, prev_end = "", None
        for along, p in runs:
            if prev_end is not None and along - prev_end > 0.01:
                text += " "
            text += p.plan.read(p.text)
            prev_end = along + p.plan.width(p.text, p.size)
        lines.append(text)
    return " ".join(lines)


def _substitutions(plans: list) -> list:
    out, seen = [], set()
    for plan in plans:
        if plan.substituted and (plan.original, plan.name) not in seen:
            seen.add((plan.original, plan.name))
            out.append({"original": plan.original, "font": plan.name})
    return out


def _select(analysis: Analysis, rects: list, mode: str) -> tuple[list, Block]:
    """The analysed lines matching ``rects`` (each within 0.5 pt), consecutive in one block or column."""
    chosen = []
    for r in rects:
        hit = [ln for ln in analysis.lines if all(abs(a - b) <= 0.5 for a, b in zip(ln.rect(), r))]
        if not hit:
            raise _refuse("richtext_no_block", "no line of the page has this rectangle", status=409)
        if hit[0] not in chosen:
            chosen.append(hit[0])
    order = {id(ln): i for i, ln in enumerate(analysis.lines)}
    chosen.sort(key=lambda ln: order[id(ln)])
    idx = [order[id(ln)] for ln in chosen]
    if idx != list(range(idx[0], idx[-1] + 1)):
        raise _refuse("richtext_not_same_column", "the lines chosen are not consecutive")
    if len({(ln.path, ln.dir) for ln in chosen}) != 1:
        raise _refuse("richtext_not_same_column", "the lines chosen are not of one column")
    if mode == "ligne" and len(chosen) != 1:
        raise _refuse("richtext_bad_request", "the line mode edits a single line")
    parent = next(b for b in analysis.blocks if chosen[0] in b.lines)
    return chosen, parent


def _left_in_image(page: pymupdf.Page, lines: list, is_scan) -> list:
    """(rectangle of the unrotated page, paper colour) to erase from the image for each word of
    ``lines`` left in it by « Rendre le texte modifiable » (step 35): the word and its paper as
    « Corriger le scan » finds them (``ocr._Word``, ``ocr._Plan``). A word it cannot erase alone
    (touching another word, no ink under it) refuses the edit: ``richtext_left_in_image``."""
    from app.engine import ocr

    out, seen = [], set()
    space = textedit.page_space(page)
    for ln in lines:
        for c, _s in ln.chars:
            if c["c"].isspace() or not is_scan([_Probe([c])]):
                continue
            r = pymupdf.Rect(c["bbox"])
            try:
                word = ocr._Word(page, ((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2))
            except DocumentError as exc:
                raise _refuse("richtext_left_in_image", f"a word left in the image cannot be found: {exc.code}",
                              status=409) from exc
            key = tuple(round(v, 2) for v in word.rect)
            if key in seen:
                continue
            seen.add(key)
            try:
                plan = ocr._Plan(word, "")
            except DocumentError as exc:
                raise _refuse("richtext_left_in_image", f"the word {word.text!r} left in the image cannot be "
                              f"erased alone: {exc.code}", status=409, word=word.text) from exc
            if _two_inks(page, plan):
                # a stamp or a mark across the word: erasing it would take that off the image too
                raise _refuse("richtext_left_in_image", f"the word {word.text!r} left in the image lies under "
                              "another ink (a stamp)", status=409, word=word.text)
            rect = plan.erase * space.derotation
            rect.normalize()
            out.append((rect, plan.paper))
    return out


def _two_inks(page: pymupdf.Page, plan) -> bool:
    """Does the rectangle ``plan`` would erase hold two inks (``scanedit._mixed_inks``)?"""
    import numpy as np

    from app.engine import ocr, scanedit

    arr, _irect = ocr._pixels(page, plan.erase)
    paper = np.array([v * 255 for v in plan.paper])
    ink = np.abs(arr - paper).max(axis=2) > ocr._INK
    return bool(ink.any()) and scanedit._mixed_inks(arr, ink, paper)


class _Probe:
    """One character as a line for ``is_scan`` (which reads ``line.chars``)."""

    def __init__(self, chars):
        self.chars = [(c, None) for c in chars]


def _guard(page: pymupdf.Page, lines: list) -> list:
    """Refuse an edit the page cannot take; give the words left in the image to erase with it."""
    if any(True for _a in page.annots(types=[pymupdf.PDF_ANNOT_REDACT])):
        raise _refuse("richtext_pending_redaction", "the page has a redaction annotation not applied yet",
                      status=409)
    is_scan = _scan_test(page)
    # a block of a page still scanned (a scan retouched by « Corriger le scan » keeps a visible word
    # among its readings, B16) is refused as before step 35: « Rendre le texte modifiable » first
    from app.engine import scanedit

    if _pure_scan(is_scan, lines) or (is_scan(lines) and scanedit.is_scanned(page)):
        raise _refuse("richtext_scan_block", "a letter of this block lies on an image without ink of its own (a scan)",
                      status=409)
    left = _left_in_image(page, lines, is_scan) if is_scan(lines) else []
    if not _readable(lines):
        raise _refuse("richtext_unreadable", "the text of this block cannot be read (no ToUnicode)")
    if not _axis(lines[0].dir):
        raise _refuse("richtext_direction", f"the text is neither horizontal nor vertical: {lines[0].dir}")
    return left


def _check_revision(revision) -> None:
    if isinstance(revision, bool) or not isinstance(revision, int):
        raise _refuse("richtext_bad_request", "revision must be an integer")
    if revision != document.info()["revision"]:
        raise _refuse("richtext_stale", "the document changed since the block was chosen", status=409)


def edit(page_no, lines, passages, align=None, line_height=None, revision=None, mode="paragraphe") -> dict:
    """Replace the chosen lines of ``page_no`` by ``passages`` as one undoable operation."""
    if mode not in ("paragraphe", "ligne"):
        raise _refuse("richtext_bad_request", "mode is paragraphe or ligne")
    rects = _check_rects(lines)
    align = _check_align(align)
    line_height = _check_line_height(line_height)
    with document.locked() as doc:
        _check_revision(revision)
        _check_page(doc, page_no)
        page = doc[page_no]
        analysis = _analysis(page)
        chosen, parent = _select(analysis, rects, mode)
        left = _guard(page, chosen)
        passages = check_passages(passages, analysis)
        plans = _plans(page, analysis, passages)
        _settle_spaces(plans, doc)
        d = chosen[0].dir
        ref = parent.lines if mode == "ligne" else chosen
        if line_height is None:  # the spacing of the block is kept
            line_height = _line_height(parent.lines, parent.size) or 1.2
        a0 = min(ln.a0 for ln in ref)
        width = max(ln.a1 for ln in ref) - a0
        first, last = chosen[0], chosen[-1]
        top = min(ln.c0 for ln in chosen[:1])
        if len(ref) == 1:  # a cell of one line: the width of the old text is not that of the cell
            a0, width = _cell_span(page, ref[0], align, a0, width)
        # reach of the letters of the body size: a larger passage of the old text is not
        # the spacing of the font
        asc = _reach(first)[0] / first.size
        desc = _reach(last)[1] / last.size
        bottom = max(ln.c1 for ln in chosen)
        skip = {id(c) for ln in chosen for c, _s in ln.chars}
        obstacles = _obstacles(page, d, skip)
        # a grown block stops further from what follows than its own line step, or the
        # analysis would read the next paragraph as its continuation (``_continues``)
        body = parent.size or first.size
        margin = max(1.0, 1.15 * line_height * body - (asc + desc) * body)
        room = _room_below(page, d, a0, a0 + width, bottom, obstacles, margin)
        # the line mode keeps the baseline (point 17): a larger passage reaches up only
        # as far as the free space above, otherwise the line is reduced
        first_base = first.base if mode == "ligne" else None
        ceiling = _room_above(page, d, a0, a0 + width, top, obstacles) if mode == "ligne" else None
        layout = _fit(passages, plans, width, top, asc, desc, line_height, bottom, room, first_base, ceiling)
        placed = _placed(layout, a0, width, align)
        bands = [_band(ln) for ln in chosen]
        old_words = [(w.text, pymupdf.Rect(w.rect)) for w in textedit.page_words(page)
                     if not any(pymupdf.Rect(w.rect).intersects(b) for b in bands)]
        new_text = _read_text(placed)
        index = analysis.blocks.index(parent)

        def run(dd: pymupdf.Document) -> None:
            p = dd[page_no]
            objects = textedit._page_objects(p)
            # step 35: a word left in the image among the lines is erased from its pixels first,
            # painted with its paper, as « Corriger le scan » does
            for rect, paper in left:
                textedit.erase(p, rect, images=pymupdf.PDF_REDACT_IMAGE_PIXELS,
                               graphics=pymupdf.PDF_REDACT_LINE_ART_NONE, fill=paper)
            _erase_styles(p, chosen)  # step 45: no fill nor strike left orphan
            for band in bands:
                textedit.erase(p, band)
            for band in bands:
                if textedit._text(p, clip=band).strip():
                    raise RuntimeError("the old text is still in its rectangle")
            letters = _letters(d, placed)
            clip = None
            for _c, r in letters:
                clip = r if clip is None else clip | r
            _highlights(p, d, placed)  # step 45: under the letters, drawn before them
            before = textedit._render(p, clip) if clip is not None else None
            resources: dict = {}
            for base, runs in placed:
                _write_line(p, d, base, runs, resources)
            _underlines(p, d, placed)
            _strikes(p, d, placed)
            _check_written(p, objects, old_words, new_text, letters, before, clip)

        _applied("richtext", run, LABEL_LINE if mode == "ligne" else LABEL_PARAGRAPH)
        return {
            "info": document.info(), "text": new_text, "block": index,
            "factor": layout.factor, "reduced": layout.factor < 1.0,
            "grown": layout.bottom > bottom + 0.5, "substitutions": _substitutions(plans),
        }


def insert(page_no, x, y, text, font, size, color, bold=False, italic=False, underline=False,
           align=None, line_height=None, strike=False, highlight=None) -> dict:
    """Write a new text whose first line has its top left corner at (x, y), with the styles of
    the shared bar (the text tool of step 03), as one undoable operation."""
    align = _check_align(align)
    line_height = _check_line_height(line_height)
    bold, italic, underline = (_check_bool(bold, "bold"), _check_bool(italic, "italic"),
                               _check_bool(underline, "underline"))
    strike, highlight = _check_bool(strike, "strike"), check_highlight(highlight)
    with document.locked() as doc:
        if not isinstance(text, str):
            raise _refuse("richtext_bad_request", "text must be a string")
        if len(text) > MAX_TEXT:
            raise _refuse("richtext_text_too_long", f"text longer than {MAX_TEXT} characters",
                          max_length=MAX_TEXT)
        args = overlay.check_text(doc, page_no, x, y, _check_text(text), font, size, color)
        page = doc[args["page"]]
        analysis = _analysis(page)
        passages = [{"text": args["text"], "font": args["font"], "size": args["size"], "bold": bold,
                     "italic": italic, "underline": underline, "color": color.lower(), "strike": strike,
                     "highlight": highlight}]
        plans = [_plan(page, analysis, args["font"], bold, italic, args["text"])]
        _settle_spaces(plans, doc)
        derot = textedit.page_space(page).derotation
        dv = pymupdf.Point(1, 0) * derot - pymupdf.Point(0, 0) * derot
        d = (round(dv.x, 6), round(dv.y, 6))
        a0 = textedit._along(d, args["x"], args["y"])
        top = textedit._across(d, args["x"], args["y"])
        lines = _break(_words(passages, plans, 1.0), 1e9)
        width = max(sum(w.width() for w in ws) + sum(w.space_after for w in ws[:-1]) for ws, _l in lines)
        ascender = plans[0].font.ascender if plans[0].font is not None else 0.9
        layout = _layout(passages, plans, 1.0, width, top, ascender, 0.25, line_height or 1.2)
        placed = _placed(layout, a0, width, align)
        new_text = _read_text(placed)

        def run(dd: pymupdf.Document) -> None:
            p = dd[args["page"]]
            # the new streams go into /Contents of this page alone, never an array another page holds (B13)
            structure.own_contents(p)
            objects = textedit._page_objects(p)
            old_words = [(w.text, pymupdf.Rect(w.rect)) for w in textedit.page_words(p)]
            letters = _letters(d, placed)
            clip = None
            for _c, r in letters:
                clip = r if clip is None else clip | r
            _highlights(p, d, placed)  # step 45: under the letters, drawn before them
            before = textedit._render(p, clip) if clip is not None else None
            resources: dict = {}
            for base, runs in placed:
                _write_line(p, d, base, runs, resources)
            _underlines(p, d, placed)
            _strikes(p, d, placed)
            _check_written(p, objects, old_words, new_text, letters, before, clip)

        _applied("richtext_insert", run, LABEL_INSERT)
        return {"info": document.info(), "text": new_text, "substitutions": _substitutions(plans)}
