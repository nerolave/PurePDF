"""Step 20, closing security pass: a text of the editor added on one page is written on the other page too.

Defect: in a PDF whose two pages hold the same ``/Contents`` array object (an indirect array shared
by both, with their ``/Resources``), a text of the tool « Texte » (``textlayer.add``) added on page 1
goes into that shared array: ``show_pdf_page`` of PyMuPDF (called by ``_attach`` of
``app/engine/textlayer.py``) pushes its stream into the array the page holds. Page 2 then draws
« Bonjour » too. The same cause as B11 for the watermark, here for the text of the editor; it is the
same at 7158e44 (step 19). The content here is wrapped in q/Q, to keep this case apart from the text
on a page not wrapped (tests/e2e/test_e20_texte_page_non_enveloppee_ecrit_trois_fois.py).
Expected (recipe 20, points 11 and 14: no retouche changes a page it does not aim at): page 2
keeps its content streams as they were.
"""

from __future__ import annotations

import pymupdf

from app.engine import document, textlayer


def _shared_pdf() -> bytes:
    d = pymupdf.open()
    d.new_page()
    d.new_page()
    font = d.get_new_xref()
    d.update_object(font, "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>")
    stream = d.get_new_xref()
    d.update_object(stream, "<<>>")
    d.update_stream(stream, b"q BT /F1 18 Tf 72 700 Td (Commun) Tj ET Q")
    array = d.get_new_xref()
    d.update_object(array, f"[{stream} 0 R]")
    resources = d.get_new_xref()
    d.update_object(resources, f"<</Font<</F1 {font} 0 R>>>>")
    for page in d:
        d.xref_set_key(page.xref, "Contents", f"{array} 0 R")
        d.xref_set_key(page.xref, "Resources", f"{resources} 0 R")
    data = d.tobytes()
    d.close()
    return data


def _body(**extra):
    return {"page": 0, "x": 120, "y": 200, "text": "Bonjour", "font": "helv", "size": 16,
            "color": "#1e3c8c", **extra}


def test_a_text_of_the_editor_leaves_the_other_page_as_it_was():
    source = _shared_pdf()
    with pymupdf.open(stream=source, filetype="pdf") as d:
        keys = [d.xref_get_key(p.xref, "Contents") for p in d]
        before = [d.xref_stream(x) for x in d[1].get_contents()]
        words_before = [w[4] for w in d[1].get_text("words")]
    if keys[0] != keys[1] or keys[0][0] != "xref" or words_before != ["Commun"]:
        raise RuntimeError(f"precondition: the two pages do not share one /Contents array: {keys} {words_before}")
    document.open_bytes(source, name="partage.pdf", discard=True)
    try:
        textlayer.add(_body())
        with document.locked() as doc:
            after = [doc.xref_stream(x) for x in doc[1].get_contents()]
            words_after = [w[4] for w in doc[1].get_text("words")]
            words_one = [w[4] for w in doc[0].get_text("words")]
    finally:
        document.close()
    if "Bonjour" not in words_one:
        raise RuntimeError(f"precondition: the text was not drawn on page 1: {words_one}")
    assert after == before and words_after == ["Commun"], (
        f"page 2 changed by a text added on page 1: streams {after}, words {words_after}")
