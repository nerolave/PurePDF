"""Step 51, B01: on a turned page, ``_zone`` clipped a mark by ``page.rect``.

Defect: the rectangles of a mark travel in the space of the UNROTATED page (``Annot.rect``,
``get_text("words")``), but ``structure._zone`` clipped them by ``page.rect``, the page as
shown, turned. On a page turned by 90 or 270 degrees, a word beyond the turned width was
refused (``structure_bad_zone``) by « Zone à masquer » and by « Chercher et masquer », and
a word across that width got a clipped mark: « Appliquer » then left the end of the word in
the file. ``change_mark`` clipped the same way.

Expected (rule of the step): what a mark shows covered is exactly what « Appliquer » erases,
in the space of the unrotated page, whatever the rotation and the CropBox. A mark covers the
whole word, and the saved file holds no letter of it. A mark posed before the page is turned
stays on what it covers, and applying it erases that.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, pages, structure

FAR = "LOINTAIN"       # wholly beyond the turned width (x from 450 on an unrotated width of 600)
ACROSS = "FRONTALIER"  # across the turned width (x from 370 to beyond 400)
KEPT = "Bonjour"


def _landscape(rotation: int, cropped: bool) -> bytes:
    """A landscape page (600 x 400 shown unrotated), turned by ``rotation``; ``cropped``: its
    CropBox does not start at 0 0."""
    doc = pymupdf.open()
    if cropped:
        page = doc.new_page(width=700, height=520)
        page.set_cropbox(pymupdf.Rect(60, 70, 660, 470))
    else:
        page = doc.new_page(width=600, height=400)
    page.insert_text((450, 100), FAR, fontsize=16)
    page.insert_text((370, 200), ACROSS, fontsize=16)
    page.insert_text((50, 300), KEPT, fontsize=16)
    page.set_rotation(rotation)
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture(autouse=True)
def closed():
    yield
    document.close()


CASES = [(r, c) for r in (90, 270) for c in (False, True)]


def rev() -> int:
    return document.info()["revision"]


def word(text: str) -> pymupdf.Rect:
    with document.locked() as doc:
        return pymupdf.Rect(next(w for w in doc[0].get_text("words") if w[4] == text)[:4])


def mark_rects() -> list[pymupdf.Rect]:
    with document.locked() as doc:
        return [pymupdf.Rect(a.rect) for a in doc[0].annots(types=[pymupdf.PDF_ANNOT_REDACT])]


def covers(mark: pymupdf.Rect, target: pymupdf.Rect) -> bool:
    return all(abs(a - b) < 0.05 for a, b in zip(mark, target))


def saved_text(tmp_path) -> tuple[str, bytes]:
    path = tmp_path / "out.pdf"
    document.save(str(path))
    out = pymupdf.open(path)
    text = out[0].get_text()
    raw = b"".join((out.xref_stream(x) or b"") for x in range(1, out.xref_length()) if out.xref_is_stream(x))
    out.close()
    return text, raw


def check_erased(tmp_path) -> None:
    text, raw = saved_text(tmp_path)
    for gone in (FAR, ACROSS):
        assert gone not in text, f"« {gone} » stays in the saved file: {text!r}"
        for part in (gone[:4], gone[-4:]):
            assert part not in text, f"a part « {part} » of « {gone} » stays: {text!r}"
    assert KEPT in text


@pytest.mark.parametrize("rotation,cropped", CASES)
def test_marks_drawn_on_a_turned_page_cover_every_word_and_apply_erases_them(rotation, cropped, tmp_path):
    document.open_bytes(_landscape(rotation, cropped), name="paysage.pdf", discard=True)
    targets = [word(FAR), word(ACROSS)]
    structure.add_marks([{"page": 0, "rects": [list(t)]} for t in targets], rev(), "draw")
    got = mark_rects()
    assert len(got) == 2 and all(any(covers(g, t) for g in got) for t in targets), (got, targets)
    structure.apply_redactions(0, rev())
    check_erased(tmp_path)


@pytest.mark.parametrize("rotation,cropped", CASES)
def test_chercher_et_masquer_on_a_turned_page_covers_every_word(rotation, cropped, tmp_path):
    document.open_bytes(_landscape(rotation, cropped), name="paysage.pdf", discard=True)
    items = []
    for text in (FAR, ACROSS):
        found = structure.find([], text)
        assert len(found["occurrences"]) == 1, found
        items += [{"page": o["page"], "rects": o["rects"]} for o in found["occurrences"]]
    structure.add_marks(items, rev(), "selection")
    got = mark_rects()
    assert len(got) == 2 and all(any(covers(g, word(t)) for g in got) for t in (FAR, ACROSS)), got
    structure.apply_redactions(0, rev())
    check_erased(tmp_path)


@pytest.mark.parametrize("rotation,cropped", CASES)
def test_a_mark_moved_on_a_turned_page_is_not_clipped(rotation, cropped, tmp_path):
    document.open_bytes(_landscape(rotation, cropped), name="paysage.pdf", discard=True)
    structure.add_marks([{"page": 0, "rects": [[10, 10, 40, 30]]}], rev(), "draw")
    [mark] = structure.marks()["marks"]
    target = word(ACROSS) | word(FAR)
    structure.change_mark(0, mark["xref"], list(target), rev(), "resize")
    [got] = mark_rects()
    assert covers(got, target), (got, target)
    structure.apply_redactions(0, rev())
    check_erased(tmp_path)


@pytest.mark.parametrize("turn", (90, 270, 180))
def test_a_mark_posed_then_the_page_turned_stays_on_what_it_covers(turn, tmp_path):
    document.open_bytes(_landscape(0, True), name="paysage.pdf", discard=True)
    targets = [word(FAR), word(ACROSS)]
    structure.add_marks([{"page": 0, "rects": [list(t)]} for t in targets], rev(), "draw")
    pages.rotate([0], turn, rev())
    with document.locked() as doc:
        assert doc[0].rotation == turn
    # the marks the page shows (given in the space of the unrotated page) are still on the words
    shown = [pymupdf.Rect(m["rect"]) for m in structure.marks()["marks"]]
    assert all(any(covers(s, t) for s in shown) for t in targets), (shown, targets)
    assert all(any(covers(s, word(t)) for s in shown) for t in (FAR, ACROSS))
    structure.apply_redactions(None, rev())
    check_erased(tmp_path)
