"""Fix of 2026-11-27, two defects of the OCR engine found by step 41 (B05, B06).

B06: ``ocr._write_layer`` refused a whole page when a short word read back glued to its neighbour
(the OCR gives « i » 1 pt after « IL] », MuPDF reads « IL]i »): the selection answered 500 for the
page and read it again by the OCR at each operation. Expected: both words stay in the layer, each
read on its place (a thin space written between them), and a word that cannot read back at all
(astride the edge of the page) leaves the layer and the list returned, the rest of the page kept.

B05: ``ocr._needs_ocr`` wrote an inherited /Rotate into each page of the open document
(``get_image_info`` sets the rotation to 0 and back). Expected: no object of the document changes.

No real OCR here: the words are made up, the OCR of the selection is replaced.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, ocr, selection, textedit
from fixtures import e05_pdfs
from fixtures import e41_pdfs as F

R = pymupdf.Rect
SMALL = (300, 424)

# « i » 1 pt after « IL] », both 12 pt high: MuPDF reads them as one word
GLUED = [(R(20, 20, 60, 32), "Total"), (R(100, 150, 130, 162), "IL]"), (R(131, 150, 134, 162), "i"),
         (R(150, 150, 200, 162), "facture")]


def _scan_page() -> pymupdf.Page:
    doc = pymupdf.open("pdf", e05_pdfs.gray_png_pdf())
    page = doc[0]
    page.keep = doc  # the page lives as long as its document
    assert (page.rect.width, page.rect.height) == (300, 200)
    return page


def _layer(page: pymupdf.Page) -> list:
    return [(R(w[:4]), w[4]) for w in textedit._text(page, "words")]


def _on_place(page: pymupdf.Page, rect, word: str) -> bool:
    return any(t == word and (r.tl + r.br) / 2 in rect for r, t in _layer(page))


# ---- B06 ------------------------------------------------------------------------------------

def test_a_one_letter_word_glued_to_its_neighbour_keeps_the_page_and_both_words():
    page = _scan_page()
    kept = ocr._write_layer(page, GLUED)
    assert [w for _r, w in kept] == ["Total", "IL]", "i", "facture"]
    assert sorted(t for _r, t in _layer(page)) == sorted(w for _r, w in GLUED)
    for rect, word in GLUED:
        assert _on_place(page, rect, word), word
    # the rectangles of the layer are those the OCR gave, not moved apart
    read = {t: r for r, t in _layer(page)}
    for rect, word in GLUED:
        assert all(abs(a - b) < 0.2 for a, b in zip(read[word], rect)), (word, read[word])
    assert "IL] i" in textedit._text(page)


@pytest.mark.parametrize("first", ["letter", "neighbour"])
def test_the_letter_before_or_after_its_neighbour(first):
    page = _scan_page()
    letter, word = (R(97, 150, 99.8, 162), "i"), (R(100, 150, 130, 162), "IL]")
    words = [letter, word] if first == "letter" else [word, letter]
    assert ocr._write_layer(page, words) == words
    assert sorted(t for _r, t in _layer(page)) == ["IL]", "i"]


def test_a_word_that_cannot_read_back_leaves_the_layer_alone():
    """A word astride the right edge of the page reads back cut (« ch » for « cheval »): it is taken
    out, the other words stay, and the layer holds nothing else than the words returned."""
    page = _scan_page()
    words = GLUED + [(R(290, 150, 340, 162), "cheval")]
    kept = ocr._write_layer(page, words)
    assert [w for _r, w in kept] == ["Total", "IL]", "i", "facture"]
    assert sorted(t for _r, t in _layer(page)) == sorted(w for _r, w in kept)
    for rect, word in kept:
        assert _on_place(page, rect, word), word


def test_a_layer_that_reads_back_at_once_holds_no_space():
    page = _scan_page()
    words = [(R(20, 20, 60, 32), "Total"), (R(150, 150, 200, 162), "facture")]
    assert ocr._write_layer(page, words) == words
    chars = [ch["c"] for b in textedit._text(page, "rawdict")["blocks"] for line in b.get("lines", [])
             for s in line["spans"] for ch in s["chars"]]
    assert "".join(chars) == "Totalfacture"


def test_the_lenient_layer_of_step_35_is_left_as_it_was():
    """``lenient`` returns the words that read back and leaves the others as written."""
    page = _scan_page()
    kept = ocr._write_layer(page, GLUED, lenient=True)
    assert [w for _r, w in kept] == ["Total", "facture"]
    assert sorted(t for _r, t in _layer(page)) == ["IL]i", "Total", "facture"]


@pytest.fixture
def glued_ocr(monkeypatch):
    """The OCR of the selection replaced: every page reads as ``GLUED``; the reads are counted."""
    calls = []

    def fake(data: bytes, tessdata: str) -> dict:
        calls.append(len(data))
        return {"words": [(tuple(r), w) for r, w in GLUED], "grids": []}

    monkeypatch.setattr(selection, "_read_apart", fake)
    monkeypatch.setattr(ocr, "status", lambda: {"available": True, "folder": "fake", "missing": [],
                                                "variable": None})
    return calls


def test_the_selection_reads_a_scanned_page_whose_words_glue(glued_ocr):
    document.open_bytes(F.scan_pdf(2, size=SMALL), name="scan.pdf")
    assert selection.scans()["pages"] == [0, 1]
    layer = selection.read_scan(0)  # raised RuntimeError (500 on the route) before the fix
    assert layer["scan"] == "read"
    assert [w[5] for w in layer["words"]] == ["Total", "IL]", "i", "facture"]
    # the read is kept: the page is no longer to read, a second call starts no OCR
    assert selection.scans()["pages"] == [1]
    selection.read_scan(0)
    assert len(glued_ocr) == 1
    assert "IL] i" in selection.document_text()["text"]


# ---- B05 ------------------------------------------------------------------------------------

def _inherited_rotation(rotation: int = 90) -> bytes:
    """Three scanned pages whose /Rotate is written once on the root /Pages node."""
    doc = pymupdf.open("pdf", F.scan_pdf(3, size=SMALL))
    root = int(doc.xref_get_key(doc.pdf_catalog(), "Pages")[1].split()[0])
    for n in range(doc.page_count):
        x = doc.page_xref(n)
        doc.update_object(x, doc.xref_object(x, compressed=True).replace("/Rotate 0", ""))
    doc.xref_set_key(root, "Rotate", str(rotation))
    data = doc.tobytes(garbage=3)
    doc.close()
    return data


def _objects(doc: pymupdf.Document) -> list:
    return [(doc.xref_object(x, compressed=True), doc.xref_stream_raw(x) if doc.xref_is_stream(x) else None)
            for x in range(1, doc.xref_length())]


def test_needs_ocr_leaves_the_open_document_untouched():
    doc = pymupdf.open("pdf", _inherited_rotation())
    # the decor: no page holds /Rotate, each one is turned by its parent
    assert all("Rotate" not in doc.xref_get_keys(doc.page_xref(n)) for n in range(doc.page_count))
    assert [p.rotation for p in doc] == [90, 90, 90]
    before = _objects(doc)
    assert [ocr._needs_ocr(page) for page in doc] == [None, None, None]
    assert _objects(doc) == before
    assert all("Rotate" not in doc.xref_get_keys(doc.page_xref(n)) for n in range(doc.page_count))


def test_the_scans_of_the_selection_leave_the_pages_untouched(glued_ocr):
    document.open_bytes(_inherited_rotation(), name="tourne.pdf")
    with document.locked() as doc:
        before = [doc.xref_object(doc.page_xref(n), compressed=True) for n in range(doc.page_count)]
        assert all("Rotate" not in text for text in before) and [p.rotation for p in doc] == [90, 90, 90]
    assert selection.scans()["pages"] == [0, 1, 2]
    with document.locked() as doc:
        assert [doc.xref_object(doc.page_xref(n), compressed=True) for n in range(doc.page_count)] == before


def test_needs_ocr_answers_as_before():
    """The three answers, on turned pages too: to recognise, text, no image."""
    blank = pymupdf.open()
    blank.new_page(width=300, height=200).set_rotation(90)
    assert ocr._needs_ocr(blank[0]) == "no_image"
    text = pymupdf.open()
    text.new_page(width=300, height=200).insert_text((40, 60), "Bonjour")
    assert ocr._needs_ocr(text[0]) == "text"
    for rotation in (0, 90, 180, 270):
        scan = pymupdf.open("pdf", e05_pdfs.gray_png_pdf())
        scan[0].set_rotation(rotation)
        assert ocr._needs_ocr(scan[0]) is None
        assert ocr._draws_image(scan[0]) == bool(scan[0].get_image_info())
