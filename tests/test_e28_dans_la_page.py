"""Step 28 (recette 28, point 4): a text of the tool Texte whose letters all lie inside the page
is still accepted, even when it nearly touches the right or the bottom edge, and is written as
before the step.

These tests pass before the step too: they keep the refusal of step 28 from catching a text that
fits. Each text is laid against the edge of the displayed page, by the width the font gives (two
points of margin), on pages turned by 0, 90, 180 and 270 degrees and on a page whose CropBox is
smaller than its MediaBox (tests/fixtures/e28_pdfs.py). « As before » is read as step 19 reads
it: the plain text lands where the old route /api/overlay/text writes it, within half a point.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, overlay, textlayer
from fixtures import e28_pdfs

SIZE = 20
TEXT = "Tout juste"
PAGES = {"droite": 0, "90": 1, "180": 2, "270": 3, "recadree": e28_pdfs.CROPPED}


def _open() -> None:
    document.close()
    document.open_bytes(e28_pdfs.turned_pdf(), name="e28.pdf")


def _corner(page_no: int, side: str, text: str, bold: bool) -> tuple[float, float]:
    """The point (unrotated page) where ``text`` ends 2 pt from the right edge, or where its
    descenders end 2 pt above the bottom edge, of the displayed page."""
    font = pymupdf.Font("hebo" if bold else "helv")
    with document.locked() as doc:
        page = doc[page_no]
        w, h = page.rect.width, page.rect.height
        derot = page.derotation_matrix
    width = font.text_length(text, SIZE)
    if side == "droite":
        sx, sy = w - width - 2, 200
    else:
        sx, sy = 40, h - SIZE * (font.ascender - font.descender) - 2
    p = pymupdf.Point(sx, sy) * derot
    return round(p.x, 3), round(p.y, 3)


def _area(page_no: int) -> pymupdf.Rect:
    with document.locked() as doc:
        page = doc[page_no]
        r = page.rect * page.derotation_matrix
    r.normalize()
    return r


def _words(page_no: int, word: str) -> list:
    with document.locked() as doc:
        return [w[:4] for w in doc[page_no].get_text("words") if w[4] == word]


@pytest.mark.parametrize("where", list(PAGES))
@pytest.mark.parametrize("side", ["droite", "bas"])
@pytest.mark.parametrize("bold", [False, True], ids=["simple", "gras"])
def test_a_text_against_the_edge_is_accepted_and_read_back(bold, side, where):
    _open()
    page_no = PAGES[where]
    x, y = _corner(page_no, side, TEXT, bold)
    made = textlayer.add({"page": page_no, "x": x, "y": y, "text": TEXT, "font": "helv", "size": SIZE,
                          "color": "#1e3c8c", "bold": bold})
    o = next(o for o in textlayer.list_objects(page_no)["objects"] if o["id"] == made["id"])
    assert o["editable"] and o["settings"]["text"] == TEXT
    assert _area(page_no).contains(pymupdf.Rect(o["rect"])), (o["rect"], _area(page_no))
    assert _words(page_no, "juste"), "the last word is not read back"
    assert document.info()["undo_label"] == "Ajout de texte"


@pytest.mark.parametrize("where", list(PAGES))
def test_a_plain_text_against_the_right_edge_lands_where_the_old_route_writes_it(where):
    _open()
    page_no = PAGES[where]
    x, y = _corner(page_no, "droite", TEXT, False)
    with document.locked() as doc:
        args = overlay.check_text(doc, page_no, x, y, TEXT, "helv", SIZE, "#000000")
    document.apply("add_text", lambda d: overlay.insert_text(d, **args), label="Ajout de texte")
    old = _words(page_no, "juste")
    document.undo()
    textlayer.add({"page": page_no, "x": x, "y": y, "text": TEXT, "font": "helv", "size": SIZE,
                   "color": "#000000"})
    new = _words(page_no, "juste")
    assert len(old) == len(new) == 1, (old, new)
    assert all(abs(a - b) <= 0.5 for a, b in zip(old[0], new[0])), (old, new)


def test_a_bold_text_at_the_top_left_corner_is_accepted():
    # the ink of a bold « a » laid at x = 0 starts a fraction of a point left of its advance
    _open()
    made = textlayer.add({"page": 0, "x": 0, "y": 0, "text": "angle", "font": "helv", "size": 30,
                          "color": "#000000", "bold": True})
    assert any(o["id"] == made["id"] for o in textlayer.list_objects(0)["objects"])
