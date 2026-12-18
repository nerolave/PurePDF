"""Correction of the text of a PDF made by a program (step 04).

No user interface here: nothing imports fastapi or webview. Reads go through
``document.locked()``, the correction through ``document.apply(...)``.

Selection: ``locate(page_no, points)`` reads the words of the page content (from
``get_text("rawdict")``, annotations and form fields left out) and returns the word under the point, or every word
of the same line between two points: text, rectangle, font (``fonts.describe``),
size, colour ``#rrggbb``, origin (baseline) and direction. Coordinates are those
of the unrotated page, as given by ``Editor.onPageClick``.

``replace(page_no, points, text, revision)`` reads the selection again under the
document lock (nothing the page sends about the font, size, colour or rectangle is
trusted), erases it by redaction and writes ``text`` at its origin, size, colour
and direction, in the font chosen by ``fonts.choose``, reduced (never under half
the size) when it would not fit in the room up to the next word of the line or the
edge of the page.

Contract for step 05 (a scan has no font of its own)
----------------------------------------------------
* ``erase(page, rect, images=PDF_REDACT_IMAGE_NONE,
  graphics=PDF_REDACT_LINE_ART_NONE, fill=False)``: removes, by a redaction
  annotation applied at once, every character whose box touches ``rect`` (unrotated
  page coordinates); ``images`` and ``graphics`` are the options of
  ``Page.apply_redactions`` (``PDF_REDACT_IMAGE_PIXELS`` blanks the pixels of a
  scan under ``rect``), ``fill`` the colour painted over ``rect`` (False: none).
  No annotation is left on the page. Keep ``rect`` tight on the characters meant:
  a neighbour whose box touches it goes too. Annotations and form fields stay;
  the links MuPDF removes under ``rect`` are written back (in the PDF objects:
  ``page.get_links()`` shows them once the page is loaded again). A page that holds a redaction
  annotation not applied yet raises ``RuntimeError``: applying ours would apply it.
* ``write(page, origin, text, size, color, direction=(1, 0), font=None)``: writes
  ``text`` with its baseline starting at ``origin`` (unrotated page coordinates),
  ``size`` in points, ``color`` an (r, g, b) tuple of floats 0..1 or ``#rrggbb``,
  ``direction`` the unit vector of the writing (``dir`` of a line of
  ``get_text("dict")``), ``font`` a ``fonts.FontPlan`` (default
  ``fonts.choose(page, text)``: a replacement font, Arial of Windows). Returns the
  plan used, whose ``substituted`` and ``name`` say what the user must be told.
  When a letter ends less than ``size`` before ``origin`` on its baseline, a space
  (Helvetica, invisible) is written from the end of that letter up to ``origin``:
  the extraction then reads two words, however narrow the gap.
Both are called inside ``document.apply``; they never take the document lock.
"""

from __future__ import annotations

import math
import re
import unicodedata
import weakref
from dataclasses import dataclass, field

import pymupdf
from pymupdf import mupdf

from app.engine import document, fonts
from app.engine.document import DocumentError

LABEL = "Correction du texte"
MAX_TEXT = 500
REPLACEMENT_CHAR = "�"
# Characters refused in a new text: controls, format characters (bidi marks...),
# surrogates, line and paragraph separators.
_REFUSED_CATEGORIES = {"Cc", "Cf", "Cs", "Zl", "Zp"}
_AXIS_TOLERANCE = 1e-3


def _refuse(code: str, detail: str, status: int = 422, **extra):
    return DocumentError(code, detail, status=status, **extra)


@dataclass
class Word:
    text: str
    chars: list  # rawdict chars
    span: dict
    dir: tuple
    block: int
    line: int
    rect: pymupdf.Rect = field(default_factory=pymupdf.Rect)


@dataclass
class Space:
    """The coordinate spaces of a page, from one source: every conversion of this
    module goes through ``page_space``.

    * ``to_page``: content stream space (PDF user space, y up) -> unrotated page
      space (that of ``get_text``, of ``Editor.onPageClick`` and of the redaction
      rectangles: origin at the top left corner of the cropbox, y down). It is the
      page transform of MuPDF (cropbox and rotation) followed by ``derotation``,
      which is exactly what ``fz_run_page_contents(page, dev, derotation)`` applies.
      ``page.transformation_matrix`` is not used: on a rotated page it ignores
      where the cropbox lies in the mediabox.
    * ``derotation``: displayed page (``page.rect``) -> unrotated page;
      ``to_shown`` is its inverse (a rectangle of ``get_pixmap(clip=...)``).
    * ``rect``: the unrotated page, ``(0, 0, width, height)`` of the cropbox.
    """

    to_page: pymupdf.Matrix
    derotation: pymupdf.Matrix
    to_shown: pymupdf.Matrix
    rect: pymupdf.Rect

    def shown(self, rect) -> pymupdf.Rect:
        r = pymupdf.Rect(rect) * self.to_shown
        r.normalize()
        return r


def page_space(page: pymupdf.Page) -> Space:
    """The ``Space`` of ``page`` (see that class)."""
    ctm = mupdf.FzMatrix()
    mupdf.pdf_page_transform(page._pdf_page(), mupdf.FzRect(), ctm)
    derotation = pymupdf.Matrix(page.derotation_matrix)
    rect = page.rect * derotation
    rect.normalize()
    return Space(pymupdf.Matrix(ctm.a, ctm.b, ctm.c, ctm.d, ctm.e, ctm.f) * derotation,
                 derotation, ~derotation, rect)


def _text(page: pymupdf.Page, kind: str = "text", clip=None):
    """``page.get_text(kind, clip=clip)`` of the page content alone.

    ``get_text`` also reads the appearance of annotations and form fields (the
    value of a field over a word comes inside its line): this one runs the content
    streams only, with the same coordinates (unrotated page, ``page_space``) and
    flags, bounded by the unrotated page.
    """
    flags = pymupdf.TEXTFLAGS_RAWDICT if kind == "rawdict" else pymupdf.TEXTFLAGS_TEXT
    options = mupdf.FzStextOptions(flags)
    if clip is not None:
        options.clip = pymupdf.JM_rect_from_py(clip).internal()
        options.flags |= mupdf.FZ_STEXT_CLIP_RECT
    space = page_space(page)
    fzpage = page.this if isinstance(page.this, mupdf.FzPage) else page.this.super()
    stext = mupdf.FzStextPage(pymupdf.JM_rect_from_py(space.rect))
    dev = mupdf.fz_new_stext_device(stext, options)
    mupdf.fz_run_page_contents(fzpage, dev, pymupdf.JM_matrix_from_py(space.derotation),
                               mupdf.FzCookie())
    mupdf.fz_close_device(dev)
    textpage = pymupdf.TextPage(stext)
    textpage.parent = weakref.proxy(page)
    return page.get_text(kind, textpage=textpage)


