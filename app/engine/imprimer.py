"""The window « Imprimer »: the layout of the pages on the sheets, its preview, the printing itself.

One layout serves both: ``layout`` places the pages on the sides of the sheets, ``preview`` draws one
side of it as a small image, and the job sends the same sides to the printer. What the preview shows
is therefore what comes out.

Units: points (1/72 inch), the origin at the top left. A side is described as the reader holds it
(``size``: its width and height once turned, ``landscape``); the printer always receives a portrait
sheet, a landscape side being turned a quarter of a turn counterclockwise when it is drawn. Both
faces of a sheet turn the same way, so « long edge » and « short edge » mean what the driver means.
A printer that writes a file (« Microsoft Print to PDF ») receives it in landscape: it is read on a screen.

A side: ``{"paper": id, "size": [w, h], "area": [x0, y0, x1, y1], "landscape": bool, "places": [...],
"lines": [...], "label": [x, y, text] | None}``. ``area`` is what the printer can reach. A place:
``{"page": n, "scale": s, "turned": bool, "rect": [...], "clip": [...]}``: the whole page goes in
``rect``, only ``clip`` of it is drawn. Pages from ``count`` on are the sheets of comments
(``_notes_of``), added after those of the document.

The document is read under its lock. The job works on a copy of its bytes, in a child process
(``_call``): a driver is a piece of software of someone else, loaded in the process that calls it,
and rendering at 600 dots per inch would hold the images of the pages meanwhile. The child keeps the
job between two calls, one call per side, so that « Annuler » stops between two sides and nothing
of the sheets not yet sent comes out.
"""

from __future__ import annotations

import atexit
import base64
import html
import math
import os
import re
import tempfile
import threading
import time
import zipfile
from typing import Any

import pymupdf

from app import imprimante_windows as windows
from app.engine import annoter, document, selection
from app.engine.document import DocumentError

_mu = pymupdf.mupdf

MM = 72 / 25.4
MODES = ("size", "poster", "multiple", "booklet")
FITS = ("shrink", "fit", "actual", "custom")
ORDERS = ("horizontal", "horizontal_reversed", "vertical", "vertical_reversed")
COMMENTS = ("marks", "none", "numbered")
QUALITY = {"fine": 720, "normal": 300}   # the most dots per inch drawn, whatever the printer has
MAX_COPIES = 999
MAX_GRID = 10
MAX_SIDES = 20_000
MAX_POSTER = 400          # sheets of one page
GUTTER = 6.0              # points between two pages of a sheet
MARK = 14.0               # points kept around a tile for its marks and its label
SAME_PAPER = 4 * MM       # a page is « A4 » within that gap (209.5 x 296.7 mm)
PREVIEW_SIDE = 900        # pixels of the long side of a preview, at most
PALE = 225                # red, green and blue all above: the background of a scan, not something drawn
BAND = 1024               # rows of the printer drawn at once
SLICE = 64                # rows sent at once: a white slice is not sent


def _refuse(code: str, detail: str, status: int = 422, **data: Any) -> DocumentError:
    return DocumentError(code, detail, status=status, **data)


# ---- the settings ---------------------------------------------------------------------------

def _choice(raw: dict, key: str, allowed: tuple, default: str) -> str:
    value = raw.get(key, default)
    if not isinstance(value, str) or value not in allowed:
        raise _refuse("bad_request", f"{key} must be one of {allowed}")
    return value


def _flag(raw: dict, key: str, default: bool = False) -> bool:
    value = raw.get(key, default)
    if type(value) is not bool:
        raise _refuse("bad_request", f"{key} must be true or false")
    return value


def _within(raw: dict, key: str, low: float, high: float, default: float, whole: bool = False):
    value = raw.get(key, default)
    if type(value) not in ((int,) if whole else (int, float)) or not low <= value <= high:
        raise _refuse("print_bad_number", f"{key} must be a number from {low} to {high}", key=key,
                      low=low, high=high)
    return value


KEYS = {"printer", "revision", "pages", "subset", "reverse", "mode", "fit", "scale", "cols", "rows", "swap", "order",
        "border", "turn", "poster_scale", "overlap", "marks", "label", "faces", "binding", "orientation",
        "paper", "bin", "duplex", "copies", "collate", "gray", "light", "quality", "comments"}


def settings(raw: Any) -> dict:
    """The settings of the window, each one checked; what is absent takes its default."""
    if not isinstance(raw, dict) or not set(raw) <= KEYS:
        raise _refuse("bad_request", "the settings are not those of the window")
    printer = raw.get("printer")
    if not isinstance(printer, str) or not printer:
        raise _refuse("printer_unknown", "no printer named")
    pages = raw.get("pages")
    if pages is not None and (not isinstance(pages, list) or any(type(p) is not int for p in pages)):
        raise _refuse("bad_pages", "pages must be a list of page numbers")
    paper = raw.get("paper")
    if paper is not None and paper != "page" and type(paper) is not int:
        raise _refuse("bad_request", "paper must be an id of the printer or « page »")
    tray = raw.get("bin")
    if tray is not None and type(tray) is not int:
        raise _refuse("bad_request", "bin must be an id of the printer")
    revision = raw.get("revision")
    if revision is not None and type(revision) is not int:
        raise _refuse("bad_request", "revision must be an integer")
    return {
        "printer": printer, "revision": revision, "pages": pages, "paper": paper, "bin": tray,
        "subset": _choice(raw, "subset", ("all", "odd", "even"), "all"),
        "reverse": _flag(raw, "reverse"),
        "mode": _choice(raw, "mode", MODES, "size"),
        "fit": _choice(raw, "fit", FITS, "shrink"),
        "scale": _within(raw, "scale", 1, 1000, 100),
        "cols": _within(raw, "cols", 1, MAX_GRID, 2, whole=True),
        "rows": _within(raw, "rows", 1, MAX_GRID, 1, whole=True),
        "swap": _flag(raw, "swap"),
        "order": _choice(raw, "order", ORDERS, "horizontal"),
        "border": _flag(raw, "border"),
        "turn": _flag(raw, "turn", True),
        "poster_scale": _within(raw, "poster_scale", 1, 1000, 200),
        "overlap": _within(raw, "overlap", 0, 50, 5),
        "marks": _flag(raw, "marks", True),
        "label": _flag(raw, "label", True),
        "faces": _choice(raw, "faces", ("both", "front", "back"), "both"),
        "binding": _choice(raw, "binding", ("left", "right"), "left"),
        "orientation": _choice(raw, "orientation", ("auto", "portrait", "landscape"), "auto"),
        "duplex": _choice(raw, "duplex", ("off", "long", "short"), "off"),
        "copies": _within(raw, "copies", 1, MAX_COPIES, 1, whole=True),
        "collate": _flag(raw, "collate", True),
        "gray": _flag(raw, "gray"),
        "light": _flag(raw, "light"),
        "quality": _choice(raw, "quality", tuple(QUALITY), "fine"),
        "comments": _choice(raw, "comments", COMMENTS, "marks"),
    }


