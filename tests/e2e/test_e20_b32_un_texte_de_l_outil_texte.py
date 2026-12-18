"""Step 20, closing security pass: on a page whose content is not wrapped in q/Q, a text of « Texte » is drawn three times and cannot be retouched.

Defect: a PDF whose page content changes the graphics state at its top level, without ``q ... Q``
around it (``BT /F1 18 Tf 72 700 Td (Seul) Tj ET``, as many PDF writers leave it). The tool « Texte »,
a click on the page, a text typed, « Valider »: « Texte ajouté. » is shown, but the engine
(``_attach`` of ``app/engine/textlayer.py``) rewrites the q and Q streams that ``show_pdf_page`` of
PyMuPDF adds around the page into the call of the text as well: the text is drawn three times (once
under the page content) and ``/api/textlayer/list`` gives it ``editable: false``
(``called_twice``), so it can no longer be reopened, moved or deleted. Same at 7158e44 (step 19); on
the PDF of the tests of step 19, wrapped in q/Q, the same gestures give one editable text.
Expected (recipe 20, point 14: the rendering and the retouche stay those of step 19): one text,
drawn once, editable.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

import test_e19_texte_reeditable as T


def _not_wrapped() -> bytes:
    d = pymupdf.open()
    page = d.new_page()
    font = d.get_new_xref()
    d.update_object(font, "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>")
    stream = d.get_new_xref()
    d.update_object(stream, "<<>>")
    d.update_stream(stream, b"BT /F1 18 Tf 72 700 Td (Seul) Tj ET")
    d.xref_set_key(page.xref, "Contents", f"{stream} 0 R")
    d.xref_set_key(page.xref, "Resources", f"<</Font<</F1 {font} 0 R>>>>")
    data = d.tobytes()
    d.close()
    return data


def test_a_text_on_a_page_not_wrapped_stays_one_editable_text(page, ui, tmp_path):
    data = _not_wrapped()
    with pymupdf.open(stream=data, filetype="pdf") as d:
        if d[0].is_wrapped or [w[4] for w in d[0].get_text("words")] != ["Seul"]:
            raise RuntimeError("precondition: the page of the case is wrapped or does not read « Seul »")
    T._open(page, ui, data, name="non-enveloppe.pdf", pages=1)
    T._add(page, ui, "Une fois")
    objects = T._objects(page)
    expect(page.locator("#page-image")).to_be_visible()
    page.locator("#page-image").screenshot(path=str(T._captures(tmp_path) / "e20-texte-non-enveloppe.png"))
    assert [(o["editable"], (o.get("settings") or {}).get("text")) for o in objects] == [(True, "Une fois")], objects