def _readable(c: str) -> bool:
    """A character the extraction really knows: not U+FFFD, nor a raw code of the font
    (surrogate, unassigned, private use or control code, as MuPDF gives without ToUnicode)."""
    return c != REPLACEMENT_CHAR and unicodedata.category(c) not in ("Cs", "Cn", "Co", "Cc")


def _is_space(c: str) -> bool:
    return c.isspace() or c in "\xa0  "


def page_words(page: pymupdf.Page) -> list[Word]:
    """Words of the page from rawdict, each with its characters and first span."""
    words: list[Word] = []
    raw = _text(page, "rawdict")
    for b_no, block in enumerate(raw["blocks"]):
        for l_no, line in enumerate(block.get("lines", [])):
            current = None
            for span in line["spans"]:
                for ch in span["chars"]:
                    if _is_space(ch["c"]):
                        current = None
                        continue
                    if current is None:
                        current = Word("", [], span, tuple(line["dir"]), b_no, l_no)
                        words.append(current)
                    current.text += ch["c"]
                    current.chars.append(ch)
    for w in words:
        r = pymupdf.Rect(w.chars[0]["bbox"])
        for ch in w.chars[1:]:
            r |= pymupdf.Rect(ch["bbox"])
        w.rect = r
    return words


def _along(d: tuple, x: float, y: float) -> float:
    return d[0] * x + d[1] * y


def _across(d: tuple, x: float, y: float) -> float:
    # Coordinate towards the bottom of the letters (descenders).
    return -d[1] * x + d[0] * y


def _extent(d: tuple, bbox) -> tuple[float, float]:
    vals = [_along(d, x, y) for x in (bbox[0], bbox[2]) for y in (bbox[1], bbox[3])]
    return min(vals), max(vals)


def _same_line(a: Word, b: Word) -> bool:
    if (a.block, a.line) == (b.block, b.line):
        return True
    if any(abs(p - q) > _AXIS_TOLERANCE for p, q in zip(a.dir, b.dir)):
        return False
    oa, ob = a.chars[0]["origin"], b.chars[0]["origin"]
    tol = 0.25 * min(a.span["size"], b.span["size"])
    return abs(_across(a.dir, *oa) - _across(a.dir, *ob)) <= tol


def _word_at(words: list[Word], x: float, y: float) -> int | None:
    best, best_d = None, None
    for i, w in enumerate(words):
        if w.rect.x0 <= x <= w.rect.x1 and w.rect.y0 <= y <= w.rect.y1:
            c = (w.rect.tl + w.rect.br) / 2
            d = (c.x - x) ** 2 + (c.y - y) ** 2
            if best is None or d < best_d:
                best, best_d = i, d
    return best


def _color_hex(value: int) -> str:
    return "#%06x" % (int(value) & 0xFFFFFF)


@dataclass
class Selection:
    page: pymupdf.Page
    words: list  # selected Word, in writing order
    all_words: list
    indices: list
    scale: float = 1.0  # horizontal scaling of the text, Tz / 100 (``_scale``)

    @property
    def first(self) -> Word:
        return self.words[0]

    @property
    def dir(self) -> tuple:
        return self.first.dir

    @property
    def span(self) -> dict:
        return self.first.span

    @property
    def size(self) -> float:
        """The font size: the span gives the expansion of the text matrix, the square root
        of the font size times its width (``Tz``), 8.49 for 12 pt at 50 %."""
        return float(self.span["size"]) / math.sqrt(self.scale)

    @property
    def origin(self) -> tuple:
        return tuple(self.first.chars[0]["origin"])

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)

    @property
    def rect(self) -> pymupdf.Rect:
        r = pymupdf.Rect(self.words[0].rect)
        for w in self.words[1:]:
            r |= w.rect
        return r

    def chars(self) -> list:
        return [ch for w in self.words for ch in w.chars]


def _scale(page: pymupdf.Page, word: Word) -> float:
    """The horizontal scaling (``Tz`` / 100) of ``word``, 1.0 when it is 100 % (B31 of step 25).

    The span size ``s`` of the extraction is the square root of ``v * h``, ``v`` the font
    size and ``h`` the size along the line (``v`` times the scaling). Two readings of MuPDF
    must agree before a scaling is taken: the box of a letter across the line is its
    ascender to descender at ``v`` (``s / sqrt(scaling)``), and the text trace gives ``h``
    (``s * sqrt(scaling)``); otherwise, or within 1 %, the text is taken at 100 %.
    """
    ch, span = word.chars[0], word.span
    s, height = float(span["size"]), span["ascender"] - span["descender"]
    lo, hi = _extent((-word.dir[1], word.dir[0]), ch["bbox"])
    if s <= 0 or height <= 0 or hi - lo <= 0:
        return 1.0
    from_box = (s * height / (hi - lo)) ** 2
    if abs(from_box - 1) <= 0.01:
        return 1.0
    origin = pymupdf.Point(ch["origin"])
    shown = origin * ~pymupdf.Matrix(page.derotation_matrix)
    for trace in page.get_texttrace():
        for code, _gid, o, _bbox in trace["chars"]:
            if code == ord(ch["c"]) and min(abs(pymupdf.Point(o) - p) for p in (origin, shown)) <= 0.01:
                from_trace = (trace["size"] / s) ** 2
                return from_box if abs(from_trace / from_box - 1) <= 0.02 else 1.0
    return 1.0


def _select(page: pymupdf.Page, points: list) -> Selection:
    words = page_words(page)
    picked = []
    for x, y in points:
        i = _word_at(words, x, y)
        if i is None:
            raise _refuse("textedit_no_word", f"no word at ({x:.1f}, {y:.1f})", status=404)
        picked.append(i)
    first = words[picked[0]]
    if len(picked) == 2 and picked[1] != picked[0]:
        other = words[picked[1]]
        if not _same_line(first, other):
            raise _refuse("textedit_not_same_line", "the two words are not on the same line")
        lo = min(_extent(first.dir, first.rect)[0], _extent(first.dir, other.rect)[0])
        hi = max(_extent(first.dir, first.rect)[1], _extent(first.dir, other.rect)[1])
        indices = [i for i, w in enumerate(words) if _same_line(first, w)
                   and lo - 0.01 <= _extent(first.dir, w.rect)[0]
                   and _extent(first.dir, w.rect)[1] <= hi + 0.01]
        indices.sort(key=lambda i: _extent(first.dir, words[i].rect)[0])
    else:
        indices = [picked[0]]
    sel = Selection(page, [words[i] for i in indices], words, indices)
    sel.scale = _scale(page, sel.first)
    if not all(_readable(c) for w in sel.words for c in w.text):
        raise _refuse("textedit_unreadable",
                      "the text of this word cannot be read (no ToUnicode): it cannot be checked")
    d = sel.dir
    if not (abs(abs(d[0]) - 1) < _AXIS_TOLERANCE or abs(abs(d[1]) - 1) < _AXIS_TOLERANCE):
        raise _refuse("textedit_direction", f"the text is neither horizontal nor vertical: {d}")
    for w in sel.words[1:]:
        if any(abs(p - q) > _AXIS_TOLERANCE for p, q in zip(w.dir, d)):
            raise _refuse("textedit_direction", "the words do not run in the same direction")
    return sel