# ---- the layout -----------------------------------------------------------------------------

def _turned(sheet: dict, landscape: bool) -> tuple[list[float], list[float]]:
    """The size of the side as the reader holds it, and what the printer reaches of it."""
    w, h = sheet["size"]
    left, top, right, bottom = sheet["margins"]
    if not landscape:
        return [w, h], [left, top, w - right, h - bottom]
    return [h, w], [bottom, left, h - top, w - right]


def _side(sheet: dict, landscape: bool) -> dict:
    size, area = _turned(sheet, landscape)
    return {"paper": sheet["id"], "size": size, "area": area, "landscape": landscape, "places": [],
            "lines": [], "label": None}


def _centered(size, scale: float, cx: float, cy: float) -> list[float]:
    w, h = size[0] * scale, size[1] * scale
    return [cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2]


def _lies(orientation: str, size) -> bool:
    """True when the side is held in landscape for a page of that size."""
    return size[0] > size[1] if orientation == "auto" else orientation == "landscape"


def _whole_pages(s: dict, pages: list[int], sizes: list, sheet_of) -> list[dict]:
    out = []
    for n in pages:
        side = _side(sheet_of(n), _lies(s["orientation"], sizes[n]))
        x0, y0, x1, y1 = side["area"]
        fitting = min((x1 - x0) / sizes[n][0], (y1 - y0) / sizes[n][1])
        # a hair over: a page made for this very sheet is not reduced for a rounding of the driver
        scale = {"fit": fitting, "actual": 1.0, "custom": s["scale"] / 100,
                 "shrink": 1.0 if fitting > 0.9995 else fitting}[s["fit"]]
        # at a size of its own the page is centered on the sheet, reduced to what is reached in it
        inside = s["fit"] == "fit" or (s["fit"] == "shrink" and scale < 1)
        cx, cy = ((x0 + x1) / 2, (y0 + y1) / 2) if inside else (side["size"][0] / 2, side["size"][1] / 2)
        if s["fit"] == "shrink":
            # margins wider on one side: a page that holds in what is reached is moved into it
            w, h = sizes[n][0] * scale, sizes[n][1] * scale
            cx, cy = min(max(cx, x0 + w / 2), x1 - w / 2), min(max(cy, y0 + h / 2), y1 - h / 2)
        side["places"].append({"page": n, "scale": scale, "turned": False,
                               "rect": _centered(sizes[n], scale, cx, cy), "clip": list(side["area"])})
        out.append(side)
    return out


def _in_cell(n: int, size, cell: list[float], turn: bool, hold: str | None = None) -> dict:
    """The page ``n`` as large as the cell allows, turned when that is larger; ``hold``: the edge of
    the cell it leans on (the fold of a booklet)."""
    w, h = cell[2] - cell[0], cell[3] - cell[1]
    upright = min(w / size[0], h / size[1])
    lying = min(w / size[1], h / size[0])
    turned = turn and lying > upright * 1.001
    scale = lying if turned else upright
    shown = (size[1], size[0]) if turned else size
    rect = _centered(shown, scale, (cell[0] + cell[2]) / 2, (cell[1] + cell[3]) / 2)
    if hold is not None:
        shift = cell[0] - rect[0] if hold == "left" else cell[2] - rect[2]
        rect[0] += shift
        rect[2] += shift
    return {"page": n, "scale": scale, "turned": turned, "rect": rect, "clip": list(cell)}


def _rank(order: str, i: int, cols: int, rows: int) -> tuple[int, int]:
    row, col = divmod(i, cols)
    if order.startswith("vertical"):
        col, row = divmod(i, rows)
    return (cols - 1 - col if order.endswith("reversed") else col), row


def _cells(area: list[float], cols: int, rows: int) -> tuple[float, float]:
    return ((area[2] - area[0] - GUTTER * (cols - 1)) / cols, (area[3] - area[1] - GUTTER * (rows - 1)) / rows)


def _several(s: dict, pages: list[int], sizes: list, sheet_of) -> list[dict]:
    if not pages:
        return []
    sheet = sheet_of(pages[0])
    # the way that shows the first page upright and the largest; ``swap``: the grid may lie down too
    grids = [(s["cols"], s["rows"])] + ([(s["rows"], s["cols"])] if s["swap"] else [])
    best = None
    for landscape in ((False, True) if s["orientation"] == "auto" else (s["orientation"] == "landscape",)):
        for grid in grids:
            w, h = _cells(_turned(sheet, landscape)[1], *grid)
            gain = min(w / sizes[pages[0]][0], h / sizes[pages[0]][1])
            if best is None or gain > best[0] * 1.001:
                best = (gain, landscape, *grid)
    _, landscape, cols, rows = best
    out = []
    for start in range(0, len(pages), cols * rows):
        side = _side(sheet, landscape)
        w, h = _cells(side["area"], cols, rows)
        if min(w, h) <= 1:
            raise _refuse("print_too_small", "no room for that many pages on a sheet")
        for i, n in enumerate(pages[start:start + cols * rows]):
            col, row = _rank(s["order"], i, cols, rows)
            x, y = side["area"][0] + col * (w + GUTTER), side["area"][1] + row * (h + GUTTER)
            place = _in_cell(n, sizes[n], [x, y, x + w, y + h], s["turn"])
            side["places"].append(place)
            if s["border"]:
                side["lines"] += _frame(place["rect"])
        out.append(side)
    return out


