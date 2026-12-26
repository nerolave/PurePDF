"""Step 08: tick a box only drawn on a form to print (no AcroForm field).

The boxes are found by ``page.get_drawings()``: a closed, stroked path whose
bounding box is nearly square and of the size of a box to tick. A round one (made
of curves) gets a filled dot, a square one (rectangle, quad or closed lines) a
tick or a cross, as the user chooses. The mark is vector drawing written in the
content of the page (``Page.new_shape``): no annotation, no field.

Coordinates are PDF points of the UNROTATED page (``Editor.onPageClick``), the
space of ``get_drawings`` and of ``Shape``. The tick is drawn in the displayed
(rotated) space and brought back by the derotation matrix, so it reads upright on
a rotated page.

Bounds:

* ``MIN_SIDE`` = 6 points (about 2 mm): under it the shape is a bullet or a dot of
  text, too small to be ticked by hand on paper.
* ``MAX_SIDE`` = 30 points (about 10.5 mm): over it the shape is a frame, a table
  cell or a logo; the boxes of printed forms are 8 to 16 points.
* ``MAX_RATIO`` = 1.25 between the long and the short side: a box is round or square.
* ``SEARCH_RADIUS`` = 15 points (about 5 mm) between the click and the edge of the
  shape: a click a little beside the box finds it, a click on the label of the next
  option does not reach the box of another one placed more than 5 mm away.
* ``DEFAULT_SIDE`` = 10 points: the size of a mark set where no box was found.
"""

from __future__ import annotations

import math
from typing import Any

import pymupdf

from app.engine.document import DocumentError
from app.engine.overlay import _number, _page_no, _unrotated_rect

MIN_SIDE, MAX_SIDE = 6.0, 30.0
MAX_RATIO = 1.25
SEARCH_RADIUS = 15.0
DEFAULT_SIDE = 10.0
MAX_MARKS = 100
MARKS = ("point", "coche", "croix")
SQUARE_MARKS = ("coche", "croix")
_CLOSE = 0.5  # points: a path whose last point is this near its first is closed


def _closed(path: dict) -> bool:
    items = path.get("items") or []
    if not items:
        return False
    if path.get("closePath") or any(item[0] in ("re", "qu") for item in items):
        return True
    first, last = items[0][1], items[-1][-1]
    return abs(first.x - last.x) <= _CLOSE and abs(first.y - last.y) <= _CLOSE


def _kind(path: dict) -> str | None:
    """"circle", "square" or None for a drawn path."""
    if path.get("type") not in ("s", "fs") or not _closed(path):
        return None  # a mark (filled dot, open tick, cross) is never a box
    rect = pymupdf.Rect(path["rect"])
    w, h = rect.width, rect.height
    if not (MIN_SIDE <= w <= MAX_SIDE and MIN_SIDE <= h <= MAX_SIDE):
        return None
    if max(w, h) > MAX_RATIO * min(w, h):
        return None
    ops = {item[0] for item in path["items"]}
    if "c" in ops:
        return "circle"
    return "square"


def shapes(doc: pymupdf.Document, page_no: int) -> list[dict]:
    """The boxes drawn on a page: kind, center, side and rect, in unrotated points."""
    found = []
    for path in doc[page_no].get_drawings():
        kind = _kind(path)
        if kind is None:
            continue
        rect = pymupdf.Rect(path["rect"])
        found.append({"kind": kind, "center": [(rect.x0 + rect.x1) / 2, (rect.y0 + rect.y1) / 2],
                      "side": min(rect.width, rect.height),
                      "rect": [rect.x0, rect.y0, rect.x1, rect.y1]})
    return found


WRITTEN = frozenset("xX\u00d7\u2611\u2612\u2713\u2714\u2715\u2716\u2717\u2718\u25a0\u25cf")


def written_marks(doc: pymupdf.Document, page_no: int) -> list[list[float]]:
    """The centers of the marks written as a character alone (an X typed in a box, a ✔ of a font)."""
    return [[(w[0] + w[2]) / 2, (w[1] + w[3]) / 2]
            for w in doc[page_no].get_text("words") if w[4] in WRITTEN]


def marks_on(doc: pymupdf.Document, page_no: int) -> list[dict]:
    """Every small drawing of a page (box or mark), for the reading of a written mark."""
    out = []
    for path in doc[page_no].get_drawings():
        rect = pymupdf.Rect(path["rect"])
        if rect.width > MAX_SIDE or rect.height > MAX_SIDE:
            continue
        out.append({"type": path.get("type"), "kind": _kind(path),
                    "ops": [item[0] for item in path.get("items") or []],
                    "center": [(rect.x0 + rect.x1) / 2, (rect.y0 + rect.y1) / 2],
                    "rect": [rect.x0, rect.y0, rect.x1, rect.y1]})
    return out


