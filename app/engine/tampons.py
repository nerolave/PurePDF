"""Stamps of step 53: one text laid at the same place on a range of pages.

A stamp is a page number (« 3 », « 3 / 12 », « Page 3 sur 12 », first number chosen),
a free header or footer, the mention « Copie », « Reçu le » followed by the date of the
day, or a free text. It goes to one of six places of the page as shown (top or bottom;
left, centre, right) at a margin from the edge shown, in a font, a size and a colour.

* ``check(spec)``: the settings, bounded, or a ``DocumentError`` of a ``stamp_...`` code.
* ``stamp(spec, pages, revision)``: lay the stamp on ``pages`` (0 based, ``None``: every
  page) of the open document, in ONE ``document.apply`` (one step of undo). A page too
  small for the text at its margin is skipped and named in the reply (``skipped``, numbers
  from 1); when no page can take it, nothing changes (``stamp_no_page_fits``).
* ``preview(spec, page, pages, zoom, revision)``: the PNG of one page with the stamp,
  drawn on a one-page copy taken from a copy of the document made once per revision
  (``document.copy_of``, B10); the open document, its revision, its « modified » state and
  its history are left as they are.

The drawing follows ``structure._draw_watermark``: the resources and /Contents of each
page made its own, one content stream added after the page's own (wrapped in q/Q), real
text in a font installed by ``fonts.install`` (an embedded file with its ``ToUnicode``
table, so the text reads back and can be searched). One font plan serves the whole
stamping: MuPDF keeps one font object per font file in a document, every page refers to it.
The number of a page is ``first`` plus its rank in the range; the total of « 3 / 12 » is
the last number laid (``first`` plus the count of pages of the range, minus one).
"""

from __future__ import annotations

import datetime
import math
import re

import pymupdf

from app.engine import document, fonts
from app.engine.document import DocumentError
from app.engine.pages import _check_revision, check_pages
from app.engine.structure import _box, _own_resources, own_contents

KINDS = ("number", "text", "copy", "received")
NUMBER_FORMATS = ("n", "n_total", "page_n_total")
PLACES = ("top-left", "top-center", "top-right", "bottom-left", "bottom-center", "bottom-right")
FONTS = {"sans": 0, "serif": fonts.FLAG_SERIF, "mono": fonts.FLAG_MONO}
MARGIN = (0, 144)  # points
SIZE = (6, 72)  # points
FIRST = (0, 99999)
MAX_TEXT = 200
MONTHS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
          "septembre", "octobre", "novembre", "décembre")


def _refuse(code: str, detail: str, **extra) -> DocumentError:
    return DocumentError(code, detail, status=422, **extra)


def _bounded(value, low: float, high: float, code: str, name: str, integer: bool = False):
    ok = (type(value) is int or (not integer and type(value) is float)) and value == value
    if not ok or not low <= value <= high:
        raise _refuse(code, f"{name} must be a number from {low} to {high}", low=low, high=high)
    return value


def _named(value, options) -> bool:
    """``value`` is one of the names ``options``: a text first (B07: a list or an object sent
    by a request is unhashable, ``in`` a dict raised a TypeError and the route a 500)."""
    return isinstance(value, str) and value in options


def french_date(day: datetime.date) -> str:
    """``day`` as « 29 novembre 2026 » (« 1er » for the first of the month)."""
    return f"{'1er' if day.day == 1 else day.day} {MONTHS[day.month - 1]} {day.year}"


def check(spec, today: datetime.date | None = None) -> dict:
    """The settings of a stamp, checked; ``today`` is the date of « Reçu le » (default: today)."""
    if not isinstance(spec, dict):
        raise _refuse("stamp_bad_request", "the stamp must be an object")
    kind = spec.get("kind")
    if not _named(kind, KINDS):
        raise _refuse("stamp_bad_kind", f"kind must be one of {', '.join(KINDS)}")
    fmt = spec.get("format", "n")
    if not _named(fmt, NUMBER_FORMATS):
        raise _refuse("stamp_bad_format", f"format must be one of {', '.join(NUMBER_FORMATS)}")
    first = _bounded(spec.get("first", 1), *FIRST, "stamp_bad_first", "first", integer=True)
    text = spec.get("text", "")
    if kind == "text":
        if (not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT
                or any(c in text for c in "\r\n\t")):
            raise _refuse("stamp_bad_text", f"the text must hold 1 to {MAX_TEXT} characters on one line",
                          max=MAX_TEXT)
        text = text.strip()
    place = spec.get("place", "bottom-center")
    if not _named(place, PLACES):
        raise _refuse("stamp_bad_place", f"place must be one of {', '.join(PLACES)}")
    margin = _bounded(spec.get("margin", 28), *MARGIN, "stamp_bad_margin", "margin")
    size = _bounded(spec.get("size", 10), *SIZE, "stamp_bad_size", "size")
    font = spec.get("font", "sans")
    if not _named(font, FONTS):
        raise _refuse("stamp_bad_font", f"font must be one of {', '.join(FONTS)}")
    color = spec.get("color", "#000000")
    if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        raise _refuse("stamp_bad_color", "color must be #rrggbb")
    day = today or datetime.date.today()
    return {"kind": kind, "format": fmt, "first": first, "text": text, "place": place,
            "margin": float(margin), "size": float(size), "font": font,
            "rgb": tuple(int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)),
            "date": french_date(day)}