def _frame(r: list[float]) -> list[list[float]]:
    return [[r[0], r[1], r[2], r[1]], [r[2], r[1], r[2], r[3]], [r[2], r[3], r[0], r[3]], [r[0], r[3], r[0], r[1]]]


def _booklet(s: dict, pages: list[int], sizes: list, sheet_of) -> list[dict]:
    """Two pages per face, in the order that reads once the sheets are folded together."""
    if not pages:
        return []
    sheet = sheet_of(pages[0])
    held: list[int | None] = [*pages, *[None] * (-len(pages) % 4)]
    out = []
    for i in range(len(held) // 4):
        for face, pair in (("front", (held[-1 - 2 * i], held[2 * i])),
                           ("back", (held[2 * i + 1], held[-2 - 2 * i]))):
            if s["faces"] not in ("both", face):
                continue
            side = _side(sheet, True)
            x0, y0, x1, y1 = side["area"]
            fold = side["size"][0] / 2
            for n, cell, hold in zip(pair if s["binding"] == "left" else pair[::-1],
                                     ([x0, y0, fold, y1], [fold, y0, x1, y1]), ("right", "left"), strict=True):
                if n is not None:
                    side["places"].append(_in_cell(n, sizes[n], cell, False, hold))
            out.append(side)
    return out


def _tiles(length: float, room: float, overlap: float) -> int:
    return 1 if length <= room + 0.01 else math.ceil((length - overlap - 0.01) / (room - overlap))


def _poster(s: dict, pages: list[int], sizes: list, sheet_of, name: str) -> list[dict]:
    out = []
    scale, overlap = s["poster_scale"] / 100, s["overlap"] * MM
    kept = MARK if s["marks"] or s["label"] else 0.0
    for n in pages:
        w, h = sizes[n][0] * scale, sizes[n][1] * scale
        sheet = sheet_of(n)
        ways = []
        for landscape in ((False, True) if s["orientation"] == "auto" else (s["orientation"] == "landscape",)):
            area = _turned(sheet, landscape)[1]
            room = (area[2] - area[0] - 2 * kept, area[3] - area[1] - 2 * kept)
            if min(room) <= overlap + 1:
                raise _refuse("print_too_small", "the overlap leaves no room on the sheet")
            grid = _tiles(w, room[0], overlap), _tiles(h, room[1], overlap)
            ways.append((grid[0] * grid[1], landscape != (w > h), landscape, grid, room))
        count, _, landscape, (cols, rows), room = min(ways)
        if count > MAX_POSTER:
            raise _refuse("print_poster_large", f"{count} sheets for a page", count=count, most=MAX_POSTER)
        # the page in the middle of all its sheets
        left = (cols * (room[0] - overlap) + overlap - w) / 2
        top = (rows * (room[1] - overlap) + overlap - h) / 2
        for row in range(rows):
            for col in range(cols):
                side = _side(sheet, landscape)
                x0, y0 = side["area"][0] + kept, side["area"][1] + kept
                x1, y1 = x0 + room[0], y0 + room[1]
                x, y = x0 + left - col * (room[0] - overlap), y0 + top - row * (room[1] - overlap)
                side["places"].append({"page": n, "scale": scale, "turned": False,
                                       "rect": [x, y, x + w, y + h], "clip": [x0, y0, x1, y1]})
                if s["marks"] and count > 1:
                    # the lines to cut along, in the middle of the overlap, outside the image
                    a, b = MARK - 2, overlap / 2
                    for mx, out_x in ((x0 + (b if col else 0), -1), (x1 - (b if col < cols - 1 else 0), 1)):
                        for my, out_y in ((y0 + (b if row else 0), -1), (y1 - (b if row < rows - 1 else 0), 1)):
                            ex, ey = (x0 if out_x < 0 else x1), (y0 if out_y < 0 else y1)
                            side["lines"] += [[mx, ey + out_y * 2, mx, ey + out_y * a],
                                              [ex + out_x * 2, my, ex + out_x * a, my]]
                if s["label"]:
                    where = f"{name}, page {n + 1}" + (f", rang {row + 1}, colonne {col + 1}" if count > 1 else "")
                    side["label"] = [x0 + room[0] / 2, side["area"][3] - 4, where]
                out.append(side)
    return out


def nearest_paper(size, papers: list[dict]) -> int | None:
    """The paper of the printer that has the size of the page, held either way."""
    best = None
    for p in papers:
        for w, h in (p["size"], p["size"][::-1]):
            gap = max(abs(w - size[0]), abs(h - size[1]))
            if gap <= SAME_PAPER and (best is None or gap < best[0] - 0.01):
                best = (gap, p["id"])
    return best and best[1]


def layout(s: dict, sizes: list, sheet_of, name: str = "") -> list[dict]:
    """The sides of the sheets, in the order they come out, one copy. ``sheet_of(n)``: the sheet
    ``{"id", "size", "margins"}`` the page ``n`` goes on."""
    pages = s["pages"]
    if s["mode"] == "size":
        sides = _whole_pages(s, pages, sizes, sheet_of)
    elif s["mode"] == "multiple":
        sides = _several(s, pages, sizes, sheet_of)
    elif s["mode"] == "booklet":
        sides = _booklet(s, pages, sizes, sheet_of)
    else:
        sides = _poster(s, pages, sizes, sheet_of, name)
    if len(sides) > MAX_SIDES:
        raise _refuse("print_too_long", f"{len(sides)} sides", count=len(sides), most=MAX_SIDES)
    two = duplex_of(s) != "off"
    if two:
        # the two faces of a sheet have the same paper: another one starts another sheet
        paired: list[dict] = []
        for side in sides:
            if len(paired) % 2 and paired[-1]["paper"] != side["paper"]:
                paired.append({**side, "places": [], "lines": [], "label": None, "paper": paired[-1]["paper"],
                               "size": paired[-1]["size"], "area": paired[-1]["area"],
                               "landscape": paired[-1]["landscape"]})
            paired.append(side)
        sides = paired
    if s["reverse"]:
        step = 2 if two else 1
        sheets = [sides[i:i + step] for i in range(0, len(sides), step)]
        if two and len(sheets[-1:] and sheets[-1]) == 1:
            last = sheets[-1][0]
            sheets[-1].append({**last, "places": [], "lines": [], "label": None})
        sides = [side for sheet in reversed(sheets) for side in sheet]
    return sides


def duplex_of(s: dict) -> str:
    """The way the sheets turn: a booklet printed on both faces always turns on its short edge, and
    the pieces of a poster, joined side by side, are never at the back of one another."""
    if s["mode"] == "poster":
        return "off"
    if s["mode"] == "booklet":
        return "short" if s["faces"] == "both" and s["duplex"] != "off" else "off"
    return s["duplex"]


# ---- the comments ---------------------------------------------------------------------------

_LIST_CSS = ("* {font-family: sans-serif; font-size: 10.5pt; overflow-wrap: break-word;} h1 {font-size: 15pt;} .by {font-size: 9pt;} "
             ".quote {font-style: italic;} .item {margin-bottom: 9pt;}")
_OPEN, _CLOSE = "«\u00a0", "\u00a0»"


def _date(value: Any) -> str:
    m = re.match(r"(?:D:)?(\d{4})-?(\d\d)-?(\d\d)", str(value or ""))
    return f"{m[3]}/{m[2]}/{m[1]}" if m else ""


def _notes_of(pages: list[int], sizes: list, paper: list[float]) -> dict | None:
    """The comments of these pages: ``list``, the bytes of the sheets that give their texts, and
    ``marks``, page -> [(number, x, y)], where each number goes on its page."""
    items = [it for it in annoter.listing()["items"]
             if it.get("page") in set(pages) and (it.get("text") or it.get("private") or it.get("kind") == "note")]
    if not items:
        return None
    marks: dict[int, list] = {}
    lines = ["<h1>Commentaires</h1>"]
    for number, it in enumerate(items, 1):
        w = sizes[it["page"]][0]
        marks.setdefault(it["page"], []).append((number, min(0.97 * w, it["rect"][2]), max(6.0, it["rect"][1])))
        by = ", ".join(x for x in (f"Page {it['page'] + 1}", it.get("author"),
                                   _date(it.get("modified") or it.get("created"))) if x)
        said = "Note privée (texte non imprimé)" if it.get("private") else it.get("text") or ""
        quote = f"<div class='quote'>{_OPEN}{html.escape(it['excerpt'])}{_CLOSE}</div>" if it.get("excerpt") else ""
        lines.append(f"<div class='item'><div class='by'><b>{number}.</b> {html.escape(by)}</div>{quote}"
                     f"<div>{'<br/>'.join(html.escape(said).splitlines())}</div></div>")
    import io

    out = io.BytesIO()
    writer = pymupdf.DocumentWriter(out)
    story = pymupdf.Story("".join(lines), user_css=_LIST_CSS)
    whole = pymupdf.Rect(0, 0, *paper)
    more = True
    while more:
        device = writer.begin_page(whole)
        more, _ = story.place(whole + (42, 42, -42, -42))
        story.draw(device)
        writer.end_page()
    writer.close()
    return {"list": out.getvalue(), "marks": marks}


def _overlay(size, marks: list) -> pymupdf.Document:
    """A page of that size with the numbers of the comments, drawn over the page of the document."""
    doc = pymupdf.open()
    page = doc.new_page(width=max(size[0], 1), height=max(size[1], 1))
    for number, x, y in marks:
        text = str(number)
        half = max(7.0, pymupdf.get_text_length(text, "hebo", 8) / 2 + 3)
        x = min(max(x, half), max(half, size[0] - half))
        box = pymupdf.Rect(x - half, y - 6, x + half, y + 6)
        page.draw_rect(box, color=(0.7, 0.45, 0), fill=(1, 1, 1), width=0.8, radius=0.5)
        page.insert_text((x - pymupdf.get_text_length(text, "hebo", 8) / 2, y + 2.8), text, fontname="hebo", fontsize=8)
    return doc


# ---- the drawing ----------------------------------------------------------------------------

class _Source:
    """What the sides draw from: the document, the sheets of its comments, their numbers. The pages
    are kept as display lists while a side is drawn, band after band."""

    def __init__(self, doc: pymupdf.Document, notes: dict | None, comments: str) -> None:
        self.doc, self.comments = doc, comments
        self.count = doc.page_count
        self.marks = (notes or {}).get("marks") or {}
        self.list = pymupdf.open("pdf", notes["list"]) if notes else None
        self.drawn: dict[int, Any] = {}

    def close(self) -> None:
        self.drawn.clear()
        if self.list is not None:
            self.list.close()

    def keep(self, pages: set[int]) -> None:
        for n in [n for n in self.drawn if n not in pages]:
            del self.drawn[n]

    def page(self, n: int):
        """The display list of a page and the box it is drawn in."""
        if n not in self.drawn:
            self.drawn[n] = self._draw(n)
        return self.drawn[n]

    def _draw(self, n: int):
        added = n >= self.count
        page = self.list[n - self.count] if added else self.doc[n]
        pdf_page = page._pdf_page()
        box = _mu.fz_bound_page(pdf_page.super())
        shown = _mu.fz_new_display_list(box)
        device = _mu.fz_new_list_device(shown)
        identity, cookie = _mu.FzMatrix(), _mu.FzCookie()
        _mu.pdf_run_page_contents(pdf_page, device, identity, cookie)
        if not added:
            annot = _mu.pdf_first_annot(pdf_page) if self.comments != "none" else None
            while annot is not None and annot.m_internal:
                # the icons of the comments are never printed: their numbers are, if asked
                if _mu.pdf_annot_type(annot) not in (pymupdf.PDF_ANNOT_TEXT, pymupdf.PDF_ANNOT_POPUP):
                    _mu.pdf_run_annot(annot, device, identity, cookie)
                annot = _mu.pdf_next_annot(annot)
            _mu.pdf_run_page_widgets(pdf_page, device, identity, cookie)
            if self.comments == "numbered" and self.marks.get(n):
                with _overlay((box.x1 - box.x0, box.y1 - box.y0), self.marks[n]) as over:
                    _mu.pdf_run_page_contents(over[0]._pdf_page(), device,
                                              _mu.FzMatrix(1, 0, 0, 1, box.x0, box.y0), cookie)
        _mu.fz_close_device(device)
        return shown, box


def _matrix_of(place: dict, box) -> pymupdf.Matrix:
    """From the page to the side, as the reader holds it."""
    s, r = place["scale"], place["rect"]
    if place["turned"]:
        return pymupdf.Matrix(0, -s, s, 0, r[0] - box.y0 * s, r[3] + box.x0 * s)
    return pymupdf.Matrix(s, 0, 0, s, r[0] - box.x0 * s, r[1] - box.y0 * s)


def _ornaments(side: dict) -> pymupdf.Document | None:
    """The lines and the label of a side, as a page laid over it."""
    if not side["lines"] and not side["label"]:
        return None
    doc = pymupdf.open()
    page = doc.new_page(width=side["size"][0], height=side["size"][1])
    shape = page.new_shape()
    for x0, y0, x1, y1 in side["lines"]:
        shape.draw_line((x0, y0), (x1, y1))
    if side["lines"]:
        shape.finish(color=(0, 0, 0), width=0.5)
    shape.commit()
    if side["label"]:
        x, y, text = side["label"]
        # a name in any script: MuPDF chooses the font of each letter
        page.insert_htmlbox(pymupdf.Rect(side["area"][0] + MARK, y - 8, side["area"][2] - MARK, y + 3),
                            f"<p style='text-align:center;font-size:7px;margin:0'>{html.escape(text)}</p>")
    return doc


def _fits(a: list[float], b: list[float]) -> list[float] | None:
    r = [max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])]
    return r if r[0] < r[2] and r[1] < r[3] else None


