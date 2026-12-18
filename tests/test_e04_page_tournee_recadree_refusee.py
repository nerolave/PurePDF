"""Defect (security pass, tour 3 of step 04): no word can be corrected on a rotated page with a cropbox.

On a page rotated by 90, 180 or 270 degrees whose cropbox is shorter than its
mediabox (a scan or a landscape page cropped by a program), every correction fails
with ``operation_failed`` ("letters drawn as nothing"): the new text is written
away from the old one by the difference of the two box heights (130 pt here; seen
with the ink check of ``run()`` turned off), so the ink check, added this tour,
finds no ink where the letters should be and the operation is undone.

Expected (recipe 5 and 7): the word is replaced, the new text written at the
origin of the old one (0.5 pt), page rotated included.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, textedit

NEW = "Avoir"


def rotated_cropped_pdf(rotation: int) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((100, 300), "Ligne Facture horizontale", fontsize=14, fontname="helv")
    page.set_cropbox(pymupdf.Rect(0, 0, 595, 712))
    page.set_rotation(rotation)
    return doc.tobytes()


def origin_of(page: pymupdf.Page, first: str, near: pymupdf.Rect):
    for block in page.get_text("rawdict")["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                for ch in span["chars"]:
                    if ch["c"] == first and pymupdf.Rect(ch["bbox"]).intersects(near):
                        return pymupdf.Point(ch["origin"])
    return None


@pytest.mark.parametrize("rotation", [90, 180, 270])
def test_a_word_of_a_rotated_cropped_page_is_replaced_in_place(rotation):
    data = rotated_cropped_pdf(rotation)
    # Precondition, read apart: rotated page, cropbox shorter than the mediabox, the word read.
    src = pymupdf.open("pdf", data)
    page = src[0]
    assert page.rotation == rotation and page.cropbox.height < page.mediabox.height
    r = pymupdf.Rect([w for w in page.get_text("words") if w[4] == "Facture"][0][:4])
    old_origin = origin_of(page, "F", r)
    assert old_origin is not None

    document.open_bytes(data, name="tournee.pdf")
    point = [(r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2]
    try:
        textedit.replace(0, [point], NEW, document.info()["revision"])
    except document.DocumentError as exc:
        pytest.fail(f"rotation {rotation}: the correction of 'Facture' is refused: "
                    f"{exc.code} {exc.detail}")
    with document.locked() as doc:
        page = doc[0]
        assert "Facture" not in page.get_text()
        hit = page.search_for(NEW)
        assert hit, page.get_text()
        new_origin = origin_of(page, "A", hit[0])
    assert abs(new_origin.x - old_origin.x) <= 0.5 and abs(new_origin.y - old_origin.y) <= 0.5, (
        old_origin, new_origin)
