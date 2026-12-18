"""Fix of 2026-11-25: « Modifier le paragraphe » and « Modifier la ligne » took visible text drawn over an image
for a scan.

The human's PDFs (synthesis notes exported by Microsoft Word, echantillons/exemples-word/, ignored by git) put their
text over banners, framed boxes and background pictures that are images. The step 07 guard (``_on_image``) flagged
any block one letter of which lies on an image: 75 to 89 % of the blocks of these PDFs were refused with
« Ce texte est celui d'une page scannée : utilisez « Corriger le scan » », though their text is real, visible text.

Expected: the rule of the word tool (``ocr.scan_word``, B40 of step 25) holds for blocks too. A block is a scan block
only when a letter over an image has no ink of its own (drawn invisible, as a clip only, or covered by an image drawn
after it). Visible text over an image is edited like any text, and the image under it stays.
"""

from __future__ import annotations

from pathlib import Path

import pymupdf
import pytest

from app.engine import document, richtext
from app.engine.document import DocumentError
from fixtures import e07_pdfs

BANNER = "Le marché de l'assurance"
BODY = ("Elles ont vocation à permettre le remplacement de biens détruits ou subtilisés",
        "et de s'assurer contre les dommages et préjudices éventuels causés aux tiers.")
SAMPLES = Path(__file__).resolve().parents[1] / "echantillons" / "exemples-word"


def word_like_pdf() -> bytes:
    """A page as Word writes it: a coloured banner and a pale background picture (images), with visible text over
    them, plus a paragraph on the bare page."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    banner = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 6), 0)
    banner.set_rect(banner.irect, (18, 110, 145))
    page.insert_image(pymupdf.Rect(28, 260, 567, 290), pixmap=banner)
    pale = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 40), 0)
    pale.set_rect(pale.irect, (245, 235, 220))
    page.insert_image(pymupdf.Rect(28, 320, 567, 400), pixmap=pale)
    page.insert_text((40, 281), BANNER, fontsize=16, fontname="hebo", color=(1, 1, 1))
    for i, text in enumerate(BODY):
        page.insert_text((40, 350 + i * 15), text, fontsize=11, fontname="helv")
    page.insert_text((40, 500), "Un paragraphe sur la page nue.", fontsize=11, fontname="helv")
    return doc.tobytes()


def _block(analysis: dict, start: str) -> dict:
    return next(b for b in analysis["blocks"] if b["text"].startswith(start))


def _edit(b: dict, text: str) -> dict:
    p = {k: b["spans"][0][k] for k in ("size", "bold", "italic", "color")}
    p.update(text=text, font=b["spans"][0]["font_id"])
    return richtext.edit(0, [ln["rect"] for ln in b["lines"]], [p], revision=document.info()["revision"])


def test_visible_text_over_an_image_is_no_scan_block():
    document.open_bytes(word_like_pdf(), name="word.pdf")
    analysis = richtext.analyze(0)
    assert not _block(analysis, "Le marché")["scan"]
    assert not _block(analysis, "Elles ont vocation")["scan"]


def test_visible_text_over_an_image_is_edited_and_the_image_stays():
    document.open_bytes(word_like_pdf(), name="word.pdf")
    b = _block(richtext.analyze(0), "Elles ont vocation")
    with document.locked() as doc:
        images_before = [i["bbox"] for i in doc[0].get_image_info()]
    _edit(b, "Elles protègent le patrimoine de l'assuré.")
    with document.locked() as doc:
        page = doc[0]
        assert "Elles protègent le patrimoine de l'assuré." in " ".join(page.get_text().split())
        assert "subtilisés" not in page.get_text()
        assert [i["bbox"] for i in page.get_image_info()] == images_before
    assert document.info()["undo_label"]


def test_an_invisible_layer_over_a_scan_stays_a_scan_block():
    document.open_bytes(e07_pdfs.CASES["scan"]["build"](), name="scan.pdf")
    b = richtext.analyze(0)["blocks"][0]
    assert b["scan"]
    with pytest.raises(DocumentError) as e:
        _edit(b, "x")
    assert e.value.code == "richtext_scan_block"


def see_through_pdf() -> bytes:
    """Visible text with a pale picture drawn AFTER it, over it, with a soft mask (as Word draws its watermarks)."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((40, 350), "Le chiffre d'affaires de l'assurance représente 1 856 MDS.", fontsize=11, fontname="helv")
    pale = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 40), 1)
    pale.set_rect(pale.irect, (200, 210, 230, 60))
    page.insert_image(pymupdf.Rect(30, 320, 400, 380), pixmap=pale)
    return doc.tobytes()


def test_text_under_a_see_through_picture_is_no_scan_block_nor_scan_word():
    from app.engine import ocr

    document.open_bytes(see_through_pdf(), name="filigrane.pdf")
    b = _block(richtext.analyze(0), "Le chiffre")
    assert not b["scan"]
    with document.locked() as doc:
        w = next(w for w in doc[0].get_text("words") if w[4] == "chiffre")
    assert ocr.scan_word(0, [[(w[0] + w[2]) / 2, (w[1] + w[3]) / 2]])["scan"] is False


def test_a_phrase_over_an_image_is_no_scan_word_because_of_its_spaces():
    from app.engine import ocr

    document.open_bytes(word_like_pdf(), name="word.pdf")
    with document.locked() as doc:
        words = [w for w in doc[0].get_text("words") if w[1] > 330 and w[3] < 360]  # the first line of BODY
    first, last = words[0], words[3]
    points = [[first[0] + 1, (first[1] + first[3]) / 2], [last[2] - 1, (last[1] + last[3]) / 2]]
    assert ocr.scan_word(0, points)["scan"] is False


@pytest.mark.skipif(not SAMPLES.is_dir(), reason="echantillons/exemples-word is absent (PDF of the human, not in git)")
def test_the_human_word_pdfs_have_no_scan_block():
    for path in sorted(SAMPLES.glob("*.pdf")):
        document.open_path(str(path), discard=True)
        for n in range(document.info()["page_count"]):
            flagged = [b["text"][:40] for b in richtext.analyze(n)["blocks"] if b["scan"]]
            assert not flagged, (path.name, n, flagged)