class _Drawing:
    """A side ready to be drawn: ``band(box)`` gives the pixels of a rectangle of the sheet."""

    def __init__(self, source: _Source, side: dict, to_sheet: pymupdf.Matrix, whole: bool = False) -> None:
        """``whole``: what the printer does not reach is drawn too."""
        self.parts = []
        area = [0, 0, *side["size"]] if whole else side["area"]
        source.keep({p["page"] for p in side["places"]})
        for place in side["places"]:
            clip = _fits(area if whole else (_fits(place["clip"], area) or [0, 0, 0, 0]), place["rect"])
            if clip is None:
                continue
            shown, box = source.page(place["page"])
            self.parts.append((shown, _matrix_of(place, box) * to_sheet, pymupdf.Rect(clip) * to_sheet))
        over = _ornaments(side)
        if over is not None:
            with over:
                shown = over[0].get_displaylist()
                self.parts.append((shown.this, to_sheet, pymupdf.Rect(side["area"]) * to_sheet))

    def band(self, x0: int, y0: int, x1: int, y1: int, space, light: bool):
        pix = _mu.fz_new_pixmap_with_bbox(space, _mu.FzIrect(x0, y0, x1, y1), _mu.FzSeparations(), 0)
        _mu.fz_clear_pixmap_with_value(pix, 255)
        for shown, matrix, clip in self.parts:
            area = pymupdf.Rect(clip) & pymupdf.Rect(x0, y0, x1, y1)
            if area.is_empty:
                continue
            # a draw device clips to whole pixels: enough at the resolution of a printer
            part = _mu.FzIrect(math.floor(area.x0 + 0.01), math.floor(area.y0 + 0.01),
                               math.ceil(area.x1 - 0.01), math.ceil(area.y1 - 0.01))
            device = _mu.fz_new_draw_device_with_bbox(_mu.FzMatrix(), pix, part)
            _mu.fz_run_display_list(shown, device, _mu.FzMatrix(*matrix), _mu.FzRect(area.x0, area.y0, area.x1, area.y1),
                                    _mu.FzCookie())
            _mu.fz_close_device(device)
        if light:
            _mu.fz_tint_pixmap(pix, 0x707070, 0xFFFFFF)
        return pix