def _describe(sel: Selection) -> dict:
    page = sel.page
    info = fonts.describe(page, sel.span)
    shown = page_space(page).shown(sel.rect)
    return {
        "page": page.number,
        "text": sel.text,
        "words": [w.text for w in sel.words],
        "rect": list(sel.rect),
        "display_rect": list(shown),
        "font": info["readable"],
        "partial": info["partial"],
        "size": round(sel.size, 2),
        "color": _color_hex(sel.span["color"]),
        "origin": list(sel.origin),
        "dir": list(sel.dir),
    }


# ---- input checks -----------------------------------------------------------

def _number(value) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise _refuse("textedit_bad_request", f"not a number: {value!r}")
    try:
        # JSON integers have no bound: float() of one past 1e308 raises OverflowError.
        value = float(value)
    except OverflowError:
        value = math.inf
    if not math.isfinite(value):
        raise _refuse("textedit_bad_request", "coordinate is not finite")
    return value


def check_points(points) -> list:
    if not isinstance(points, list) or not 1 <= len(points) <= 2:
        raise _refuse("textedit_bad_request", "points must be a list of one or two [x, y]")
    out = []
    for p in points:
        if not isinstance(p, (list, tuple)) or len(p) != 2:
            raise _refuse("textedit_bad_request", "a point is [x, y]")
        out.append((_number(p[0]), _number(p[1])))
    return out


def check_page(doc: pymupdf.Document, page_no) -> int:
    if isinstance(page_no, bool) or not isinstance(page_no, int):
        raise _refuse("textedit_bad_request", f"page must be an integer: {page_no!r}")
    if not 0 <= page_no < doc.page_count:
        raise DocumentError("no_such_page", f"no page {page_no}", status=404)
    return page_no


def right_to_left(text: str) -> bool:
    """Whether ``text`` holds a letter of a right-to-left script (Hebrew, Arabic...): the
    writers of steps 04, 05 and 07 lay letters left to right, unshaped, and MuPDF reads a
    right-to-left run back in another order, so such a text is refused before any write."""
    return any(unicodedata.bidirectional(c) in ("R", "AL") for c in text)


def check_text(text) -> str:
    if not isinstance(text, str):
        raise _refuse("textedit_bad_request", "text must be a string")
    if len(text) > MAX_TEXT:
        raise _refuse("textedit_text_too_long", f"text longer than {MAX_TEXT} characters",
                      max_length=MAX_TEXT)
    for c in text:
        if unicodedata.category(c) in _REFUSED_CATEGORIES:
            raise _refuse("textedit_control_char", f"refused character U+{ord(c):04X}")
    if right_to_left(text):
        raise _refuse("textedit_right_to_left", "a right-to-left text cannot be written")
    return text


# ---- engine API for step 05 ------------------------------------------------------

def erase(page: pymupdf.Page, rect, images: int = pymupdf.PDF_REDACT_IMAGE_NONE,
          graphics: int = pymupdf.PDF_REDACT_LINE_ART_NONE, fill=False) -> None:
    """Remove every character whose box touches ``rect`` (see the module contract).

    MuPDF 1.28 moves the rest of a line back when the removed characters follow
    kept ones in the same string: it splits the string and forgets the advance of
    the first removed glyph. When some baseline keeps letters after the removed
    ones, the content streams are first normalised by a redaction that removes
    nothing; the streams of the real redaction are compared to them, and in the
    part that changed the missing adjustment is put back at the split (a number
    of a TJ array, or a ``[n]TJ`` between two strings), each try checked on every
    letter of the baseline read again (``_fix_shift``). A shift that cannot be corrected raises
    ``RuntimeError`` (inside ``document.apply``, the document is then restored).
    """
    rect = pymupdf.Rect(rect)
    if any(True for _a in page.annots(types=[pymupdf.PDF_ANNOT_REDACT])):
        # apply_redactions would apply it too, removing what the user only marked.
        raise RuntimeError("the page has a redaction annotation not applied yet")
    links = _link_objects(page)
    runs = _runs(page, rect)
    before = _normalize(page) if runs else None
    _redact_annot(page, rect, fill=False)
    page.apply_redactions(images=images, graphics=graphics,
                          text=pymupdf.PDF_REDACT_TEXT_REMOVE)
    if fill is not False and fill is not None:
        _paint(page, rect, fill)
    _restore_links(page, links)
    if runs:
        gaps = _changed_gaps(page, before)
        for run in runs:
            _fix_shift(page, run, gaps)


def _normalize(page: pymupdf.Page) -> dict:
    """Let MuPDF rewrite the content streams by a redaction that removes nothing;
    return them (``_streams``): a later redaction changes only what it removes."""
    _redact_annot(page, _nowhere(page), fill=False)
    page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE,
                          graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                          text=pymupdf.PDF_REDACT_TEXT_REMOVE)
    return _streams(page)


def _paint(page: pymupdf.Page, rect: pymupdf.Rect, fill) -> None:
    """Paint ``rect`` (unrotated page coordinates) with ``fill``, as the fill of a
    redaction (filled and stroked at 1 unit), placed by ``to_page`` like the redaction
    itself: PyMuPDF would place its own fill with the transform ``_redact_annot`` avoids.

    A colour of one (grey), three (RGB) or four (CMYK) components is painted in its
    own colour space, as the /IC of a redaction mark may hold any of them; any other
    count paints nothing, as ``add_redact_annot`` did with it.
    """
    values = _rgb(fill)
    operators = {1: ("g", "G"), 3: ("rg", "RG"), 4: ("k", "K")}.get(len(values))
    if operators is None:
        return
    r = pymupdf.Rect(rect) * ~page_space(page).to_page
    r.normalize()
    colour = " ".join(f"{v:.5f}" for v in values)
    _append_content(page, (f"q 1 w {colour} {operators[0]} {colour} {operators[1]} "
                           f"{r.x0:.4f} {r.y0:.4f} {r.width:.4f} {r.height:.4f} re B Q\n").encode("ascii"))


