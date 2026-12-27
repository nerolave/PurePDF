"""Fix of 2026-12-27: « Rendre le texte modifiable » on a statement with a reference written sideways
in its margin (150 dpi). The words of the lines beside it were written half as large again and
squeezed, a word close under another was written over its own ink, and a code whose zeros were read
as letters replaced the right one. The page is invented: no true document."""

from __future__ import annotations

import os

import numpy as np
import pymupdf
import pytest

from app.engine import document, ocr, scanedit
from fixtures import e05_pdfs, e35_pdfs

NOTES = [(": Livraison prévue avant la fin du mois de mars.", 672), (": Article fabriqué sur commande.", 684),
         (": Le poids indiqué ne comprend pas celui de la palette.", 696)]
CODES = ["XX004100QB73", "XX0017340026"]


@pytest.fixture(autouse=True)
def languages(monkeypatch):
    monkeypatch.setenv(ocr.ENV, str(e05_pdfs.tessdata_dir()))
    yield
    scanedit.wait(60)
    document.close()


def statement(dpi: int = 150) -> bytes:
    src = pymupdf.open()
    page = src.new_page(width=595, height=842)
    for name, file in (("F0", "trebuc.ttf"), ("F1", "trebucbd.ttf"), ("F2", "arial.ttf"), ("F3", "cour.ttf")):
        page.insert_font(fontname=name, fontfile=os.path.join(e35_pdfs.FONTS, file))
    page.insert_text((14, 300), "Voici la liste des articles gardés dans notre entrepôt pour", fontsize=10, fontname="F0")
    page.insert_text((14, 312), "votre atelier, avec la quantité comptée la semaine passée.", fontsize=10, fontname="F0")
    for k, code in enumerate(CODES):
        page.insert_text((17, 450 + 14 * k), code, fontsize=8, fontname="F3")
        page.insert_text((120, 450 + 14 * k), "Chaise pliante en hêtre", fontsize=10, fontname="F0")
    for text, y in NOTES:
        page.insert_text((45, y), text, fontsize=10, fontname="F0")
    page.insert_text((17, 672), "**", fontsize=10, fontname="F0")
    page.insert_text((17, 684), "***", fontsize=10, fontname="F0")
    page.insert_text((17, 696), "Net", fontsize=10, fontname="F0")
    page.insert_text((14, 722), "Merci de nous prévenir par courrier si une quantité ne correspond pas à votre propre compte.",
                     fontsize=10, fontname="F0")
    page.insert_text((592, 740), "4 modeledoc 50718264093175 2 9", fontsize=7, fontname="F2", rotate=90)
    page.insert_text((9, 650), "0KD0", fontsize=7, fontname="F2", rotate=90)
    return e35_pdfs._scan(src, dpi, gray=False)


def visible() -> list:
    """(text, size, box) of each visible word written by the conversion."""
    with document.locked() as doc:
        return [("".join(chr(c[0]) for c in s["chars"]), s["size"], pymupdf.Rect(s["bbox"]))
                for s in doc[0].get_texttrace() if s["type"] != 3 and s["opacity"] > 0]


def picture(data: bytes | None, clip) -> np.ndarray:
    def of(page):
        pix = page.get_pixmap(dpi=200, clip=clip, colorspace=pymupdf.csGRAY)
        return np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.stride)[:, :pix.width].astype(int)
    if data is not None:
        return of(pymupdf.open("pdf", data)[0])
    with document.locked() as doc:
        return of(doc[0])


@pytest.fixture(params=["direct", "recognised first"])
def data(request) -> bytes:
    data = statement()
    document.close()
    document.open_bytes(data, name="releve.pdf")
    if request.param != "direct":
        ocr.recognise()
    job = scanedit.convert(scope="all")
    assert job["state"] == "done", job
    return data


def test_a_statement_with_a_reference_in_its_margin(data):
    words = visible()
    notes = [w for w in words if 660 < w[2].y0 and w[2].y1 < 705 and 40 < w[2].x0 < 580]
    # the lines beside the reference are made of text, at their size
    said = " ".join(t for t, _s, _r in notes)
    for word in ("Livraison", "Article", "commande.", "poids", "palette."):
        assert word in said, said
    sizes = [s for _t, s, _r in notes]
    assert max(sizes) <= 12 and min(sizes) >= 8.5, sorted(sizes)

    # the references written sideways are not touched
    for clip in (pymupdf.Rect(583, 600, 595, 745), pymupdf.Rect(0, 625, 10.5, 655)):
        assert (picture(data, clip) == picture(None, clip)).all(), clip
        assert not [w for w in words if w[2].intersects(clip + (1, 1, -1, -1))]

    # no word is made of the stars of the notes
    stars = "".join(t for t, _s, r in words if r.x1 < 40 and 660 < r.y0 and r.y1 < 688)
    assert not any(c.isalnum() for c in stars), stars

    # a code is never replaced by a reading that takes zeros for letters
    written = [t for t, _s, r in words if r.x0 < 100 and 440 < r.y0 < 470]
    assert all(t in CODES for t in written), written


def test_a_word_close_under_another_is_erased_whole():
    """The line above shares half a point of the height of the word, over its second half only: the
    word gives up that edge, not its second half (its ink stayed under the text written)."""
    src = pymupdf.open()
    page = src.new_page(width=300, height=200)
    page.insert_text((40, 100), "FOURNITURES", fontsize=12, fontname="hebo")
    arr, irect = scanedit._render(page, scanedit._ZOOM)
    word = scanedit._Word(pymupdf.Rect(38, 88, 135, 103), "FOURNITURES", (0, 0), False)
    scanedit._locate(word, arr, irect, page.rect)
    ink = scanedit._box(word)
    above = pymupdf.Rect(ink.x0 + ink.width / 2, ink.y0 - 9, ink.x1 + 60, ink.y0 + 0.5)
    scanedit._measure(word, arr, irect, [above], page.rect)
    assert not word.low, word.why
    assert word.erase.x0 <= ink.x0 + 0.5 and word.erase.x1 >= ink.x1 - 0.5, (word.erase, ink)
    assert word.erase.y1 >= ink.y1 - 0.5