# ---- what the printer says ------------------------------------------------------------------

_GUARD = threading.Lock()
_calls = threading.Lock()
_pool = None
_described: dict[str, dict] = {}         # printer -> what ``windows.describe`` says of it
_modes: dict[str, bytes] = {}            # printer -> its settings, those of « Propriétés » included
_sheets: dict[tuple, dict] = {}          # (printer, paper) -> the sheet
DRIVER_WAIT = 40.0                       # seconds a driver has to answer
SIDE_WAIT = 600.0                        # to take a side, or to start (some ask a question of their own)


def _end_pool(only=None) -> None:
    """End the child; ``only``: that one, not the child that took its place meanwhile."""
    global _pool
    with _GUARD:
        if only is not None and _pool is not only:
            return
        pool, _pool = _pool, None
    if pool is not None:
        for child in list((pool._processes or {}).values()):
            child.terminate()
        pool.shutdown(wait=False, cancel_futures=True)


atexit.register(_end_pool)


def _call(fn, *args, wait: float = DRIVER_WAIT):
    """``fn(*args)`` in the child that talks to the printers; ended when it does not answer.

    A reading that waited behind the call of a driver ended that way is asked again: its own printer
    is not the silent one. Never a sheet nor a document, which could come out twice."""
    from concurrent.futures import CancelledError, ProcessPoolExecutor
    from concurrent.futures import TimeoutError as Late
    from concurrent.futures.process import BrokenProcessPool

    global _pool

    for left in (1, 0):
        with _GUARD:
            if _pool is None:
                _pool = ProcessPoolExecutor(max_workers=1, mp_context=selection._spawn_context(),
                                            initializer=selection._watch_parent)
            pool = _pool
        sent = False
        try:
            future = pool.submit(fn, *args)
            sent = True
            return future.result(timeout=wait)
        except windows.PrinterError as error:
            raise _refuse(error.code, str(error), 409) from error
        except (Late, BrokenProcessPool, CancelledError, RuntimeError) as error:
            if sent and isinstance(error, RuntimeError) and not isinstance(error, BrokenProcessPool):
                raise     # of ``fn`` itself
            _end_pool(pool)
            # not sent: the child had died since the call before, nothing of this one was done
            if left and not isinstance(error, Late) and (not sent or fn in (windows.describe, windows.sheet)):
                continue
            raise _refuse("printer_silent", f"the driver did not answer: {type(error).__name__}", 504) from error


