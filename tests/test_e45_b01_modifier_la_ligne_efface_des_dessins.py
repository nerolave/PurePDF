"""Defect B01 of step 45: « Modifier la ligne » erased drawings of the PDF that looked, by their
shape alone, like a fill or a line of step 45.

Before the fix, every drawing of one item, a filled rectangle or a stroked straight line, lying where
step 45 draws a highlight or a strike for the edited line, was removed by a redaction of its own
rectangle: a table rule longer than the line went whole, out of the line too, a cell fill went, and any
small drawing wholly inside the rectangle went with it. Expected: only the fills and lines that step 45
wrote are removed, whatever their shape; a drawing of the PDF is never touched, even one of the very
shape of ours.
"""

from __future__ import annotations

import pymupdf

from app.engine import document, richtext

SIZE = 14.0
BASE = 200.0
TEXT = "Ligne entre deux filets"
YELLOW = "#fff176"
CELL = (0.85, 0.9, 1.0)  # a cell fill of the PDF, of the height step 45 gives its highlight
TINY = (0.9, 0.2, 0.2)  # a small mark of the PDF, wholly inside that height
RULE = (0.2, 0.2, 0.2)  # a rule of the PDF through the line, where step 45 strikes, longer than it


def _pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    # the drawings of the PDF come first, the letters over them, as a table of a word processor
    page.draw_rect(pymupdf.Rect(60, BASE - 0.8 * SIZE, 320, BASE + 0.2 * SIZE), color=None, fill=CELL, width=0)
    page.draw_rect(pymupdf.Rect(150, BASE - 0.5 * SIZE, 152, BASE - 0.4 * SIZE), color=None, fill=TINY, width=0)
    page.draw_line((40, BASE - 0.3 * SIZE), (540, BASE - 0.3 * SIZE), color=RULE, width=0.5)
    page.insert_text((72, BASE), TEXT, fontname="helv", fontsize=SIZE)
    page.insert_text((72, BASE + 60), "Une autre ligne plus bas", fontname="helv", fontsize=SIZE)
    data = doc.tobytes()
    doc.close()
    return data


def _origin() -> list:
    """(kind, rect, colour) of the drawings of the PDF on page 0, ours left out by colour."""
    with document.locked() as doc:
        out = []
        for d in doc[0].get_drawings():
            colour = d.get("fill") or d.get("color")
            if colour and any(all(abs(a - b) < 0.01 for a, b in zip(colour, c)) for c in (CELL, TINY, RULE)):
                out.append((d["type"], tuple(round(v, 2) for v in d["rect"]), tuple(round(v, 2) for v in colour)))
        return sorted(out)


def _line(text: str) -> dict:
    for b in richtext.analyze(0)["blocks"]:
        for ln in b["lines"]:
            if ln["text"].startswith(text):
                return ln
    raise AssertionError(text)


def _edit(text: str, new: str, **styles) -> None:
    ln = _line(text)
    s = ln["spans"][0]
    p = {"text": new, "font": s["font_id"], "size": s["size"], "bold": False, "italic": False,
         "underline": False, "color": s["color"], **styles}
    richtext.edit(0, [ln["rect"]], [p], revision=document.info()["revision"], mode="ligne")


def _styles(text: str) -> list:
    """(text, strike, highlight) of the passages of the line that starts with ``text``, as analysed."""
    return [(s["text"], s.get("strike", False), s.get("highlight")) for s in _line(text)["spans"]]


def _ours() -> list:
    with document.locked() as doc:
        return [d for d in doc[0].get_drawings() if d.get("fill")
                and all(abs(a - b) < 0.01 for a, b in zip(d["fill"], (1, 241 / 255, 118 / 255)))]


def test_the_line_tool_keeps_every_drawing_of_the_pdf_and_removes_only_its_own():
    document.close()
    document.open_bytes(_pdf(), name="b01.pdf")
    origin = _origin()
    assert len(origin) == 3, origin
    # a plain edit of the line: nothing of the PDF goes
    _edit("Ligne entre", "Ligne corrigée")
    assert _origin() == origin, ("plain edit", _origin(), origin)
    # the cell fill and the rule have the very shape of a highlight and a strike: never read as ours
    assert _styles("Ligne corrigée") == [("Ligne corrigée", False, None)], _styles("Ligne corrigée")
    # struck and highlighted: ours are added, the PDF keeps its own, the line reopened reads them
    _edit("Ligne corrigée", "Ligne barrée", strike=True, highlight=YELLOW)
    assert len(_ours()) == 1 and _origin() == origin, ("styled edit", _origin(), origin)
    assert _styles("Ligne barrée") == [("Ligne barrée", True, YELLOW)], _styles("Ligne barrée")
    # written again plain: our fill and line go, every drawing of the PDF stays whole
    with document.locked() as doc:
        count = len(doc[0].get_drawings())
    _edit("Ligne barrée", "Ligne simple")
    with document.locked() as doc:
        assert len(doc[0].get_drawings()) == count - 2, doc[0].get_drawings()
    assert _ours() == [] and _origin() == origin, ("rewritten plain", _origin(), origin)


def test_a_paragraph_reopened_reads_its_struck_and_highlighted_words_letter_by_letter():
    """« Modifier le paragraphe »: one word struck, another highlighted in green, the paragraph read
    again gives each its style and none to the words around them (B04 of step 45)."""
    document.close()
    document.open_bytes(_pdf(), name="b01.pdf")
    ln = _line("Ligne entre")
    s = ln["spans"][0]
    p = {"font": s["font_id"], "size": s["size"], "bold": False, "italic": False, "underline": False,
         "color": s["color"]}
    green = "#c5e1a5"
    passages = [{**p, "text": "Un "}, {**p, "text": "mot", "strike": True}, {**p, "text": " puis "},
                {**p, "text": "vert", "highlight": green}, {**p, "text": " fin"}]
    richtext.edit(0, [ln["rect"]], passages, revision=document.info()["revision"], mode="paragraphe")
    assert _styles("Un mot") == [("Un ", False, None), ("mot", True, None), (" puis ", False, None),
                                 ("vert", False, green), (" fin", False, None)], _styles("Un mot")
