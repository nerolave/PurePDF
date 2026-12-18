"""Step 25, B14 (02/B13): « Images vers PDF » accepts a JPEG cut in half, « Insérer » and
« Fusionner » a PDF cut in half (repaired by MuPDF).

Defect: ``convert._image_page`` decoded the image without reading the warnings of MuPDF,
which pads a truncated image in silence (the page then shows a part of it); ``pages._open_source``
took the PDF MuPDF rebuilt from a cut file, its last pages empty.

Expected (property 3 of step 02, the check of 03/B19 of step 23 reused): a truncated image
(JPEG or PNG, cut, or cut and closed by an end marker) is refused ``not_image`` naming it,
the document unchanged; a source PDF whose end is missing (no ``%%EOF`` in its last 1024
bytes, the rule of the PDF readers) is refused ``pdf_truncated`` naming it, the document
unchanged. Whole images and PDF files still go in.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.engine import convert, document, pages
from app.engine.document import DocumentError
from fixtures import e02_pdfs as e02
from fixtures import e25_m3_pdfs as f

ROOT = Path(__file__).resolve().parents[1]


def _cut(data: bytes, ratio: float = 0.5) -> bytes:
    return data[: int(len(data) * ratio)]


def _jpeg_cut_then_closed() -> bytes:
    data = e02.jpeg_image(400, 300)
    return data[: len(data) * 2 // 3] + b"\xff\xd9"


TRUNCATED_IMAGES = {
    "jpeg_half": lambda: _cut(e02.jpeg_image(400, 300)),
    "jpeg_cut_closed": _jpeg_cut_then_closed,
    "png_half": lambda: _cut(e02.png_image()),
}


@pytest.mark.parametrize("kind", sorted(TRUNCATED_IMAGES))
def test_a_truncated_image_is_refused(kind):
    with pytest.raises(DocumentError) as err:
        convert.images_to_pdf([(e02.png_image(), "a.png"), (TRUNCATED_IMAGES[kind](), "coupe.jpg")])
    assert err.value.code == "not_image", err.value.code
    assert err.value.extra["name"] == "coupe.jpg"
    assert document.info()["open"] is False


def test_whole_images_still_convert():
    info = convert.images_to_pdf([(e02.jpeg_image(orientation=6), "photo.jpg"),
                                  (e02.png_image(), "plan.png")])
    assert info["page_count"] == 2


@pytest.mark.parametrize("ratio", [0.5, 0.9, 0.99])
@pytest.mark.parametrize("how", ["insert", "merge"])
def test_a_cut_source_pdf_is_refused(how, ratio):
    document.open_bytes(f.words_pdf(), name="doc.pdf")
    revision = document.info()["revision"]
    source = _cut(e02.words_pdf(), ratio)
    with pytest.raises(DocumentError) as err:
        if how == "insert":
            pages.insert([(source, "coupe.pdf")], None, 0)
        else:
            pages.merge([(source, "coupe.pdf")], None)
    assert err.value.code == "pdf_truncated", err.value.code
    assert err.value.extra["name"] == "coupe.pdf"
    info = document.info()
    assert info["revision"] == revision and info["page_count"] == 3 and not info["modified"]


@pytest.mark.parametrize("tail", [b"", b"\n", b"\r\n\x00\x00", b" " * 900])
def test_a_whole_source_pdf_still_goes_in(tail):
    document.open_bytes(f.words_pdf(), name="doc.pdf")
    info = pages.merge([(e02.words_pdf() + tail, "entier.pdf")], None)
    assert info["added"] == 5


def test_the_page_says_it_in_french():
    script = (ROOT / "app" / "static" / "pages.js").read_text(encoding="utf-8")
    block = script[script.index("const MESSAGES = {"):]
    block = block[:block.index("};")]
    assert re.search(r"\bpdf_truncated: \(d\) => name\(d\) \+ \".+incomplet", block), \
        "no French message for pdf_truncated in pages.js"