def _append_content(page: pymupdf.Page, content: bytes) -> None:
    """Append ``content`` as a new stream at the end of the /Contents of ``page``,
    the page content first wrapped in q/Q."""
    if not page.is_wrapped:
        page.wrap_contents()
    doc = page.parent
    xref = doc.get_new_xref()
    doc.update_object(xref, "<<>>")
    doc.update_stream(xref, content)
    kind, value = doc.xref_get_key(page.xref, "Contents")
    if kind == "array":
        inner = value.strip()[1:-1]
    elif kind == "xref":
        inner = value
    else:
        inner = ""
    doc.xref_set_key(page.xref, "Contents", f"[{inner} {xref} 0 R]")


def _redact_annot(page: pymupdf.Page, rect: pymupdf.Rect, fill) -> None:
    """A redaction annotation on ``rect`` (unrotated page coordinates, ``page_space``).

    ``add_redact_annot`` converts its rectangle with a transform of its own, which
    misses where the text lies on a rotated page whose CropBox goes beyond the
    MediaBox or that has a /UserUnit: the /Rect is written again from ``to_page``,
    the transform of the extraction and of ``write``.
    """
    annot = page.add_redact_annot(rect, fill=fill)
    r = pymupdf.Rect(rect) * ~page_space(page).to_page
    r.normalize()
    page.parent.xref_set_key(annot.xref, "Rect", f"[{r.x0:.4f} {r.y0:.4f} {r.x1:.4f} {r.y1:.4f}]")


def _link_objects(page: pymupdf.Page) -> dict:
    """xref -> PDF source of each link annotation in the /Annots of the page.

    Read from the PDF objects: ``page.get_links()`` keeps the list MuPDF loaded
    with the page, which neither a redaction nor ``_restore_links`` updates.
    """
    doc = page.parent
    return {x: doc.xref_object(x, compressed=True)
            for x, kind, _id in page.annot_xrefs() if kind == pymupdf.PDF_ANNOT_LINK}


def _restore_links(page: pymupdf.Page, links: dict) -> None:
    """Put back on the page the links of ``links`` that a redaction removed.

    MuPDF removes every link whose rectangle touches a redaction: the link object
    is written again as it was, under its own xref, at the end of /Annots.
    """
    doc = page.parent
    kept = {x for x, _k, _id in page.annot_xrefs()}
    missing = [x for x in links if x not in kept]
    if not missing:
        return
    refs = " ".join(f"{x} 0 R" for x, _k, _id in page.annot_xrefs())
    for xref in missing:
        doc.update_object(xref, links[xref])
        refs += f" {xref} 0 R"
    doc.xref_set_key(page.xref, "Annots", f"[{refs.strip()}]")


def _flat_chars(page: pymupdf.Page, blocks=None) -> list:
    """(char, line dir, size) of every character of the page (or of rawdict ``blocks``)."""
    out = []
    for block in _text(page, "rawdict")["blocks"] if blocks is None else blocks:
        for line in block.get("lines", []):
            d = tuple(line["dir"])
            for span in line["spans"]:
                for ch in span["chars"]:
                    out.append((ch, d, span["size"]))
    return out


def _nowhere(page: pymupdf.Page) -> pymupdf.Rect:
    """A rectangle above and left of the page and of every character: it touches nothing."""
    r = pymupdf.Rect(page_space(page).rect)
    for ch, _d, _s in _flat_chars(page):
        r |= pymupdf.Rect(ch["bbox"])
    return pymupdf.Rect(r.x0 - 20, r.y0 - 20, r.x0 - 10, r.y0 - 10)


def _streams(page: pymupdf.Page) -> dict:
    """xref -> data of the content streams of the page and of its form XObjects."""
    doc = page.parent
    xrefs = list(page.get_contents()) + [x[0] for x in page.get_xobjects()]
    return {x: doc.xref_stream(x) or b"" for x in dict.fromkeys(xrefs)}


# Every redaction appends an empty "q Q": not part of the change.
_TRAILING_EMPTY = re.compile(rb"(?:\s*q\s+Q)*\s*$")
# A split between two strings, where MuPDF may have lost an advance: inside a TJ
# array (optional number between the strings), or between two text showing
# operators ("(a)Tj (b)Tj", "(a)Tj [(b)]TJ").
_ARRAY_GAP = re.compile(rb"(?<=[)>])\s*(-?(?:\d+\.?\d*|\.\d+))?\s*(?=[(<])")
_OPERATOR_GAP = re.compile(rb"(?<=[)>])\]?\s*T[jJ]\s*(?=\[?\s*[(<])")


def _core(data: bytes) -> bytes:
    return data[:_TRAILING_EMPTY.search(data).start()]


def _changed_gaps(page: pymupdf.Page, before: dict) -> list:
    """Splits lying in the part of each stream the redaction changed.

    Each stream after the redaction is paired with the stream before it that
    shares the longest common start and end; the changed part lies between them.
    A gap is ``(xref, start, end, kind)``: ``array`` (the number between two
    strings of a TJ, or the empty place for one) or ``operator`` (where a ``[n]TJ``
    goes before the next string).
    """
    olds = [_core(d) for d in before.values()]
    gaps = []
    for xref, data in _streams(page).items():
        new = _core(data)
        if new in olds:
            continue
        best = None
        for old in olds:
            n = min(len(old), len(new))
            p = next((i for i in range(n) if old[i] != new[i]), n)
            s = next((i for i in range(n - p) if old[-1 - i] != new[-1 - i]), n - p)
            if best is None or p + s > best[0] + best[1]:
                best = (p, s)
        p, s = best if best else (0, 0)
        lo, hi = p - 1, len(new) - s + 1
        for kind, pattern in (("array", _ARRAY_GAP), ("operator", _OPERATOR_GAP)):
            for m in pattern.finditer(new):
                if m.start() <= hi and m.end() >= lo:
                    gaps.append((xref, m.start(), m.end(), kind))
    return gaps


def _on_baseline(chars: list, run: dict) -> list:
    """The characters of ``chars`` (as ``_flat_chars``) on the baseline of ``run``, in
    their order of extraction; spaces are left out (the extraction drops overlapping ones)."""
    d = run["dir"]
    return [ch for ch, cd, _s in chars if not _is_space(ch["c"])
            and all(abs(p - q) <= _AXIS_TOLERANCE for p, q in zip(cd, d))
            and abs(_across(d, *ch["origin"]) - run["base"]) <= 0.25 * run["size"]]


def _baseline(chars: list, run: dict) -> list:
    """(letter, place along the line) of ``chars`` on the baseline of ``run``, in
    writing order; spaces are left out (the extraction drops overlapping ones)."""
    d = run["dir"]
    return sorted(((ch["c"], _along(d, *ch["origin"])) for ch in _on_baseline(chars, run)),
                  key=lambda letter: letter[1])


