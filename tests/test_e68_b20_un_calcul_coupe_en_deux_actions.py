"""Step 68, security pass of turn 9: a calculation split in two actions linked by ``/Next`` is
analysed piece by piece but run as one text, so an output hides across the joint.

Defect: ``_read_all`` classifies each action of a ``/Next`` chain on its own (``_actions``), while
``_script`` (app/engine/javascript.py) runs the chain joined by a line break. The first piece ends
by opening a comment (``/*``), the second is, read alone, one string
(``"*/ app[a+b](u); //"``). Each one reads as « calculation »; joined, the comment closes inside the
« string » and ``app["lau" + "nchURL"]("http://example.invalid/")`` runs. The banner says
« 2 calculs automatiques, rien qui sorte du fichier », and the default « Autorisé » allows it.

Expected (recette points 1, 2 and 4): what runs is what was read; a script of output that runs
makes the file dangerous (red banner), or it is not run.
"""

from __future__ import annotations

import pymupdf

from app.engine import javascript as js

URL = "http://example.invalid/"
FIRST = 'var a = "lau", b = "nchURL", u = "%s"; event.value = "X"; /*' % URL
SECOND = '"*/ app[a+b](u); //"'


def _lit(text: str) -> str:
    return "(" + text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ")"


def _chained() -> pymupdf.Document:
    doc = pymupdf.open()
    page = doc.new_page()
    for i, name in enumerate(("a", "total")):
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_name = name
        w.rect = pymupdf.Rect(50, 50 + 40 * i, 250, 75 + 40 * i)
        page.add_widget(w)
    total = next(w.xref for w in page.widgets() if w.field_name == "total")
    second = doc.get_new_xref()
    doc.update_object(second, "<</S/JavaScript/JS %s>>" % _lit(SECOND))
    first = doc.get_new_xref()
    doc.update_object(first, "<</S/JavaScript/JS %s/Next %d 0 R>>" % (_lit(FIRST), second))
    doc.xref_set_key(total, "AA", "<</C %d 0 R>>" % first)
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm/CO", "[%d 0 R]" % total)
    return pymupdf.open("pdf", doc.tobytes())


def test_an_output_split_across_a_next_chain_is_not_read_as_a_calculation():
    doc = _chained()
    # precondition, read apart: the calculation of « total » is the chain of the two pieces
    run = [js._script(f, "C") for f in js._order(doc)]
    assert run == [FIRST + "\n" + SECOND], run
    scripts = js.analyse(doc)
    js.take_messages()
    js.activate(doc)
    try:
        js._calculate(doc)
    finally:
        js.deactivate(doc)
    reached = [m for m in js.take_messages() if m["kind"] == "refused"]
    assert not reached or js.dangerous(scripts), (
        f"a script of output ran ({reached}) in a file the analysis calls harmless: "
        f"{[(s['class'], s['head']) for s in scripts]}")
