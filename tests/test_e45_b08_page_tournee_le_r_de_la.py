"""Defect B08 of step 45 (to be confirmed): on a turned page, the rectangle /R that ``_draw_marked``
writes and the frame of ``Line`` that ``_on_line`` compares it to were perhaps two different frames.

Had they been, the style would be lost when the line is read again and the fill would stay orphan
under the text written again. Expected, on a page turned by 90, 180 and 270 degrees as on a straight
one, with « Modifier la ligne » and « Modifier le paragraphe »: the struck and highlighted words read
back letter by letter, and the line written again without style keeps no line nor fill.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, richtext

GREEN = "#c5e1a5"


DIRS = {0: (1, 0), 90: (0, -1), 180: (-1, 0), 270: (0, 1)}


def _pdf(rotation: int, upright: bool) -> bytes:
    """Two lines on a page turned by ``rotation``: turned with it (a page turned in a viewer), or
    written turned the other way so that they read upright on the screen (a scanner turned page)."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    dx, dy = DIRS[rotation] if upright else (1, 0)
    o = (297 - 150 * dx, 421 - 150 * dy)
    for k, text in enumerate(["Ligne sur une page tournée", "Une autre ligne plus loin"]):
        at = (o[0] - 60 * k * dy, o[1] + 60 * k * dx)
        page.insert_text(at, text, fontname="helv", fontsize=14, rotate=rotation if upright else 0)
    page.set_rotation(rotation)
    data = doc.tobytes()
    doc.close()
    return data


def _line(start: str) -> dict:
    return next(ln for b in richtext.analyze(0)["blocks"] for ln in b["lines"] if ln["text"].startswith(start))


def _styles(start: str) -> list:
    return [(s["text"], s.get("strike", False), s.get("highlight")) for s in _line(start)["spans"]]


def _edit(start: str, passages: list, mode: str) -> None:
    ln = _line(start)
    s = ln["spans"][0]
    p = {"font": s["font_id"], "size": s["size"], "bold": False, "italic": False, "underline": False,
         "color": s["color"]}
    richtext.edit(0, [ln["rect"]], [{**p, **q} for q in passages], revision=document.info()["revision"], mode=mode)


def _drawings() -> list:
    with document.locked() as doc:
        return doc[0].get_drawings()


@pytest.mark.parametrize("mode", ["ligne", "paragraphe"])
@pytest.mark.parametrize("upright", [False, True])
@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_a_turned_page_reads_back_its_styles_and_keeps_no_orphan(rotation, upright, mode):
    document.close()
    document.open_bytes(_pdf(rotation, upright), name="b08.pdf")
    assert _drawings() == []
    with document.locked() as doc:
        dirs = {tuple(round(v) for v in ln["dir"]) for b in doc[0].get_text("dict")["blocks"] for ln in b["lines"]}
    assert dirs == {DIRS[rotation] if upright else (1, 0)}, dirs
    _edit("Ligne sur", [{"text": "Un "}, {"text": "mot", "strike": True}, {"text": " puis "},
                        {"text": "vert", "highlight": GREEN}, {"text": " fin"}], mode)
    want = [("Un ", False, None), ("mot", True, None), (" puis ", False, None), ("vert", False, GREEN),
            (" fin", False, None)]
    assert _styles("Un mot") == want, (rotation, mode, _styles("Un mot"))
    assert len(_drawings()) == 2, _drawings()
    _edit("Un mot", [{"text": "Un mot puis vert fin"}], mode)
    assert _styles("Un mot") == [("Un mot puis vert fin", False, None)], (rotation, mode, _styles("Un mot"))
    assert _drawings() == [], (rotation, mode, _drawings())
    assert _styles("Une autre") == [("Une autre ligne plus loin", False, None)]