def _touches(bbox, rect: pymupdf.Rect) -> bool:
    """Whether the box ``bbox`` of a character touches ``rect``. A box without width or height
    (the letters of an /ActualText longer than the text drawn, a glyph without advance) never
    intersects anything, yet MuPDF removes its character when it lies in ``rect`` (B11 of step 51):
    it touches when it lies on or inside ``rect``."""
    box = pymupdf.Rect(bbox)
    if not box.is_empty:
        return box.intersects(rect)
    return box.x0 <= rect.x1 and box.x1 >= rect.x0 and box.y0 <= rect.y1 and box.y1 >= rect.y0


def _runs(page: pymupdf.Page, rect: pymupdf.Rect) -> list:
    """The baselines where ``rect`` touches a character with a letter after it on the
    same baseline, in whatever content stream (an earlier correction is a letter too).

    Each keeps its letters before the redaction: MuPDF removes letters (fewer
    than ``rect`` touches, its glyph boxes being tighter) but never reorders them.
    """
    runs = []
    blocks = _text(page, "rawdict")["blocks"]
    flat = _flat_chars(page, blocks)
    for block in blocks:
        for line in block.get("lines", []):
            d = tuple(line["dir"])
            hit = [(ch, span["size"]) for span in line["spans"] for ch in span["chars"]
                   if _touches(ch["bbox"], rect)]
            if not hit:
                continue
            first, size = hit[0]
            run = {"dir": d, "size": size, "base": _across(d, *first["origin"])}
            run["letters"] = _baseline(flat, run)
            # (letter, place, touched) in the order of extraction, which is the order of
            # the content streams: MuPDF removes some of the letters ``rect`` touches
            # (its glyph boxes are tighter), never another, and keeps the order of the rest
            run["drawn"] = [(ch["c"], _along(d, *ch["origin"]), _touches(ch["bbox"], rect))
                            for ch in _on_baseline(flat, run)]
            last = max(_along(d, *ch["origin"]) for ch, _s in hit)
            if any(place > last + 0.01 for _c, place in run["letters"]):
                runs.append(run)
    return runs


def _moved(after: list, run: dict) -> dict | None:
    """Old place -> how far back (negative: forward) it moved, of each letter of the
    baseline of ``run`` that the redaction kept.

    Every letter is a neighbour alike, whatever stream draws it. Letters are paired
    in their order of drawing, never by the nearness of a same letter nor by their
    place (MuPDF moves letters of a stream back past those of a later stream): the
    redaction changes neither the order nor the number of the kept letters, so the
    k-th letter drawn after it is the k-th drawn before it, once the removed ones are
    left out. The removed letters are among those the rectangle touched; the
    letters kept must read the same text as the letters after. A text that
    differs, or two ways of leaving letters out that pair them differently:
    ``None``, never a guess.
    """
    old = run["drawn"]
    new = [(ch["c"], _along(run["dir"], *ch["origin"])) for ch in _on_baseline(after, run)]
    n, m = len(old), len(new)
    if m > n:
        return None
    # ways[i][k]: number (capped at 2) of ways to pair old[i:] with new[k:]
    ways = [[0] * (m + 1) for _ in range(n + 1)]
    ways[n][m] = 1
    for i in range(n - 1, -1, -1):
        c, _p, touched = old[i]
        for k in range(m, -1, -1):
            w = ways[i + 1][k] if touched else 0
            if k < m and new[k][0] == c:
                w += ways[i + 1][k + 1]
            ways[i][k] = min(w, 2)
    if ways[0][0] != 1:
        return None
    moved, k = {}, 0
    for i, (c, place, _t) in enumerate(old):
        if k < m and new[k][0] == c and ways[i + 1][k + 1]:
            moved[place] = place - new[k][1]
            k += 1
    return moved


def _rgb(color) -> tuple:
    if isinstance(color, str):
        v = int(color.lstrip("#"), 16)
        return pymupdf.sRGB_to_pdf(v)
    return tuple(float(c) for c in color)


_SPACE = fonts.FontPlan("base14", "Helvetica", "", False, code="helv", font=pymupdf.Font("helv"))


def _gap_before(page: pymupdf.Page, origin, d: tuple, size: float) -> float | None:
    """Gap from the end of the last letter before ``origin`` on its baseline (0 if they
    overlap), or None when there is none closer than ``size``: MuPDF separates two
    words further apart by their distance alone."""
    run = {"dir": d, "size": size, "base": _across(d, *origin)}
    start = _along(d, *origin)
    ends = [_extent(d, ch["bbox"])[1] for ch, _d, _s in _flat_chars(page)
            if _baseline([(ch, _d, _s)], run) and _along(d, *ch["origin"]) < start - 0.01]
    if not ends or start - max(ends) >= size:
        return None
    return max(start - max(ends), 0.0)


def write(page: pymupdf.Page, origin, text: str, size: float, color, direction=(1, 0),
          font: fonts.FontPlan | None = None, scale: float = 1.0) -> fonts.FontPlan:
    """Write ``text`` at ``origin`` (see the module contract); return the font plan used.
    ``scale`` is the horizontal scaling (``Tz`` / 100) the text is written with."""
    plan = font or fonts.choose(page, text)
    if not text:
        return plan
    resource = fonts.install(page, plan)
    to_pdf = ~page_space(page).to_page
    o = pymupdf.Point(origin) * to_pdf
    # direction in PDF space (y up), then the text matrix of that direction.
    u = pymupdf.Point(direction[0], direction[1]) * to_pdf - pymupdf.Point(0, 0) * to_pdf
    length = math.hypot(u.x, u.y) or 1.0
    ux, uy = u.x / length, u.y / length
    r, g, b = _rgb(color)
    # A word just before on the baseline: the extraction reads this text glued to
    # it when the gap is under 0.15 of the size and this text comes next in the
    # content. A real space (Helvetica, invisible) closes the gap, then the text
    # starts at ``origin``, as in a file whose words a space character separates.
    gap = _gap_before(page, origin, direction, size)
    space = ""
    if gap is not None:
        space_font = fonts.install(page, _SPACE)
        o = pymupdf.Point(origin[0] - gap * direction[0], origin[1] - gap * direction[1]) * to_pdf
        back = (_SPACE.width(" ", size) * scale - gap) * 1000 / (size * scale)
        space = f"/{space_font} {size:.4f} Tf [( ) {back:.4f}] TJ "
    content = (
        f"q BT 0 Tr 0 Tc 0 Tw {100 * scale:.4f} Tz 0 Ts "
        f"{r:.5f} {g:.5f} {b:.5f} rg "
        f"{ux:.6f} {uy:.6f} {-uy:.6f} {ux:.6f} {o.x:.4f} {o.y:.4f} Tm "
        f"{space}/{resource} {size:.4f} Tf <{plan.encode(text)}> Tj ET Q\n"
    ).encode("ascii")
    _append_content(page, content)
    return plan


# ---- writing where the old text was drawn -------------------------------------

