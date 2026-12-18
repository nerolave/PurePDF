"""Fix « cellule une ligne »: a one-line cell of a drawn table uses the free width of its cell.

Defect (human, 2026-11-28): in a table drawn with rules, « Corriger » on a cell of one
line took the width of the old text as the width to fill. One word more did not fit, the
horizontal rule under the cell left no room to wrap, and the text was reduced although the
cell was free up to its right rule.

Expected: the rewritten text may reach the vertical rule of its cell, less the gap the text
had on its aligned side (2 pt for a centred text), before any reduction; it never crosses
a rule, nor a neighbour text. Out of a table nothing changes.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, richtext
from test_e07_richtext import norm, plain, rects

X = [50.0, 250.0, 450.0, 545.0]  # vertical rules
Y = [600.0, 620.0, 700.0]  # horizontal rules
SIZE, GAP = 10.0, 4.0
LEFT_TEXT, RIGHT_TEXT, CENTRE_TEXT = "Nom du client", "Montant du", "Etat connu"
FREE_TEXT = "Zoulou une ligne libre"
TWO_TEXT, NEIGHBOUR = "Kilo debut", "Lima voisin"
UNDER = ("Mike dessous", "Oscar bas")


def _length(text: str) -> float:
    return pymupdf.get_text_length(text, "helv", SIZE)


def table_pdf(rotation: int = 0, boxes: bool = False) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((54, 500), FREE_TEXT, fontname="helv", fontsize=SIZE)
    if boxes:  # every cell a stroked rectangle of its own
        for x0, x1 in zip(X, X[1:]):
            for y0, y1 in zip(Y, Y[1:]):
                page.draw_rect(pymupdf.Rect(x0, y0, x1, y1), width=0.5)
    else:
        for y in Y:
            page.draw_line((X[0], y), (X[-1], y), width=0.5)
        for x in X:
            page.draw_line((x, Y[0]), (x, Y[-1]), width=0.5)
    base = Y[0] + 14
    page.insert_text((X[0] + GAP, base), LEFT_TEXT, fontname="helv", fontsize=SIZE)
    page.insert_text((X[2] - GAP - _length(RIGHT_TEXT), base), RIGHT_TEXT, fontname="helv", fontsize=SIZE)
    page.insert_text(((X[2] + X[3] - _length(CENTRE_TEXT)) / 2, base), CENTRE_TEXT, fontname="helv", fontsize=SIZE)
    # second row: one cell holds two columns of two texts, no rule between them
    for k, pair in enumerate(((TWO_TEXT, NEIGHBOUR), UNDER)):
        page.insert_text((X[0] + GAP, Y[1] + 14 + 46 * k), pair[0], fontname="helv", fontsize=SIZE)
        page.insert_text((X[0] + 120, Y[1] + 14 + 46 * k), pair[1], fontname="helv", fontsize=SIZE)
    if rotation:
        page.set_rotation(rotation)
    data = doc.tobytes()
    doc.close()
    return data


def _open(**kw) -> dict:
    document.open_bytes(table_pdf(**kw), name="cellule.pdf")
    return richtext.analyze(0)


def _block(a: dict, text: str) -> dict:
    return next(b for b in a["blocks"] if norm(b["text"]) == text)


def _written(new: str) -> list:
    """(x0, y0, x1, y1, size) of the letters of ``new`` now on the page (MuPDF reads a turned
    page in its unrotated space)."""
    words = set(new.split())
    out = []
    with document.locked() as doc:
        page = doc[0]
        for blk in page.get_text("dict")["blocks"]:
            for line in blk.get("lines", []):
                for span in line["spans"]:
                    if span["text"].strip() and set(span["text"].split()) <= words:
                        r = pymupdf.Rect(span["bbox"])
                        out.append((r.x0, r.y0, r.x1, r.y1, span["size"]))
    return out


def _edit(a: dict, old: str, new: str, **kw) -> tuple[dict, list]:
    b = _block(a, old)
    res = richtext.edit(0, rects(b), plain(b, new), revision=a["revision"], **kw)
    return res, _written(new)


def test_the_made_up_cells_are_blocks_of_one_line():
    a = _open()
    for text in (LEFT_TEXT, RIGHT_TEXT, CENTRE_TEXT, TWO_TEXT, NEIGHBOUR, FREE_TEXT, *UNDER):
        assert len(_block(a, text)["lines"]) == 1, text


@pytest.mark.parametrize("boxes", [False, True])
def test_a_word_more_in_a_cell_of_one_line_keeps_its_size(boxes):
    a = _open(boxes=boxes)
    new = LEFT_TEXT + " connu depuis"
    assert X[0] + GAP + _length(new) < X[1] - GAP  # precondition: it fits in the cell
    res, spans = _edit(a, LEFT_TEXT, new)
    assert res["factor"] == 1.0 and not res["reduced"] and not res["grown"], res
    assert spans and all(abs(s[4] - SIZE) < 0.01 for s in spans), spans
    assert abs(min(s[0] for s in spans) - (X[0] + GAP)) < 0.6  # the left edge has not moved
    assert max(s[2] for s in spans) <= X[1] - GAP + 0.6
    assert all(Y[0] < s[1] and s[3] < Y[1] + 3 for s in spans)  # still one line of the first row
    assert norm(_block(richtext.analyze(0), new)["text"]) == new


def test_a_text_wider_than_the_cell_is_still_reduced_and_never_crosses_the_rule():
    a = _open()
    new = LEFT_TEXT + " connu depuis le mois de mars dernier"
    assert X[0] + GAP + _length(new) > X[1]  # precondition: wider than the cell
    res, spans = _edit(a, LEFT_TEXT, new)
    assert res["reduced"] and res["factor"] < 1.0, res
    assert max(s[2] for s in spans) <= X[1] - GAP + 0.6, spans
    assert min(s[0] for s in spans) >= X[0] + GAP - 0.6


def test_a_text_far_too_long_for_the_cell_is_refused_as_before():
    a = _open()
    with pytest.raises(Exception) as err:
        _edit(a, LEFT_TEXT, " ".join(["interminable"] * 40))
    assert getattr(err.value, "code", "") == "richtext_too_long"


def test_a_cell_aligned_right_grows_to_the_left():
    a = _open()
    new = "Total du " + RIGHT_TEXT.lower() + " net"
    res, spans = _edit(a, RIGHT_TEXT, new, align="droite")
    assert res["factor"] == 1.0, res
    assert abs(max(s[2] for s in spans) - (X[2] - GAP)) < 0.6  # the right edge has not moved
    assert min(s[0] for s in spans) >= X[1] + GAP - 0.6


def test_a_centred_cell_grows_on_both_sides_around_its_middle():
    a = _open()
    new = CENTRE_TEXT + " ici"
    assert _length(new) < X[3] - X[2] - 4.0
    res, spans = _edit(a, CENTRE_TEXT, new, align="centre")
    assert res["factor"] == 1.0, res
    lo, hi = min(s[0] for s in spans), max(s[2] for s in spans)
    assert abs((lo + hi) / 2 - (X[2] + X[3]) / 2) < 0.6
    assert lo >= X[2] + 2.0 - 0.6 and hi <= X[3] - 2.0 + 0.6


def test_a_centred_text_too_wide_never_crosses_a_rule():
    a = _open()
    new = CENTRE_TEXT + " ici et encore la"
    assert _length(new) > X[3] - X[2]
    res, spans = _edit(a, CENTRE_TEXT, new, align="centre")
    assert res["reduced"], res
    assert min(s[0] for s in spans) >= X[2] + 1.4 and max(s[2] for s in spans) <= X[3] - 1.4


def test_the_text_stops_before_a_neighbour_text_of_the_same_cell():
    a = _open()
    new = TWO_TEXT + " et la suite du texte"
    assert X[0] + GAP + _length(new) > X[0] + 120  # precondition: it would run into the neighbour
    res, spans = _edit(a, TWO_TEXT, new)  # the row is high: the text wraps under itself
    assert max(s[2] for s in spans) <= X[0] + 120 - richtext.GUTTER * SIZE + 0.6, spans
    again = richtext.analyze(0)  # further than a gutter: the neighbour is still a text of its own
    assert norm(_block(again, NEIGHBOUR)["text"]) == NEIGHBOUR and _block(again, new)


def test_a_word_more_before_a_neighbour_text_keeps_its_size():
    a = _open()
    new = TWO_TEXT + " ici"
    assert X[0] + GAP + _length(new) < X[0] + 120 - 2 * richtext.GUTTER * SIZE
    res, spans = _edit(a, TWO_TEXT, new)
    assert res["factor"] == 1.0 and not res["grown"], res
    assert norm(_block(richtext.analyze(0), NEIGHBOUR)["text"]) == NEIGHBOUR


def test_a_line_out_of_any_table_is_written_as_on_the_parent_commit():
    """Pinned on the parent commit a4a704d: the free line wraps under itself in the width
    of its old text, at its size."""
    a = _open()
    new = FREE_TEXT + " sans filet"
    res, spans = _edit(a, FREE_TEXT, new)
    assert (res["factor"], res["reduced"], res["grown"]) == (1.0, False, True), res
    got = sorted((round(s[0], 1), round(s[1], 1), round(s[2], 1), round(s[3], 1)) for s in spans)
    assert got == PARENT_FREE, got


PARENT_FREE = [(54.0, 489.2, 149.6, 503.0), (54.0, 501.2, 93.5, 515.0)]


@pytest.mark.parametrize("rotation", [90, 270])
def test_a_cell_of_a_rotated_page_uses_its_width_too(rotation):
    a = _open(rotation=rotation)
    new = LEFT_TEXT + " connu depuis"
    res, spans = _edit(a, LEFT_TEXT, new)
    assert res["factor"] == 1.0 and not res["grown"], res
    assert abs(min(s[0] for s in spans) - (X[0] + GAP)) < 0.6
    assert max(s[2] for s in spans) <= X[1] - GAP + 0.6
    assert all(Y[0] < s[1] and s[3] < Y[1] + 3 for s in spans)


# ---- the room of the cell, given to the page ------------------------------------------------

def test_a_cell_of_one_line_tells_the_page_the_room_of_each_alignment():
    """``room`` of the block: the displayed rectangle an edit may fill, so the page shows
    the width the engine will write in."""
    a = _open()
    left, right, centre = (_block(a, t) for t in (LEFT_TEXT, RIGHT_TEXT, CENTRE_TEXT))
    assert set(left["room"]) == {"gauche", "centre", "droite"}
    r = left["room"]["gauche"]
    assert abs(r[0] - left["display_rect"][0]) < 0.01 and abs(r[2] - (X[1] - GAP)) < 0.01, r
    assert r[1] == left["display_rect"][1] and r[3] == left["display_rect"][3]
    r = right["room"]["droite"]
    assert abs(r[2] - right["display_rect"][2]) < 0.01 and abs(r[0] - (X[1] + GAP)) < 0.6, r
    r = centre["room"]["centre"]
    assert abs(r[0] - (X[2] + 2.0)) < 0.01 and abs(r[2] - (X[3] - 2.0)) < 0.01, r


@pytest.mark.parametrize("old, align", [(LEFT_TEXT, "gauche"), (RIGHT_TEXT, "droite"), (CENTRE_TEXT, "centre")])
def test_the_room_told_is_the_one_the_edit_fills(old, align):
    """One source: a text as wide as the room told, less 1 pt, is written on one line at
    its size, inside that room."""
    a = _open()
    room = _block(a, old)["room"][align]
    new = old
    while _length(new + " mmm") < room[2] - room[0] - 1.0:
        new += " mmm"
    while _length(new + "i") < room[2] - room[0] - 1.0:
        new += "i"
    assert new != old
    res, spans = _edit(a, old, new, align=align)
    assert res["factor"] == 1.0 and not res["grown"], res
    assert min(s[0] for s in spans) >= room[0] - 0.6 and max(s[2] for s in spans) <= room[2] + 0.6, (spans, room)


def test_no_room_is_told_out_of_a_table_nor_for_a_cell_of_several_lines():
    a = _open()
    assert "room" not in _block(a, FREE_TEXT)
    import test_fix_paragraphes_tableau as parent
    document.open_bytes(parent.table_pdf(), name="tableau.pdf")
    b = richtext.analyze(0)
    several = [x for x in b["blocks"] if len(x["lines"]) > 1]
    assert several and not any("room" in x for x in several)
    assert "room" not in next(x for x in b["blocks"] if x["text"].startswith("Zoulou"))
