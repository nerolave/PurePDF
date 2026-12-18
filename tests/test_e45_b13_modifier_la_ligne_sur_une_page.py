"""Defect of the security pass of step 45: « Modifier la ligne » on one page removes the highlight of
another page when both pages use the same content stream.

A PDF whose pages share their content streams is legal and common once a file has gone through a
tool that merges identical objects (``mutool clean -gggg``, PyMuPDF ``save(garbage=4)``) or that
duplicates a page by a shallow copy (qpdf, pikepdf). Here two pages hold the same line, highlighted
alike by the editor; once their identical streams are merged, the line is edited on page 1 only (its
text changed, its highlight kept). ``richtext._erase_styles`` cuts the marked fill out of the stream
with ``update_stream``, in place, so page 2, never touched, silently loses its highlight; its text
stays (the redaction of page 1 writes a new stream for page 1 alone).

Expected: an edit of page 1 never changes what page 2 shows: page 2 keeps its yellow fill and its
line still reads as highlighted.
"""

from __future__ import annotations

import pymupdf

from app.engine import document, richtext

YELLOW = "#fff176"
YELLOW_RGB = (1.0, 241 / 255, 118 / 255)


def _two_pages() -> bytes:
    doc = pymupdf.open()
    for _ in range(2):
        page = doc.new_page(width=595, height=842)
        page.insert_text((72, 100), "Ligne alpha ici", fontname="helv", fontsize=14)
        page.insert_text((72, 140), "Ligne beta ici", fontname="helv", fontsize=14)
    data = doc.tobytes()
    doc.close()
    return data


def _line(page_no: int, text: str) -> dict:
    for b in richtext.analyze(page_no)["blocks"]:
        for ln in b["lines"]:
            if ln["text"].startswith(text):
                return ln
    raise AssertionError((page_no, text))


def _edit(page_no: int, text: str, new: str, **styles) -> None:
    ln = _line(page_no, text)
    s = ln["spans"][0]
    p = {"text": new, "font": s["font_id"], "size": s["size"], "bold": False, "italic": False,
         "underline": False, "color": s["color"], **styles}
    richtext.edit(page_no, [ln["rect"]], [p], revision=document.info()["revision"], mode="ligne")


def _yellow_fills(page_no: int) -> list:
    with document.locked() as doc:
        return [tuple(round(v, 1) for v in d["rect"]) for d in doc[page_no].get_drawings()
                if d.get("fill") and all(abs(a - b) < 0.01 for a, b in zip(d["fill"], YELLOW_RGB))]


def _contents(page_no: int) -> str:
    with document.locked() as doc:
        return doc.xref_get_key(doc.page_xref(page_no), "Contents")[1]


def test_editing_a_line_on_one_page_keeps_the_highlight_of_a_page_sharing_its_stream():
    document.close()
    document.open_bytes(_two_pages(), name="deux_pages.pdf")
    _edit(0, "Ligne beta", "Ligne beta ici", highlight=YELLOW)
    _edit(1, "Ligne beta", "Ligne beta ici", highlight=YELLOW)
    with document.locked() as doc:
        merged = doc.tobytes(garbage=4, deflate=True)  # what an optimizer merging identical objects writes
    document.close()
    document.open_bytes(merged, name="deux_pages_optimise.pdf")

    # the decor: both pages use the same content streams, page 2 shows its highlight and reads it
    assert _contents(0) == _contents(1), (_contents(0), _contents(1))
    before = _yellow_fills(1)
    assert len(before) == 1, before
    assert [(s["text"], s.get("highlight")) for s in _line(1, "Ligne beta")["spans"]] == \
        [("Ligne beta ici", YELLOW)]

    _edit(0, "Ligne beta", "Ligne beta la", highlight=YELLOW)  # page 1 only, its highlight kept

    with document.locked() as doc:
        assert "Ligne beta ici" in doc[1].get_text(), doc[1].get_text()
    assert _yellow_fills(1) == before, ("page 2 lost its highlight", _yellow_fills(1), before)
    assert [(s["text"], s.get("highlight")) for s in _line(1, "Ligne beta")["spans"]] == \
        [("Ligne beta ici", YELLOW)]