_TOKEN = re.compile(rb"""(?P<ws>\s+)|(?P<comment>%[^\r\n]*)|(?P<string>\()|(?P<dict><<|>>)
    |(?P<hex><[0-9A-Fa-f\s]*>)|(?P<array>[\[\]])|(?P<name>/[^\s/\[\]()<>{}%]*)
    |(?P<number>[-+]?(?:\d+\.?\d*|\.\d+)(?![^\s/\[\]()<>{}%]))|(?P<op>[^\s/\[\]()<>{}%]+)|(?P<other>.)""",
    re.X | re.S)


def _tokens(data: bytes) -> list:
    """(kind, start, end) of the tokens of a content stream, up to an inline image."""
    out, pos, n = [], 0, len(data)
    while pos < n:
        m = _TOKEN.match(data, pos)
        kind, end = m.lastgroup, m.end()
        if kind == "string":
            depth, end = 1, pos + 1
            while end < n and depth:
                c = data[end]
                end += 2 if c == 0x5C else 1
                depth += (c == 0x28) - (c == 0x29) if c != 0x5C else 0
        if kind == "op" and data[pos:end] == b"ID":
            break
        if kind not in ("ws", "comment"):
            out.append((kind, pos, end))
        pos = end
    return out


def _write_in_place(page: pymupdf.Page, before: dict, origin, d: tuple, text: str,
                    size: float, old_size: float, plan: fonts.FontPlan, scale: float = 1.0) -> bool:
    """Write ``text`` inside the ``TJ`` that drew the erased text, where it was drawn.

    ``write`` appends a stream at the end of the page: the extraction in drawing order
    (copy, ``search_for``) then reads the new text after every other line, and a line
    corrected no longer reads whole. Here the stream the redaction changed (compared
    to ``before``, its streams once normalised by ``_normalize``) is cut in the ``TJ``
    array where it starts to differ, after the last string kept before the erased
    text: ``] TJ /new size Tf <codes> Tj /old size Tf [n`` follows, ``n`` the advance
    left by the erased text less that of the new one, so the rest of the line keeps
    its place. The text keeps the colour, matrix and state of the old one. Returns
    False, the stream untouched, when the stream has no such ``TJ`` or the letters
    are not read at their place afterwards (then ``write`` is used).
    """
    doc = page.parent
    olds = [_core(x) for x in before.values()]
    changed = [x for x in page.get_contents() if _core(doc.xref_stream(x) or b"") not in olds]
    if len(changed) != 1 or not olds:
        return False
    xref = changed[0]
    data = doc.xref_stream(xref)
    new = _core(data)

    def prefix(old: bytes) -> int:
        n = min(len(old), len(new))
        return next((i for i in range(n) if old[i] != new[i]), n)

    p = max(prefix(old) for old in olds)
    toks = _tokens(data)
    text_of = lambda k: data[toks[k][1]:toks[k][2]]  # noqa: E731

    def array_end(k: int):
        j = next((j for j in range(k + 1, len(toks)) if toks[j][0] not in ("string", "hex", "number")), None)
        ok = j is not None and text_of(j) == b"]" and j + 1 < len(toks) and text_of(j + 1) == b"TJ"
        return j if ok else None

    opened = [k for k, t in enumerate(toks) if t[1] < p and text_of(k) == b"["]
    k = opened[-1] if opened else None
    inside = k is not None and array_end(k) is not None and toks[array_end(k)][2] >= p
    if not inside:
        # the erased text began the array (MuPDF moved the start of its line): the
        # first array after the change, no text drawn in between
        k = next((j for j, t in enumerate(toks) if t[1] >= p and text_of(j) == b"["), None)
        if k is None or array_end(k) is None:
            return False
        if any(toks[j][1] >= p and text_of(j) in (b"BT", b"ET", b"Tj", b"TJ", b"'", b'"') for j in range(k)):
            return False
    font = None
    for j in range(k - 1, 1, -1):
        if text_of(j) == b"BT":
            break
        if text_of(j) == b"Tf" and toks[j - 2][0] == "name" and toks[j - 1][0] == "number":
            font = (text_of(j - 2).decode("latin-1"), float(text_of(j - 1)))
            break
    if font is None or font[1] <= 0 or old_size <= 0:
        return False
    run = {"dir": d, "size": old_size, "base": _across(d, *origin)}
    start = _along(d, *origin)
    amount = plan.width(text, size) * 1000 / old_size
    # a place on the page in thousandths of text space: the scaling ``Tz`` in force
    # (``scale``) widens the advance of the adjustments as that of the letters
    unit = old_size * scale
    lead = 0.0
    if inside:
        kept = [j for j in range(k + 1, array_end(k)) if toks[j][0] in ("string", "hex") and toks[j][1] < p]
        at = kept[-1] if kept else k
        cut = cut_end = toks[at][2]
        if at + 1 < array_end(k) and toks[at + 1][0] == "number":
            amount, cut_end = amount + float(text_of(at + 1)), toks[at + 1][2]
    else:
        cut = cut_end = toks[k][1]
        # back from where the array starts drawing (its first glyph) to ``origin``
        drawn = [_along(d, *ch["origin"]) for ch, cd, _s in _flat_chars(page)
                 if all(abs(a - b) <= _AXIS_TOLERANCE for a, b in zip(cd, d))
                 and abs(_across(d, *ch["origin"]) - run["base"]) <= 0.25 * old_size
                 and _along(d, *ch["origin"]) >= start - 0.01]
        if not drawn:
            return False
        lead = (min(drawn) - start) * 1000 / unit
        amount -= lead
    # sizes in the text space of the matrix in force (Tf 6 under a matrix that doubles: 12 pt)
    tf = size * font[1] / old_size
    resource = fonts.install(page, plan)
    read = plan.read(text)
    first = next((i for i, c in enumerate(read) if not _is_space(c)), None)
    if first is None:
        return False
    mine = (read[first], start + plan.width(text[:first], size) * scale)
    # the first letter of the rest of the line, at its place before the new text
    rest = [(c, a) for c, a in _baseline(_flat_chars(page), run) if a > start + 0.01][:1]

    def place(c0: str, a0: float):
        now = [a for c, a in _baseline(_flat_chars(page), run) if c == c0 and abs(a - a0) < old_size]
        return min(now, key=lambda a: abs(a - a0)) - a0 if now else None

    for _try in range(3):
        core = (f"[{lead:.4f}] TJ /{resource} {tf:.4f} Tf <{plan.encode(text)}> Tj "
                f"{font[0]} {font[1]:.4f} Tf [{amount:.4f}").encode("ascii")
        mid = b"] TJ " + core + b" " if inside else core + b"] TJ "
        doc.update_stream(xref, data[:cut] + mid + data[cut_end:])
        # the advance the file gives the glyphs (widths rounded in /W, the advance
        # of the erased text) may differ from the measured one: each is put back
        ours = place(*mine)
        theirs = place(*rest[0]) if rest else ours
        if ours is None or theirs is None:
            break
        if abs(ours) < 1e-3 and abs(theirs) < 1e-3:
            break
        lead += ours * 1000 / unit
        amount += (theirs - ours) * 1000 / unit
    if (ours is not None and theirs is not None and abs(ours) < 0.01 and abs(theirs) < 0.01
            and _placed(page, origin, d, text, size, plan, scale)):
        return True
    doc.update_stream(xref, data)
    return False


