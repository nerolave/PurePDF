"""B37 of step 23 (lead of step 20, recipe 23 point 13): two pages that share their
/Contents (and their /Resources) object.

``textedit.write`` and ``textedit.erase`` (correct a word), ``richtext.edit`` (write a
paragraph), ``ocr.recognise`` (text layer of a scan, ``_append_stream``) and ``ocr.fix``
(correct a scan) call ``wrap_contents``, add a stream or a font, or rewrite the content
by a redaction on page 1. If any of them wrote into the shared objects, page 2 would
change too.

Expected: page 2 does not change: same rendering, same text, same content bytes, same
font resources; page 1 shows the change.
"""

from __future__ import annotations

import numpy as np
import pymupdf
import pytest

from app.engine import document, ocr, richtext, textedit
from fixtures import e04_pdfs, e05_pdfs, e07_pdfs


def _shared(data: bytes) -> bytes:
    """``data`` with a second page drawn by the very /Contents and /Resources objects
    of the first one (the Resources made indirect first, so that they are shared too)."""
    doc = pymupdf.open("pdf", data)
    src = doc[0]
    kind, value = doc.xref_get_key(src.xref, "Resources")
    if kind == "dict":
        xref = doc.get_new_xref()
        doc.update_object(xref, value)
        doc.xref_set_key(src.xref, "Resources", f"{xref} 0 R")
    page = doc.new_page(width=src.mediabox.width, height=src.mediabox.height)
    src = doc[0]
    for key in ("MediaBox", "CropBox", "Rotate", "Resources", "Contents"):
        kind, value = doc.xref_get_key(src.xref, key)
        if kind != "null":
            doc.xref_set_key(page.xref, key, value)
    out = doc.tobytes()
    doc.close()
    return out


def _fonts(doc: pymupdf.Document, page: pymupdf.Page) -> list:
    return sorted(f[4] for f in page.get_fonts(full=True))


def _state(page_no: int) -> dict:
    with document.locked() as doc:
        page = doc[page_no]
        pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False, annots=False)
        return {
            "pixels": np.frombuffer(pix.samples, dtype=np.uint8).copy(),
            "text": page.get_text(),
            "contents": [doc.xref_stream(x) for x in page.get_contents()],
            "fonts": _fonts(doc, page),
        }


def _open(data: bytes, name: str) -> None:
    shared = _shared(data)
    document.open_bytes(shared, name=f"{name}.pdf", discard=True)
    with document.locked() as doc:
        same = (doc.xref_get_key(doc[0].xref, "Contents") == doc.xref_get_key(doc[1].xref, "Contents")
                and doc.xref_get_key(doc[0].xref, "Resources")[0] == "xref"
                and doc.xref_get_key(doc[0].xref, "Resources") == doc.xref_get_key(doc[1].xref, "Resources")
                and doc[0].get_text() == doc[1].get_text())
    if not same:
        raise RuntimeError("precondition: the two pages do not share their objects")


def _unchanged(before: dict, after: dict) -> list:
    return [k for k in before if not (np.array_equal(before[k], after[k]) if k == "pixels"
                                     else before[k] == after[k])]


def test_correcting_a_word_leaves_the_other_page():
    _open(e04_pdfs.CASES["base14"][0](), "base14")
    other = _state(1)
    with document.locked() as doc:
        r = pymupdf.Rect([w for w in doc[0].get_text("words") if w[4] == "Facture"][0][:4])
    textedit.replace(0, [[(r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2]], "Avoir", document.info()["revision"])
    assert "Avoir" in _state(0)["text"]
    assert _unchanged(other, _state(1)) == []


def test_writing_a_paragraph_leaves_the_other_page():
    _open(e07_pdfs.CASES["rapport"]["build"](), "rapport")
    other = _state(1)
    a = richtext.analyze(0)
    b = next(x for x in a["blocks"] if x["type"] == "paragraphe")
    span = b["spans"][0]
    passages = [{"text": "Paragraphe neuf", "font": span["font_id"], "size": span["size"],
                 "bold": False, "italic": False, "color": "#000000"}]
    richtext.edit(0, [ln["rect"] for ln in b["lines"]], passages, revision=a["revision"])
    assert "Paragraphe neuf" in _state(0)["text"]
    assert _unchanged(other, _state(1)) == []


@pytest.fixture
def _languages(monkeypatch):
    tess = e05_pdfs.tessdata_dir()
    if tess is None:
        raise RuntimeError("precondition: no tessdata folder with fra and eng above tests/")
    monkeypatch.setenv(ocr.ENV, str(tess))


def test_recognising_a_scan_writes_each_layer_once(_languages):
    """Both pages are scans: each gets its own text layer, never the other's too."""
    _open(e05_pdfs.CASES["gray_png"][0](), "gray_png")
    done = ocr.recognise()
    with document.locked() as doc:
        words = [[w[4] for w in doc[n].get_text("words")] for n in (0, 1)]
    # page 2 is recognised on its own: the layer of page 1 did not reach it first
    assert done["recognised"] == [0, 1], done
    assert words[0] and words[0] == words[1], words


def test_correcting_a_scan_leaves_the_other_page(_languages):
    _open(e05_pdfs.CASES["gray_png"][0](), "gray_png")
    ocr.recognise()
    other = _state(1)
    with document.locked() as doc:
        r = pymupdf.Rect([w for w in doc[0].get_text("words") if w[4] == "numéro"][0][:4])
    ocr.fix(0, [(r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2], "créé", document.info()["revision"])
    assert "créé" in _state(0)["text"]
    assert _unchanged(other, _state(1)) == []