def text_of(st: dict, rank: int, count: int) -> str:
    """The text laid on the page of rank ``rank`` (0 based) of a range of ``count`` pages."""
    kind = st["kind"]
    if kind == "copy":
        return "Copie"
    if kind == "received":
        return "Reçu le " + st["date"]
    if kind == "text":
        return st["text"]
    n, total = st["first"] + rank, st["first"] + count - 1
    if st["format"] == "n_total":
        return f"{n} / {total}"
    if st["format"] == "page_n_total":
        return f"Page {n} sur {total}"
    return str(n)


def _plan(st: dict, texts: list[str]) -> fonts.FontPlan:
    """One font plan for every text of the stamping (all their characters)."""
    chars = "".join(sorted(set("".join(texts))))
    # A standard font of the PDF first (Helvetica, Times, Courier): nothing embedded, a few
    # hundred bytes for the whole stamping, read back by its WinAnsi encoding. A character it
    # lacks (outside Windows 1252) takes the font file of the system (Arial...), embedded once.
    code = fonts.FAMILIES[fonts.family(FONTS[st["font"]])[0]][2][0]
    plan = fonts._base14_plan(code, chars, fonts._BASE14_NAMES[code].title(), "", True)
    if plan is None:
        try:
            plan = fonts.replacement(chars, FONTS[st["font"]])
        except DocumentError:
            plan = None
    if plan is None or plan.read(chars) != chars:
        raise _refuse("stamp_glyph", "a character of the text cannot be written")
    return plan


def _shown_area(page: pymupdf.Page) -> pymupdf.Rect:
    """The area the page shows, in its PDF space (y up): its CropBox within its MediaBox."""
    doc = page.parent
    media = pymupdf.Rect(_box(doc, page.xref, "MediaBox") or (0, 0, 612, 792)).normalize()
    crop = _box(doc, page.xref, "CropBox")
    area = pymupdf.Rect(crop).normalize() & media if crop else media
    return media if area.is_empty else area


def _to_pdf(area: pymupdf.Rect, rotation: int):
    """The map from the page as shown (origin top left, y down, turned) to its PDF space."""
    w, h = area.width, area.height

    def point(x: float, y: float) -> tuple[float, float]:
        if rotation == 90:
            u, v = y, h - x
        elif rotation == 180:
            u, v = w - x, h - y
        elif rotation == 270:
            u, v = w - y, x
        else:
            u, v = x, y
        return area.x0 + u, area.y1 - v

    return point


def _layout(page: pymupdf.Page, st: dict, plan: fonts.FontPlan, text: str) -> str | None:
    """The content stream that draws ``text`` (``{font}`` left for the resource name), or
    None when the page shown is too small for it at the margin asked."""
    area = _shown_area(page)
    rotation = page.rotation % 360
    shown_w, shown_h = (area.height, area.width) if rotation in (90, 270) else (area.width, area.height)
    size, margin = st["size"], st["margin"]
    width = plan.width(text, size)
    ascender, descender = plan.font.ascender, plan.font.descender
    height = (ascender - descender) * size
    if width + 2 * margin > shown_w or height + 2 * margin > shown_h:
        return None
    vertical, horizontal = st["place"].split("-")
    x = {"left": margin, "center": (shown_w - width) / 2, "right": shown_w - margin - width}[horizontal]
    y = margin + ascender * size if vertical == "top" else shown_h - margin + descender * size
    to_pdf = _to_pdf(area, rotation)
    ox, oy = to_pdf(x, y)
    ax, ay = to_pdf(x + 1, y)
    ux, uy = to_pdf(x, y - 1)
    r, g, b = st["rgb"]
    return (f"q {r:.4f} {g:.4f} {b:.4f} rg "
            f"{ax - ox:.6f} {ay - oy:.6f} {ux - ox:.6f} {uy - oy:.6f} {ox:.4f} {oy:.4f} cm "
            f"BT /{{font}} {size:.4f} Tf 0 0 Td <{plan.encode(text)}> Tj ET Q\n")


def _font_object(doc: pymupdf.Document, plan: fonts.FontPlan) -> int | None:
    """The one font object of a standard font for the whole stamping (``fonts.install``
    would write one per page); None for a font file, which MuPDF already shares."""
    if plan.kind != "base14":
        return None
    xref = doc.get_new_xref()
    doc.update_object(xref, f"<< /Type /Font /Subtype /Type1 /BaseFont "
                            f"/{fonts._BASE14_POSTSCRIPT[plan.code]} /Encoding /WinAnsiEncoding >>")
    return xref