def printers() -> dict:
    """``{"direct", "printers": [name], "default"}``; ``direct`` false: the printing goes by the
    window of the system (a Mac, no printer installed)."""
    names, default = windows.names()
    return {"direct": bool(names), "printers": names, "default": default}


def _known(printer: Any) -> str:
    if not isinstance(printer, str) or printer not in windows.names()[0]:
        raise _refuse("printer_unknown", "no such printer", 404)
    return printer


def describe(printer: Any, fresh: bool = True) -> dict:
    """The papers, the trays and the abilities of a printer, its state, and its settings of now."""
    printer = _known(printer)
    if fresh or printer not in _described:
        got = _call(windows.describe, printer, _modes.get(printer))
        _modes[printer] = got.pop("mode")
        _described[printer] = got
    return _described[printer]


def properties(printer: Any) -> dict:
    """The window of the driver; its settings are kept for this session of the document."""
    printer = _known(printer)
    describe(printer, fresh=False)
    owner = windows.own_window()
    try:
        mode = _call(windows.properties, printer, _modes[printer], owner, wait=1800)
    finally:
        # a driver that dies with its window open would leave ours disabled
        windows.wake(owner)
    if mode is None:
        return {"changed": False, **_described[printer]}
    _modes[printer] = mode
    for key in [k for k in _sheets if k[0] == printer]:
        del _sheets[key]
    return {"changed": True, **describe(printer)}


def _sheet(printer: str, paper: int) -> dict:
    key = (printer, paper)
    if key not in _sheets:
        _sheets[key] = {"id": paper, **_call(windows.sheet, printer, _modes[printer], paper)}
    return _sheets[key]


# ---- the plan of a printing -----------------------------------------------------------------

_notes_kept: dict = {"key": None, "notes": None}


class _Plan:
    """The sides of a printing, and what they draw from, read on one state of the document."""

    def __init__(self, raw: Any) -> None:
        s = self.settings = settings(raw)
        self.printer = describe(s["printer"], fresh=False)
        with document.locked() as doc:
            self.revision = document._s.revision
            if s["revision"] is not None and s["revision"] != self.revision:
                raise _refuse("stale_revision", "the document changed", 409)
            self.key = (id(doc), self.revision)
            self.count = doc.page_count
            self.name = str(document.info().get("name") or "Document")
            pages = list(range(self.count)) if s["pages"] is None else sorted(set(s["pages"]))
            if not pages or pages[0] < 0 or pages[-1] >= self.count:
                raise _refuse("bad_pages", "no such page")
            sizes = [[p["width"], p["height"]] for p in document.info()["pages"]]
        if s["subset"] != "all":
            pages = [n for n in pages if n % 2 == (0 if s["subset"] == "odd" else 1)]
            if not pages:
                raise _refuse("print_no_page", "no page of that parity", subset=s["subset"])
        papers = self.printer["papers"]
        ids = {p["id"] for p in papers}
        chosen = s["paper"] if s["paper"] in ids else self.printer["now"]["paper"]
        base = _sheet(s["printer"], chosen)
        self.notes = self._comments(pages, sizes, base["size"]) if s["comments"] == "numbered" else None
        if self.notes:
            with pymupdf.open("pdf", self.notes["list"]) as added:
                extra = added.page_count
            pages = pages + [self.count + i for i in range(extra)]
            sizes = sizes + [base["size"]] * extra
        s["pages"] = pages

        def sheet_of(n: int) -> dict:
            if s["paper"] != "page":
                return base
            paper = nearest_paper(sizes[n], papers)
            return base if paper is None else _sheet(s["printer"], paper)

        self.sizes = sizes
        self.sides = layout(s, sizes, sheet_of, re.sub(r"\.pdf$", "", self.name, flags=re.IGNORECASE))
        self.duplex = duplex_of(s)

    def _comments(self, pages, sizes, paper) -> dict | None:
        key = (self.key, tuple(pages), tuple(paper))
        if _notes_kept["key"] != key:
            _notes_kept.update(key=key, notes=_notes_of(pages, sizes, paper))
        return _notes_kept["notes"]

    def sheets(self) -> int:
        return math.ceil(len(self.sides) / 2) if self.duplex != "off" else len(self.sides)

    def beyond(self, side: dict) -> bool:
        """True when a page goes where the printer does not reach (a poster aside: what a sheet
        lacks is on the next one)."""
        if self.settings["mode"] == "poster":
            return False
        a = side["area"]
        return any(p["rect"][0] < a[0] - 0.5 or p["rect"][1] < a[1] - 0.5
                   or p["rect"][2] > a[2] + 0.5 or p["rect"][3] > a[3] + 0.5 for p in side["places"])

    def _name_of(self, n: int) -> str | None:
        paper = nearest_paper(self.sizes[n], self.printer["papers"])
        return next((p["name"] for p in self.printer["papers"] if p["id"] == paper), None)

    def summary(self, index: int) -> dict:
        side = self.sides[index]
        names = {p["id"]: p["name"] for p in self.printer["papers"]}
        two = self.duplex != "off"
        places = side["places"]
        return {
            "revision": self.revision, "sides": len(self.sides), "side": index, "sheets": self.sheets(),
            "sheet": index // 2 + 1 if two else index + 1, "face": ("back" if index % 2 else "front") if two else None,
            "pages": [p["page"] for p in places], "count": self.count,
            "printed": len(self.settings["pages"]) - (max(self.settings["pages"]) + 1 - self.count
                                                      if max(self.settings["pages"]) >= self.count else 0),
            "paper": {"name": names.get(side["paper"], ""), "size": [round(v / MM, 1) for v in side["size"]]},
            "document": [round(v / MM, 1) for v in self.sizes[places[0]["page"]]] if places else None,
            "document_paper": self._name_of(places[0]["page"]) if places else None,
            "scale": round(places[0]["scale"] * 100, 1) if places else None,
            "reach": [side["area"][0] / side["size"][0], side["area"][1] / side["size"][1],
                      side["area"][2] / side["size"][0], side["area"][3] / side["size"][1]],
            "ratio": side["size"][0] / side["size"][1],
            "duplex": self.duplex,
        }


