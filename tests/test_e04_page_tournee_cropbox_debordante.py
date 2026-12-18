"""Defect (security pass of tour 5, step 04): a rotated page whose CropBox is larger than
its MediaBox, or a rotated page with /UserUnit, cannot be corrected.

The word is clicked where the page shows it: its displayed rectangle (``fz_run_page``,
the page transform of the rendering) turned into unrotated coordinates by the
derotation matrix the server gives to ``core.js`` (``Editor.onPageClick``). ``locate``
finds the word, but ``replace`` ends in ``operation_failed`` ("the old text is still in
the corrected rectangle"): the redaction does not land on the word. The same page
without rotation is corrected (precondition of the variant without rotation below).

Expected (recipe points 6 and 7, B16): the word is replaced, its old text is gone
from the page and the new text is read at its place, as on any rotated page.
"""

from __future__ import annotations

import weakref

import pymupdf
import pytest
from pymupdf import mupdf

from app.engine import document, textedit


def _pdf(rotation: int, cropbox: str | None = None, userunit: float | None = None) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 300), "Objet Facture du mois", fontsize=12, fontname="helv")
    page.insert_text((72, 312), "Ligne dessous serrée", fontsize=12, fontname="helv")
    if cropbox:
        doc.xref_set_key(page.xref, "CropBox", cropbox)
    if userunit:
        doc.xref_set_key(page.xref, "UserUnit", str(userunit))
    if rotation:
        doc.xref_set_key(page.xref, "Rotate", str(rotation))
    data = doc.tobytes()
    doc.close()
    return data


def _click(data: bytes, word: str) -> list:
    """The point core.js sends for a click at the middle of ``word`` as displayed."""
    with pymupdf.open("pdf", data) as doc:
        page = doc[0]
        fzpage = page.this if isinstance(page.this, mupdf.FzPage) else page.this.super()
        stext = mupdf.FzStextPage(pymupdf.JM_rect_from_py(page.rect))
        dev = mupdf.fz_new_stext_device(stext, mupdf.FzStextOptions(pymupdf.TEXTFLAGS_WORDS))
        mupdf.fz_run_page(fzpage, dev, mupdf.FzMatrix(), mupdf.FzCookie())
        mupdf.fz_close_device(dev)
        tp = pymupdf.TextPage(stext)
        tp.parent = weakref.proxy(page)
        shown = [w for w in page.get_text("words", textpage=tp) if w[4] == word]
        if len(shown) != 1:  # precondition: not the AssertionError the xfail expects
            raise LookupError(shown)
        r = pymupdf.Rect(shown[0][:4])
        c = pymupdf.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2) * page.derotation_matrix
        return [[c.x, c.y]]


VARIANTS = {
    "cropbox_larger_rotate90": dict(rotation=90, cropbox="[-100 -100 800 1000]"),
    "cropbox_larger_rotate180": dict(rotation=180, cropbox="[-50 100 700 900]"),
    "userunit2_rotate90": dict(rotation=90, userunit=2),
}


@pytest.mark.parametrize("name", list(VARIANTS))
def test_rotated_page_with_a_cropbox_beyond_the_mediabox_is_corrected(name, tmp_path):
    data = _pdf(**VARIANTS[name])
    points = _click(data, "Facture")
    document.open_bytes(data, name=f"{name}.pdf", discard=True)
    # precondition, read apart: the click selects the word
    found = textedit.locate(0, points)["text"]
    if found != "Facture":  # not the AssertionError the xfail expects
        raise LookupError(found)

    try:
        textedit.replace(0, points, "Avoir", document.info()["revision"])
    except document.DocumentError as exc:
        # AssertionError, not pytest.fail: the strict xfail expects it
        raise AssertionError(f"{name}: correction refused: {exc.code} {exc.__cause__ or exc.detail}") from exc
    out = tmp_path / "out.pdf"
    document.save(str(out))
    with pymupdf.open(str(out)) as again:
        words = [w[4] for w in again[0].get_text("words")]
    assert "Facture" not in words and "Avoir" in words, words


@pytest.mark.parametrize("name", ["cropbox_larger", "userunit2"])
def test_same_pages_without_rotation_are_corrected(name, tmp_path):
    """Control: the same boxes without rotation are corrected."""
    kw = dict(VARIANTS[name + ("_rotate90")], rotation=0)
    data = _pdf(**kw)
    points = _click(data, "Facture")
    document.open_bytes(data, name=f"{name}.pdf", discard=True)
    textedit.replace(0, points, "Avoir", document.info()["revision"])
    with document.locked() as doc:
        words = [w[4] for w in doc[0].get_text("words")]
    assert "Facture" not in words and "Avoir" in words, words


@pytest.mark.parametrize("name", list(VARIANTS))
def test_the_fill_of_an_erase_lands_on_the_word(name):
    """Same category (step 23): the paper colour ``erase`` paints (scans, step 05, and
    redaction marks, step 06) lands where the word is displayed, not elsewhere."""
    data = _pdf(**VARIANTS[name])
    centre = pymupdf.Point(_click(data, "Facture")[0])
    with pymupdf.open("pdf", data) as doc:
        page = doc[0]
        word = [w for w in textedit.page_words(page) if w.text == "Facture"][0]
        band = pymupdf.Rect(word.rect)
        band.y1 = band.y0 + 0.7 * band.height  # tight: the line below stays out
        if not band.contains(centre) and not band.intersects(pymupdf.Rect(centre, centre) + (-2, -2, 2, 2)):
            raise RuntimeError(f"precondition: {centre} far from {band}")
        textedit.erase(page, band, fill=(1, 0, 0))
        shown = centre * ~pymupdf.Matrix(page.derotation_matrix)
        pixel = page.get_pixmap().pixel(int(shown.x), int(shown.y))
    assert pixel[0] > 200 and pixel[1] < 60 and pixel[2] < 60, (name, pixel)