def _placed(page: pymupdf.Page, origin, d: tuple, text: str, size: float,
            plan: fonts.FontPlan, scale: float = 1.0) -> bool:
    """Whether the letters of ``text`` (blanks aside) are read on the baseline of
    ``origin``, in order, the first at its place, within the advance of ``text``."""
    start = _along(d, *origin)
    width = plan.width(text, size) * scale
    run = {"dir": d, "size": size, "base": _across(d, *origin)}
    got = [(c, a) for c, a in _baseline(_flat_chars(page), run) if start - 0.2 <= a < start + width - 0.01]
    read = plan.read(text)
    want = [c for c in read if not _is_space(c)]
    if not want or [c for c, _a in got] != want:
        return False
    first = next(i for i, c in enumerate(read) if not _is_space(c))
    return abs(got[0][1] - (start + plan.width(text[:first], size) * scale)) <= 0.2


# ---- the correction ---------------------------------------------------------

def _band(sel: Selection) -> pymupdf.Rect:
    """A rectangle tight on the selected characters, touching no neighbour."""
    d = sel.dir
    chars = sel.chars()
    size = sel.size
    first, last = chars[0], chars[-1]
    a0 = _extent(d, first["bbox"])
    a1 = _extent(d, last["bbox"])
    inset0 = min(0.25 * (a0[1] - a0[0]), 0.2 * size)
    inset1 = min(0.25 * (a1[1] - a1[0]), 0.2 * size)
    start, end = a0[0] + inset0, a1[1] - inset1
    base = _across(d, *sel.origin)
    return _box(d, start, end, base - 0.6 * size, base + 0.05 * size)


def _box(d: tuple, a0: float, a1: float, c0: float, c1: float) -> pymupdf.Rect:
    """The page rectangle of the place ``a0..a1`` along ``d`` and ``c0..c1`` across it."""
    # back from (along, across) to page coordinates: p = along * d + across * n
    n = (-d[1], d[0])
    pts = [pymupdf.Point(a * d[0] + c * n[0], a * d[1] + c * n[1])
           for a in (a0, a1) for c in (c0, c1)]
    r = pymupdf.Rect(pts[0], pts[0])
    for p in pts[1:]:
        r |= p
    return r


_INK_ZOOM = 4


def _letter_boxes(origin, d: tuple, text: str, size: float, plan: fonts.FontPlan,
                  scale: float = 1.0) -> list:
    """(letter, page rectangle) of each letter of ``text`` but blanks, as ``write`` places
    them: the middle of its advance, from a size above the baseline to under it."""
    start, base = _along(d, *origin), _across(d, *origin)
    out = []
    a0 = start
    # widths add up letter by letter (no kerning): never ``text[:i]`` measured again
    # for each letter, which made a long word cost the square of its length
    for c in text:
        w = plan.width(c, size) * scale
        if not (_is_space(c) or w < 0.05):
            out.append((c, _box(d, a0 + 0.15 * w, a0 + 0.85 * w, base - size, base + 0.3 * size)))
        a0 += w
    return out


def _render(page: pymupdf.Page, clip: pymupdf.Rect) -> pymupdf.Pixmap:
    """Grey rendering of ``clip`` (unrotated page coordinates), annotations left out."""
    return page.get_pixmap(clip=page_space(page).shown(clip), matrix=pymupdf.Matrix(_INK_ZOOM, _INK_ZOOM),
                           colorspace=pymupdf.csGRAY, alpha=False, annots=False)


def _inked(page: pymupdf.Page, before: pymupdf.Pixmap, after: pymupdf.Pixmap,
           rect: pymupdf.Rect) -> bool:
    """Whether some pixel of ``rect`` changed from ``before`` to ``after``."""
    box = (page_space(page).shown(rect) * pymupdf.Matrix(_INK_ZOOM, _INK_ZOOM)).irect & after.irect
    if box.is_empty or before.irect != after.irect:
        return False
    a, b, stride = before.samples, after.samples, after.stride
    for y in range(box.y0, box.y1):
        row = (y - after.y) * stride
        lo, hi = row + box.x0 - after.x, row + box.x1 - after.x
        if a[lo:hi] != b[lo:hi]:
            return True
    return False


def _page_objects(page: pymupdf.Page) -> list:
    """What a correction must leave as it is: annotations, links and form fields."""
    def rounded(v):
        if isinstance(v, (pymupdf.Rect, pymupdf.Point)):
            return tuple(round(x, 2) for x in v)
        return v
    out = []
    for a in page.annots():
        out.append(("annot", a.type[1], rounded(a.rect), tuple(sorted(a.info.items()))))
    for source in _link_objects(page).values():
        out.append(("link", source))
    for w in page.widgets():
        out.append(("field", w.field_name, w.field_type, rounded(w.rect), str(w.field_value)))
    return sorted(out, key=repr)


_WORD_GAP = 0.2  # of the font size, above the 0.15 at which MuPDF splits two words


def _room(sel: Selection) -> float:
    """Room along the line: from the start of the old text to the next word or the page edge.

    Before a next word, the room keeps a gap: text written up to the neighbour is
    read glued to it as one word, by the extraction, the search and the neighbour
    check of a later correction. MuPDF splits two words from a gap of 0.15 of the
    size (measured on MuPDF 1.28.6): the gap kept is ``_WORD_GAP`` of the size,
    or the gap the old text left when it is smaller. The start is that of the old
    text, so the gap to the previous word stays too.
    """
    d = sel.dir
    start = _along(d, *sel.origin)
    end_sel = max(_extent(d, w.rect)[1] for w in sel.words)
    chosen = set(sel.indices)
    nexts = [(_extent(d, w.rect)[0], w.span["size"]) for i, w in enumerate(sel.all_words)
             if i not in chosen and _same_line(sel.first, w) and _extent(d, w.rect)[0] >= end_sel - 0.01]
    if nexts:
        nxt, nxt_size = min(nexts)
        gap = min(max(nxt - end_sel, 0.0), _WORD_GAP * max(sel.size, nxt_size))
        return nxt - gap - start
    page_rect = page_space(sel.page).rect
    edge = max(_along(d, x, y) for x in (page_rect.x0, page_rect.x1) for y in (page_rect.y0, page_rect.y1))
    return edge - start


