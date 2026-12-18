"""Defect B13 of step 45, the drawing side: a fill or a strike drawn on one page never lands on another
page that shares its content (one /Contents array object for both pages, as a shallow page copy by qpdf
or pikepdf writes, or one stream in both arrays, as ``save(garbage=4)`` writes), and once a shared
stream is cut on one page, the file saved and opened again reads on each page its own styles.
"""

from __future__ import annotations

import pymupdf

from app.engine import document, richtext

YELLOW = "#fff176"
YELLOW_RGB = (1.0, 241 / 255, 118 / 255)


def _shared_array() -> bytes:
    """Two pages showing the same line, whose /Contents is one array object."""
    doc = pymupdf.open()
    for _ in range(2):
        doc.new_page(width=595, height=842)
    doc[0].insert_text((72, 140), "Ligne beta ici", fontname="helv", fontsize=14)
    contents = doc.xref_get_key(doc[0].xref, "Contents")
    array = doc.get_new_xref()
    doc.update_object(array, contents[1] if contents[0] == "array" else f"[{contents[1]}]")
    resources = doc.xref_get_key(doc[0].xref, "Resources")[1]
    for page in doc:
        doc.xref_set_key(page.xref, "Contents", f"{array} 0 R")
        doc.xref_set_key(page.xref, "Resources", resources)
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


def _drawings(page_no: int) -> list:
    with document.locked() as doc:
        return [(d.get("fill"), d.get("color"), tuple(round(v, 1) for v in d["rect"]))
                for d in doc[page_no].get_drawings()]


def _page_bytes(page_no: int) -> list:
    with document.locked() as doc:
        return [doc.xref_stream(x) for x in doc[page_no].get_contents()]


def _open_shared() -> None:
    document.close()
    document.open_bytes(_shared_array(), name="tableau_partage.pdf")
    with document.locked() as doc:
        kinds = [doc.xref_get_key(p.xref, "Contents") for p in doc]
    assert kinds[0] == kinds[1] and kinds[0][0] == "xref", kinds  # the decor: one array for both pages


def test_a_text_inserted_highlighted_and_struck_on_one_page_draws_nothing_on_the_other():
    _open_shared()
    before = _page_bytes(1), _drawings(1)
    richtext.insert(0, 72, 300, "Neuf", "helv", 14, "#000000", strike=True, highlight=YELLOW)
    assert any(d[0] and all(abs(a - b) < 0.01 for a, b in zip(d[0], YELLOW_RGB)) for d in _drawings(0))
    assert (_page_bytes(1), _drawings(1)) == before, "page 2 gained a fill or a line"


def test_a_line_edited_highlighted_and_struck_on_one_page_draws_nothing_on_the_other():
    _open_shared()
    before = _page_bytes(1), _drawings(1)
    _edit(0, "Ligne beta", "Ligne beta la", highlight=YELLOW, strike=True)
    assert [(s["text"], s.get("highlight"), bool(s.get("strike"))) for s in _line(0, "Ligne beta")["spans"]] == \
        [("Ligne beta la", YELLOW, True)]
    assert (_page_bytes(1), _drawings(1)) == before, "page 2 gained a fill or a line"
    assert [(s["text"], s.get("highlight")) for s in _line(1, "Ligne beta")["spans"]] == [("Ligne beta ici", None)]


def test_after_a_cut_in_a_shared_stream_each_page_reads_its_own_styles_once_opened_again():
    document.close()
    doc = pymupdf.open()
    for _ in range(2):
        doc.new_page(width=595, height=842).insert_text((72, 140), "Ligne beta ici", fontname="helv",
                                                         fontsize=14)
    document.open_bytes(doc.tobytes(), name="deux_pages.pdf")
    doc.close()
    _edit(0, "Ligne beta", "Ligne beta ici", highlight=YELLOW)
    _edit(1, "Ligne beta", "Ligne beta ici", highlight=YELLOW)
    with document.locked() as d:
        merged = d.tobytes(garbage=4, deflate=True)
    document.close()
    document.open_bytes(merged, name="deux_pages_optimise.pdf")
    _edit(0, "Ligne beta", "Ligne beta la", strike=True)  # page 1: its highlight dropped, a strike instead
    with document.locked() as d:
        saved = d.tobytes(garbage=4, deflate=True)
    document.close()
    document.open_bytes(saved, name="rouvert.pdf")
    assert [(s["text"], s.get("highlight"), bool(s.get("strike"))) for s in _line(0, "Ligne beta")["spans"]] == \
        [("Ligne beta la", None, True)]
    assert [(s["text"], s.get("highlight"), bool(s.get("strike"))) for s in _line(1, "Ligne beta")["spans"]] == \
        [("Ligne beta ici", YELLOW, False)]