def _loses_ink(source: _Source, side: dict) -> bool:
    """True when something is drawn where the printer does not reach: the white edge of a page lost
    there is not worth a word. A page larger than its sheet loses what is off the sheet too."""
    size = side["size"]
    for p in side["places"]:
        r = p["rect"]
        off = [r[0], r[1], r[2], r[3]]
        left, top = min(0.0, off[0]), min(0.0, off[1])
        around = {**side, "size": [max(size[0], off[2]) - left, max(size[1], off[3]) - top],
                  "places": [{**p, "rect": [off[0] - left, off[1] - top, off[2] - left, off[3] - top]}],
                  "lines": [], "label": None}
        zoom = 400 / max(around["size"])
        width, height = (max(1, round(v * zoom)) for v in around["size"])
        pix = _Drawing(source, around, pymupdf.Matrix(zoom, zoom), whole=True).band(
            0, 0, width, height, _mu.fz_device_rgb(), False)
        a = side["area"]
        inside = _mu.FzIrect(*(round((v - o) * zoom) for v, o in zip(a, (left, top, left, top), strict=True)))
        _mu.fz_clear_pixmap_rect_with_value(pix, 255, inside)
        seen = bytes(_mu.fz_pixmap_samples_memoryview(pix))
        if min(seen) < PALE:
            return True
    return False


def preview(raw: Any, index: Any) -> dict:
    """What the window shows of the side ``index``: its facts and its image, as it will come out."""
    if type(index) is not int or index < 0:
        raise _refuse("bad_request", "side must be a rank")
    plan = _Plan(raw)
    index = min(index, len(plan.sides) - 1)
    side = plan.sides[index]
    zoom = PREVIEW_SIDE / max(side["size"])
    with document.reading():
        doc = document._require()
        if document._s.revision != plan.revision:
            raise _refuse("stale_revision", "the document changed", 409)
        source = _Source(doc, plan.notes, plan.settings["comments"])
        try:
            drawing = _Drawing(source, side, pymupdf.Matrix(zoom, zoom))
            space = _mu.fz_device_gray() if plan.settings["gray"] else _mu.fz_device_rgb()
            box = (0, 0, max(1, round(side["size"][0] * zoom)), max(1, round(side["size"][1] * zoom)))
            pix = pymupdf.Pixmap("raw", drawing.band(*box, space, plan.settings["light"]))
            cut = plan.beyond(side) and _loses_ink(source, side)
        finally:
            source.close()
    image = base64.b64encode(document.png_bytes(pix)).decode("ascii")
    return {**plan.summary(index), "cut": cut, "image": "data:image/png;base64," + image}


# ---- the job --------------------------------------------------------------------------------

_held: dict = {}     # in the child: the job of now


def _child_begin(data: bytes, notes: dict | None, s: dict, mode: bytes, fields: dict, title: str,
                 output: str | None) -> None:
    _child_drop()
    doc = pymupdf.open("pdf", data)
    job = windows.Job(s["printer"], mode, fields, title, output)
    _held.update(doc=doc, job=job, settings=s, source=_Source(doc, notes, s["comments"]))


def _child_side(side: dict) -> None:
    job, s = _held["job"], _held["settings"]
    job.start_page(side["paper"], side["landscape"])
    if not side["places"] and not side["label"]:
        job.end_page()
        return
    step = max(1, math.ceil(job.dpi / QUALITY[s["quality"]]))
    zoom = job.dpi / 72 / step
    width, height = job.physical
    # from the side, as the reader holds it, to the dots of the sheet
    if side["landscape"] and not job.landscape:
        to_sheet = pymupdf.Matrix(0, -zoom, zoom, 0, 0, height / step)
    else:
        to_sheet = pymupdf.Matrix(zoom, zoom)
    drawing = _Drawing(_held["source"], side, to_sheet)
    left, top, right, bottom = (v / step for v in job.reach)
    space = _mu.fz_device_gray() if s["gray"] else _mu.fz_device_bgr()
    depth = 1 if s["gray"] else 3
    x0 = max(0, math.floor(left))
    # rows of a multiple of four bytes, as Windows reads them
    x1 = x0 + math.ceil((min(width / step, right) - x0) / 4) * 4
    y, last = max(0, math.floor(top)), math.ceil(min(height / step, bottom))
    row = (x1 - x0) * depth
    while y < last:
        end = min(last, y + BAND)
        # held by a name: the view reads the memory of the pixmap itself
        pix = drawing.band(x0, y, x1, end, space, s["light"])
        samples = bytes(_mu.fz_pixmap_samples_memoryview(pix))
        for start in range(y, end, SLICE):
            rows = min(SLICE, end - start)
            part = samples[(start - y) * row:(start - y + rows) * row]
            if part.count(255) != len(part):
                job.image(x0 * step, start * step, x1 - x0, rows, step, part, depth)
        y = end
    job.end_page()


def _child_end() -> None:
    job = _held.pop("job")
    job.end()
    _child_drop()


def _child_drop() -> None:
    job = _held.pop("job", None)
    if job is not None:
        job.abort()
    source = _held.pop("source", None)
    if source is not None:
        source.close()
    doc = _held.pop("doc", None)
    if doc is not None:
        doc.close()
    _held.clear()


