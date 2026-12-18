"""Step 68, security pass of turn 9: a script stored in an object the analysis already read for
another role (the field itself, the catalog) is never read, yet it runs.

Defect: ``_read_all`` (app/engine/javascript.py) keeps one set ``seen`` for the object numbers of
the actions read and for the objects read as a catalog, a page or a field node. ``_actions``
skips any action whose number is in it, and the last-resort loop « autre endroit du fichier »
skips every number in it. So a field whose own dictionary is its calculation action
(``/AA << /C <itself> >>`` with ``/S /JavaScript /JS (...)``), or a field written inline in the
``/CO`` of the inline ``/AcroForm`` of the catalog (the form PyMuPDF writes), is never listed: the
analysis gives 0 script, no red banner, and the default « Autorisé » of « Options » allows the
file (app/routes/javascript.py ``_state``). Once allowed, ``_calculate`` runs that script, which
calls ``app.launchURL`` (refused by the shim, and said).

Expected (recette points 1, 2 and 4): every script that runs is analysed first; a script of output
that runs makes the file dangerous (red banner), or it is not run at all.
"""

from __future__ import annotations

import pymupdf

from app.engine import javascript as js

URL = "http://example.invalid/"


def _lit(text: str) -> str:
    return "(" + text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ")"


def _form() -> tuple[pymupdf.Document, int]:
    doc = pymupdf.open()
    page = doc.new_page()
    for i, name in enumerate(("a", "total")):
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_name = name
        w.rect = pymupdf.Rect(50, 50 + 40 * i, 250, 75 + 40 * i)
        page.add_widget(w)
    total = next(w.xref for w in page.widgets() if w.field_name == "total")
    return doc, total


def _self_action() -> pymupdf.Document:
    doc, total = _form()
    doc.xref_set_key(total, "S", "/JavaScript")
    doc.xref_set_key(total, "JS", _lit('event.value = "X"; app.launchURL("%s");' % URL))
    doc.xref_set_key(total, "AA", "<</C %d 0 R>>" % total)
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm/CO", "[%d 0 R]" % total)
    return pymupdf.open("pdf", doc.tobytes())


def _inline_in_catalog() -> pymupdf.Document:
    doc, _total = _form()
    field = "<</T(hidden)/FT/Tx/AA<</C<</S/JavaScript/JS %s>>>>>>" % _lit('app.launchURL("%s");' % URL)
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm/CO", "[" + field + "]")
    return pymupdf.open("pdf", doc.tobytes())


def _outputs_run(doc: pymupdf.Document) -> list[dict]:
    """The outputs refused while every calculation of /CO runs, the JavaScript allowed."""
    js.take_messages()
    js.activate(doc)
    try:
        js._calculate(doc)
    finally:
        js.deactivate(doc)
    return [m for m in js.take_messages() if m["kind"] == "refused"]


def _check(doc: pymupdf.Document) -> None:
    # precondition, read apart: the file has a calculation that calls an output
    codes = [js._script(f, "C") or "" for f in js._order(doc)]
    assert any("launchURL" in c for c in codes), codes
    scripts = js.analyse(doc)
    reached = _outputs_run(doc)
    assert not reached or js.dangerous(scripts), (
        f"a script of output ran ({reached}) in a file the analysis calls harmless: "
        f"{len(scripts)} script(s) listed, counts {js.counts(scripts)}, dangerous False")


def test_a_field_that_is_its_own_action_is_analysed_before_it_runs():
    _check(_self_action())


def test_a_field_inline_in_the_order_of_calculation_is_analysed_before_it_runs():
    _check(_inline_in_catalog())