def _patched(data: bytes, gap: tuple, amount: float) -> bytes:
    """``data`` with ``amount`` (thousandths of text space) added at ``gap``."""
    _xref, start, end, kind = gap
    if kind == "operator":
        return data[:end] + f"[{amount:.4f}]TJ ".encode() + data[end:]
    m = _ARRAY_GAP.match(data, start)
    value = float(m.group(1)) if m.group(1) else 0.0
    return data[:start] + f" {value + amount:.4f}".encode() + data[end:]


def _fix_shift(page: pymupdf.Page, run: dict, gaps: list) -> None:
    """Put back the advance MuPDF lost before the letters of the line of ``run``.

    While some kept letter of the baseline is away from its place (``_moved``),
    the first of them gives the shift: each gap of the changed part is tried, the
    adjustment added there, and kept if that letter comes back to its place (a
    second try scales it, for a horizontal scaling ``Tz``), no letter in place
    moves, and the page keeps as many letters (the gap was no split inside a
    string; spaces are not counted, the extraction drops a space that overlaps
    another); otherwise the stream is put back and the next gap is tried. No gap
    works, or letters that do not line up: ``RuntimeError``.
    """
    doc = page.parent

    def state():
        chars = _flat_chars(page)
        moved = _moved(chars, run)
        away = None if moved is None else {p: s for p, s in moved.items() if abs(s) > 0.05}
        return sum(1 for ch, _d, _s in chars if not _is_space(ch["c"])), away

    def attempt(gap, place, shift, away):
        """The letters still away once ``gap`` puts ``place`` back, or None (stream restored)."""
        xref = gap[0]
        data = doc.xref_stream(xref)
        amount = -shift * 1000 / run["size"]
        for _try in range(2):
            fixed = _patched(data, gap, amount)
            doc.update_stream(xref, fixed)
            n, after = state()
            if n != count or after is None or not set(after) <= set(away):
                break
            if place not in after:
                # the other gaps of this stream after this one move with the patch
                delta = len(fixed) - len(data)
                gaps[:] = [g if g[0] != xref or g[1] < gap[2] else (g[0], g[1] + delta, g[2] + delta, g[3])
                           for g in gaps if g != gap]
                return after
            rest = after[place]
            if abs(shift - rest) < 1e-6:
                break
            amount = amount * shift / (shift - rest)
        doc.update_stream(xref, data)
        return None

    count, away = state()
    if away is None:
        raise RuntimeError("the rest of the line cannot be found after the redaction")
    while away:
        place = min(away)
        shift = away[place]
        after = next((a for a in (attempt(g, place, shift, away) for g in list(gaps)) if a is not None),
                     None)
        if after is None:
            raise RuntimeError(f"the rest of the line moved by {shift:.2f} pt and could not be put back")
        away = after


def _norm_text(s: str) -> str:
    return " ".join(s.replace("\xa0", " ").split())


def locate(page_no, points) -> dict:
    """The word (or the words of one line between two points) under ``points``."""
    pts = check_points(points)
    with document.locked() as doc:
        check_page(doc, page_no)
        return _describe(_select(doc[page_no], pts))


def replace(page_no, points, text, revision=None) -> dict:
    """Replace the selection under ``points`` by ``text`` as one undoable operation."""
    pts = check_points(points)
    text = check_text(text)
    with document.locked() as doc:
        current = document.info()["revision"]
        if isinstance(revision, bool) or not isinstance(revision, int):
            raise _refuse("textedit_bad_request", "revision must be an integer")
        if revision != current:
            raise _refuse("textedit_stale", "the document changed since the word was chosen",
                          status=409)
        check_page(doc, page_no)
        page = doc[page_no]
        sel = _select(page, pts)
        if any(True for _a in page.annots(types=[pymupdf.PDF_ANNOT_REDACT])):
            raise _refuse("textedit_pending_redaction",
                          "the page has a redaction annotation not applied yet", status=409)
        original = _describe(sel)
        size, scale = sel.size, sel.scale
        plan = fonts.choose(page, text, sel.span) if text else None
        new_size = size
        if text:
            room = _room(sel)
            width = plan.width(text, size) * scale
            # 0.05 pt: the glyph boxes the room is read from are rounded floats;
            # a text as wide as the old one must not be reduced by 0.01.
            if width > room + 0.05:
                new_size = math.floor(size * room / width * 100) / 100
                if new_size < size / 2:
                    raise _refuse("textedit_too_long",
                                  f"text does not fit even at half size ({width:.1f} > {room:.1f})",
                                  size=round(size, 2), min_size=round(size / 2, 2))
        band = _band(sel)
        old_words = [(w.text, pymupdf.Rect(w.rect)) for i, w in enumerate(sel.all_words)
                     if i not in set(sel.indices)]
        origin, color, direction = sel.origin, sel.span["color"], sel.dir

        def run(d: pymupdf.Document) -> None:
            p = d[page_no]
            objects = _page_objects(p)
            streams = _normalize(p) if text else None
            erase(p, band)
            if _text(p, clip=band).strip():
                raise RuntimeError("the old text is still in the corrected rectangle")
            if text:
                letters = _letter_boxes(origin, direction, text, new_size, plan, scale)
                clip = None
                for _c, r in letters:
                    clip = r if clip is None else clip | r
                ink = _render(p, clip) if clip else None
                # in the TJ of the old text, so that its line reads whole in drawing order
                if not _write_in_place(p, streams, origin, direction, text, new_size, size, plan, scale):
                    write(p, origin, text, new_size, pymupdf.sRGB_to_pdf(color), direction, plan, scale)
                # get_text reads the ToUnicode table, not the drawing: each letter
                # must also change the pixels of its place (no empty glyph).
                if clip:
                    after_ink = _render(p, clip)
                    blank = [c for c, r in letters if not _inked(p, ink, after_ink, r)]
                    if blank:
                        raise RuntimeError(f"letters drawn as nothing: {''.join(blank)!r}")
            if _page_objects(p) != objects:
                raise RuntimeError("an annotation, a link or a form field changed")
            # Nothing else moved: every other word keeps its text and rectangle.
            after = [(w.text, w.rect) for w in page_words(p)]
            for t, r in old_words:
                if not any(t == t2 and all(abs(a - b) <= 0.1 for a, b in zip(r, r2))
                           for t2, r2 in after):
                    raise RuntimeError(f"neighbour word {t!r} changed")
            if text and _norm_text(plan.read(text)) not in _norm_text(_text(p)):
                raise RuntimeError("the new text cannot be read back")

        document.apply("textedit", run, label=LABEL)
        return {
            "info": document.info(),
            "old": original,
            "text": text,
            "size": round(new_size, 2),
            "original_size": round(size, 2),
            "reduced": new_size < size,
            "font": plan.name if plan else original["font"],
            "original_font": original["font"],
            "substituted": bool(plan and plan.substituted),
        }
