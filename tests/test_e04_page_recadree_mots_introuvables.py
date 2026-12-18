"""Defect (security pass, tour 3 of step 04): on a cropped page, the words of a band are out of reach.

Since tour 3 the engine reads the words of the page through ``textedit._text``,
which runs the content streams into a text page whose bounds are
``page.cropbox``, a rectangle given relative to the mediabox, while the characters
come out relative to the cropbox (as ``get_text`` gives them). With the clip to
the page bounds of the text flags, every character closer to the top or left edge
of the visible page than the offset of the cropbox is dropped: the word is shown,
``get_text`` finds it, ``locate`` answers ``textedit_no_word`` ("no word here").

Expected (recipe 2 and 3): for a point on a word of the page, the engine returns
that word, wherever the cropbox of the page lies.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, textedit


def cropped_pdf() -> bytes:
    """A page whose cropbox starts 100 pt right of and 100 pt below the corner of the mediabox."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((120, 140), "Date 12/03/2024 Facture", fontsize=12, fontname="helv")
    page.insert_text((120, 400), "Milieu Montant 1234", fontsize=12, fontname="helv")
    page.insert_text((450, 400), "Droite", fontsize=12, fontname="helv")
    page.set_cropbox(pymupdf.Rect(100, 100, 500, 742))
    return doc.tobytes()


@pytest.mark.parametrize("word", ["Date", "12/03/2024", "Facture", "Montant", "Droite"])
def test_every_word_shown_on_a_cropped_page_can_be_located(word):
    data = cropped_pdf()
    # Precondition, read apart: the cropbox is offset, the word is on the visible page.
    src = pymupdf.open("pdf", data)
    page = src[0]
    assert page.cropbox.tl != page.mediabox.tl, page.cropbox
    hits = [w for w in page.get_text("words") if w[4] == word]
    assert len(hits) == 1, page.get_text("words")
    r = pymupdf.Rect(hits[0][:4])
    assert r in page.rect, (r, page.rect)

    document.open_bytes(data, name="recadree.pdf")
    point = [(r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2]
    try:
        found = textedit.locate(0, [point])
    except document.DocumentError as exc:
        pytest.fail(f"{word!r} shown at {tuple(round(v, 1) for v in r)} on the page "
                    f"(cropbox {page.cropbox}) is refused: {exc.code} {exc.detail}")
    assert found["text"] == word, found