class _Job:
    def __init__(self, printer: str, total: int) -> None:
        self.printer, self.total = printer, total
        self.done = 0
        self.state = "running"
        self.error: dict | None = None
        self.cancel = threading.Event()
        self.thread: threading.Thread | None = None

    def describe(self) -> dict:
        out = {"state": self.state, "printer": self.printer, "total": self.total, "done": self.done}
        if self.error:
            out["error"] = self.error
        return out


_job: _Job | None = None


def _repeated(plan: _Plan) -> tuple[list[dict], dict]:
    """The sides to send, copies included when the printer does not make them itself, and the
    settings the driver receives."""
    s, able = plan.settings, plan.printer
    sides, copies, two = plan.sides, s["copies"], plan.duplex != "off"
    by_driver = copies == 1 or (able["copies"] >= copies and (able["collate"] or not s["collate"] or plan.sheets() == 1))
    if not by_driver:
        step = 2 if two else 1
        sheets = [sides[i:i + step] for i in range(0, len(sides), step)]
        if two and len(sheets[-1]) == 1:
            sheets[-1] = [sheets[-1][0], {**sheets[-1][0], "places": [], "lines": [], "label": None}]
        order = sheets * copies if s["collate"] else [x for x in sheets for _ in range(copies)]
        sides = [side for sheet in order for side in sheet]
    fields = {"file": bool(able["file"]), "paper": sides[0]["paper"], "bin": s["bin"], "copies": copies if by_driver else 1,
              "collate": s["collate"], "duplex": plan.duplex if able["duplex"] else None,
              "color": not s["gray"] if able["color"] else None}
    return sides, fields


def start(raw: Any, output: Any = None, overwrite: bool = False) -> dict:
    """Send the document to the printer, in a thread; ``output``: the file of a printer that writes
    one (« Microsoft Print to PDF »), required for it and refused for any other."""
    global _job
    from app.engine.pages import check_target

    with _calls:
        if _job is not None and _job.state == "running":
            raise _refuse("print_busy", "a printing is already running", 409)
        plan = _Plan(raw)
        s = plan.settings
        if plan.duplex != "off" and not plan.printer["duplex"]:
            raise _refuse("print_no_duplex", "the printer prints one face only")
        writes = plan.printer["file"]
        if writes and output is None:
            raise _refuse("print_file_needed", "this printer writes a file")
        if output is not None:
            if not writes:
                raise _refuse("bad_request", "this printer writes no file")
            output = check_target(output, writes, overwrite is True)
        sides, fields = _repeated(plan)
        if len(sides) > MAX_SIDES:
            raise _refuse("print_too_long", f"{len(sides)} sides", count=len(sides), most=MAX_SIDES)
        with document.locked() as doc:
            if document._s.revision != plan.revision:
                raise _refuse("stale_revision", "the document changed", 409)
            copy = document._load(document._snapshot(doc), document._s.password)
        with copy:
            data = copy.tobytes()     # read in memory by the child alone, never written
        job = _job = _Job(s["printer"], len(sides))
        job.thread = threading.Thread(target=_run, name="imprimer", daemon=True,
                                      args=(job, data, plan.notes, s, _modes[s["printer"]], fields, plan.name, sides,
                                            output))
        job.thread.start()
        return job.describe()


def _apart(output: str) -> str:
    """The name of a file not there yet, beside ``output``: the printer writes it, and it takes the
    place of ``output`` once whole."""
    fd, part = tempfile.mkstemp(prefix=".~", suffix=os.path.splitext(output)[1], dir=os.path.dirname(output))
    os.close(fd)
    os.remove(part)
    return part


def _whole(path: str) -> bool:
    """True when the file a printer wrote goes to its end: a job removed from the queue of Windows
    leaves the queue as a finished one does."""
    with open(path, "rb") as f:
        size = f.seek(0, os.SEEK_END)
        if path.lower().endswith(".pdf"):
            f.seek(max(0, size - 2048))
            return b"%%EOF" in f.read()
        if path.lower().endswith(".oxps"):
            return zipfile.is_zipfile(f)
    return size > 0


def _put(part: str, output: str) -> None:
    """The file the printer wrote takes the name chosen; what had that name is left as it was when
    that cannot be done."""
    for left in range(50, -1, -1):
        try:
            if not _whole(part):
                raise FileNotFoundError(part)
            document.replace_flushed(part, output)
            return
        except FileNotFoundError as error:
            if not left:
                raise _refuse("print_failed", "the printer wrote no whole file") from error
        except OSError as error:
            if not left:
                raise _refuse("print_no_write", f"{type(error).__name__}", 409) from error
        time.sleep(0.1)


def _run(job: _Job, data, notes, s, mode, fields, title, sides, output) -> None:
    from app.engine import journal

    part = None
    try:
        if output:
            try:
                part = _apart(output)
            except OSError as error:
                raise _refuse("print_no_write", f"{type(error).__name__}", 409) from error
        _call(_child_begin, data, notes, s, mode, fields, title, part, wait=SIDE_WAIT)
        for side in sides:
            if job.cancel.is_set():
                break
            _call(_child_side, side, wait=SIDE_WAIT)
            job.done += 1
        if job.cancel.is_set():
            _call(_child_drop)
            job.state = "cancelled"
        else:
            _call(_child_end, wait=SIDE_WAIT)
            if part:
                _put(part, output)
            job.state = "done"
    except Exception as error:
        if not isinstance(error, DocumentError):
            journal.record(error, route="imprimer")
            error = _refuse("print_failed", f"{type(error).__name__}")
        try:
            _call(_child_drop)
        except Exception:     # the first error is the one to say
            _end_pool()
        if error.code != "print_given_up":     # « Annuler » in a window of the driver
            job.error = {"error": error.code, "detail": error.detail}
        job.state = "failed" if job.error else "cancelled"
    if part and job.state != "done":
        # what a printer to a file wrote of a printing given up is not a document
        for _ in range(20):
            try:
                os.remove(part)
                break
            except FileNotFoundError:
                break
            except OSError:
                time.sleep(0.1)


def progress() -> dict:
    return _job.describe() if _job is not None else {"state": "none"}


def cancel() -> dict:
    if _job is not None and _job.state == "running":
        _job.cancel.set()
    return progress()