def _mark(value: Any, allowed: tuple) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise DocumentError("bad_mark", f"mark must be one of {allowed}: {value!r}")
    return value


def _point(doc: pymupdf.Document, page_no: int, x: Any, y: Any) -> tuple[float, float]:
    x, y = _number(x, "x"), _number(y, "y")
    area = _unrotated_rect(doc[page_no])
    if not (area.x0 - 0.5 <= x <= area.x1 + 0.5 and area.y0 - 0.5 <= y <= area.y1 + 0.5):
        raise DocumentError("out_of_page", "the position is outside the page")
    return x, y


def find(doc: pymupdf.Document, page: Any, x: Any, y: Any, mark: Any) -> dict:
    """The mark a click at (x, y) would set: on the nearest box within the radius, else at the click.

    ``mark`` is the choice of the user for a square box ("coche" or "croix"); a
    round box always gets a "point".
    """
    page_no = _page_no(doc, page)
    x, y = _point(doc, page_no, x, y)
    square_mark = _mark(mark, SQUARE_MARKS)
    best, best_key = None, None
    for shape in shapes(doc, page_no):
        r = pymupdf.Rect(shape["rect"])
        dx = max(r.x0 - x, 0.0, x - r.x1)
        dy = max(r.y0 - y, 0.0, y - r.y1)
        edge = math.hypot(dx, dy)
        if edge > SEARCH_RADIUS:
            continue
        key = (edge, math.hypot(shape["center"][0] - x, shape["center"][1] - y))
        if best_key is None or key < best_key:
            best, best_key = shape, key
    if best is None:
        return {"page": page_no, "shape": None, "x": x, "y": y, "side": DEFAULT_SIDE,
                "mark": square_mark}
    return {"page": page_no, "shape": best, "x": best["center"][0], "y": best["center"][1],
            "side": best["side"], "mark": "point" if best["kind"] == "circle" else square_mark}


def check_marks(doc: pymupdf.Document, page: Any, marks: Any) -> dict:
    """Validate the marks to write on one page; return the arguments of ``write_marks``."""
    page_no = _page_no(doc, page)
    if not isinstance(marks, list) or not marks:
        raise DocumentError("invalid_input", "marks must be a non empty list")
    if len(marks) > MAX_MARKS:
        raise DocumentError("too_many_marks", f"at most {MAX_MARKS} marks at once")
    out = []
    for item in marks:
        if not isinstance(item, dict):
            raise DocumentError("invalid_input", "each mark must be an object")
        x, y = _point(doc, page_no, item.get("x"), item.get("y"))
        side = _number(item.get("side"), "side")
        if not MIN_SIDE <= side <= MAX_SIDE:
            raise DocumentError("side_out_of_range", f"side must be within {MIN_SIDE} and {MAX_SIDE}")
        out.append({"x": x, "y": y, "side": side, "mark": _mark(item.get("mark"), MARKS)})
    return {"page": page_no, "marks": out}


def write_marks(doc: pymupdf.Document, page: int, marks: list[dict]) -> None:
    """Draw every mark centered on its point, in the content of the page."""
    pg = doc[page]
    to_shown, to_page = pg.rotation_matrix, pg.derotation_matrix
    shape = pg.new_shape()
    for m in marks:
        x, y, side = m["x"], m["y"], m["side"]
        if m["mark"] == "point":
            shape.draw_circle(pymupdf.Point(x, y), side * 0.3)
            shape.finish(fill=(0, 0, 0), color=None, width=0)
            continue
        c = pymupdf.Point(x, y) * to_shown
        h = side * 0.35  # half extent of the tick or the cross: 70 % of the box
        width = max(0.8, side * 0.12)

        def at(u: float, v: float) -> pymupdf.Point:
            return pymupdf.Point(c.x + u * h, c.y + v * h) * to_page

        if m["mark"] == "coche":
            shape.draw_polyline([at(-1, 0.05), at(-0.3, 0.75), at(1, -0.8)])
        else:
            shape.draw_line(at(-1, -1), at(1, 1))
            shape.draw_line(at(-1, 1), at(1, -1))
        shape.finish(color=(0, 0, 0), fill=None, width=width, lineCap=1, lineJoin=1, closePath=False)
    shape.commit()