def _draw(page: pymupdf.Page, plan: fonts.FontPlan, stream: str, font_xref: int | None) -> None:
    doc = page.parent
    _own_resources(page)
    if font_xref is None:
        name = fonts.install(page, plan)
    else:
        taken = {f[4] for f in page.get_fonts(full=True)}
        name = next(f"E53F{n}" for n in range(len(taken) + 1) if f"E53F{n}" not in taken)
        fonts._add_font_resource(page, name, font_xref)
    own_contents(page)
    page.wrap_contents()
    contents = page.get_contents()
    added = doc.get_new_xref()
    doc.update_object(added, "<<>>")
    doc.update_stream(added, stream.replace("{font}", name).encode("ascii"))
    doc.xref_set_key(page.xref, "Contents", "[" + " ".join(f"{x} 0 R" for x in [*contents, added]) + "]")


def _prepare(doc: pymupdf.Document, st: dict, selected: list[int]):
    texts = [text_of(st, rank, len(selected)) for rank in range(len(selected))]
    plan = _plan(st, texts)
    laid, skipped = [], []
    for n, text in zip(selected, texts):
        stream = _layout(doc[n], st, plan, text)
        if stream is None:
            skipped.append(n + 1)
        else:
            laid.append((n, stream))
    return plan, laid, skipped


def stamp(spec, pages=None, revision=None, today: datetime.date | None = None) -> dict:
    """Lay the stamp ``spec`` on ``pages`` (0 based, ``None``: every page): one step of undo."""
    st = check(spec, today)
    with document.locked() as d:
        _check_revision(revision)
        selected = check_pages(pages, d.page_count)
        plan, laid, skipped = _prepare(d, st, selected)
        if not laid:
            raise DocumentError("stamp_no_page_fits", "no page is large enough for the stamp",
                                status=409, skipped=skipped)

        def lay(doc: pymupdf.Document) -> None:
            font_xref = _font_object(doc, plan)
            for n, stream in laid:
                _draw(doc[n], plan, stream, font_xref)

        document.apply("stamp", lay, label="Numéros et tampons",
                       pages=document.own_pages(d, [n for n, _ in laid]))
    return {**document.info(), "stamped": len(laid), "skipped": skipped}


# revision -> a copy of the open document, the only source of the pages of the previews (B10)
_sources: dict[int, pymupdf.Document] = {}


def _drop_sources() -> None:
    """Hook of ``document.close`` (``document.on_close``), run in the hold of the document lock:
    the kept copy (decrypted when the PDF was protected) is closed with the document, and by
    the opening of another one, which calls ``close`` (B11)."""
    for source in _sources.values():
        source.close()
    _sources.clear()


document.on_close(_drop_sources)


def _one_page(doc: pymupdf.Document, page_no: int) -> pymupdf.Document:
    """A one-page document of the page ``page_no`` of the open document ``doc``, to draw on.

    Never ``insert_pdf(doc, ...)`` from the open document, which drops the /P key of the
    widgets of that page there (B09); never a whole ``document.copy_of`` at each preview, which
    held the lock for seconds on a heavy document (B10). The page comes from a copy of the
    document made once per revision (a revision never repeats in a process, across documents
    too), closed when the revision changes; only the one-page document is drawn on."""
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
    except Exception:
        one.close()
        raise
    return one


def preview(spec, page, pages=None, zoom=1.0, revision=None,
            today: datetime.date | None = None) -> dict:
    """PNG of page ``page`` (0 based) with the stamp, numbered as in the range ``pages``
    (the first number when the page is out of it): ``{png, fits, in_range}``, ``fits``
    False when the page is too small for the stamp. Nothing of the open document changes."""
    st = check(spec, today)
    # B07: a number, never a text nor a boolean that float() would read
    if type(zoom) not in (int, float) or zoom != zoom:
        raise DocumentError("bad_request", "zoom is not a number", status=422)
    zoom = min(max(zoom, document.THUMB_MIN_ZOOM), document.MAX_ZOOM)
    with document.locked() as d:
        _check_revision(revision)
        if type(page) is not int or not 0 <= page < d.page_count:
            raise DocumentError("no_such_page", f"no page {page!r}", status=404)
        selected = check_pages(pages, d.page_count)
        work = _one_page(d, page)
    try:
        rank = selected.index(page) if page in selected else 0
        text = text_of(st, rank, len(selected))
        plan = _plan(st, [text])
        shown = work[0]
        stream = _layout(shown, st, plan, text)
        if stream is not None:
            _draw(shown, plan, stream, _font_object(work, plan))
        area = abs(shown.rect.width * shown.rect.height) or 1
        if area * zoom * zoom > document.MAX_PIXELS:
            zoom = max(math.sqrt(document.MAX_PIXELS / area) * 0.999, document.THUMB_MIN_ZOOM)
        pix = shown.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
    finally:
        work.close()
    return {"png": document.png_bytes(pix), "fits": stream is not None, "in_range": page in selected}
