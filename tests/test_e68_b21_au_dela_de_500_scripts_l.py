"""Step 68, security pass of turn 9: past ``MAX_SCRIPTS`` (500) scripts, the analysis stops
reading and says nothing, so a script of output put after them is never listed, yet it runs.

Defect: ``_read_all`` (app/engine/javascript.py) leaves the widgets of a page once more than 500
scripts are listed, and both later loops (fields on no page, « autre endroit du fichier ») skip
everything past that bound; nothing marks the file as read in part. A first field with 576 copies
of ``event.rc = true;`` (arrays of 64 actions under nine triggers), then a field « total » whose
calculation calls ``app.launchURL``: the banner says « 576 calculs automatiques, rien qui sorte du
fichier », the default « Autorisé » allows it, and ``_calculate`` runs the output (refused by the
shim, and said).

Expected (recette points 1, 2 and 4): every script that runs is analysed, or a file the analysis
could not read whole is dangerous (red banner); a script of output that runs is never under a
green banner.
"""

from __future__ import annotations

import pymupdf

from app.engine import javascript as js

URL = "http://example.invalid/"


def _lit(text: str) -> str:
    return "(" + text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ")"


def _flooded() -> pymupdf.Document:
    doc = pymupdf.open()
    page = doc.new_page()
    for i, name in enumerate(("a", "total")):
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_name = name
        w.rect = pymupdf.Rect(50, 50 + 40 * i, 250, 75 + 40 * i)
        page.add_widget(w)
    xrefs = {w.field_name: w.xref for w in page.widgets()}
    many = "[" + " ".join(["<</S/JavaScript/JS (event.rc = true;)>>"] * 64) + "]"
    doc.xref_set_key(xrefs["a"], "AA", "<<" + "".join(
        "/%s %s" % (k, many) for k in ("K", "F", "V", "Fo", "Bl", "E", "X", "D", "U")) + ">>")
    out = 'event.value = "X"; app.launchURL("%s");' % URL
    doc.xref_set_key(xrefs["total"], "AA", "<</C <</S/JavaScript/JS %s>>>>" % _lit(out))
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm/CO", "[%d 0 R]" % xrefs["total"])
    return pymupdf.open("pdf", doc.tobytes())


def test_a_script_of_output_past_500_scripts_is_not_under_a_green_banner():
    doc = _flooded()
    # precondition, read apart: the calculation of « total » calls an output
    run = [js._script(f, "C") or "" for f in js._order(doc)]
    assert len(run) == 1 and "launchURL" in run[0], run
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
        f"{len(scripts)} script(s) listed, counts {js.counts(scripts)}, "
        f"fields listed {sorted({s['field'] for s in scripts})}")


def test_a_file_read_only_in_part_is_suspect_and_details_say_why():
    """Past MAX_SCRIPTS the reading stops: the file is red, never green, wherever the rest lies,
    and « Détails » holds one line that says the reading stopped at the limit."""
    scripts = js.analyse(_flooded())
    capped = [s for s in scripts if s["key"] == "limit"]
    assert js.dangerous(scripts) and len(capped) == 1, (
        f"{len(scripts)} script(s) listed, counts {js.counts(scripts)}, no line for the limit")
    assert capped[0]["class"] == js.SUSPECT
    assert str(js.MAX_SCRIPTS) in capped[0]["reason"] and "pas lu" in capped[0]["reason"], capped[0]
    assert len(scripts) == js.MAX_SCRIPTS + 1, len(scripts)
