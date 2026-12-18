"""Step 69, security pass of the closing: a file read only in part by the analysis (more than 500
scripts) hides the format of a field in an action not of type JavaScript, and MuPDF runs it.

Recette 69, point 2, and the zone of the pass: a file that carries a /JS in an action whose /S is
not /JavaScript never gets MuPDF's JavaScript. For a file the analysis read only in part (a line
« Plus de 500 scripts »), ``has_stray`` searches the text of every object again, but only finds a
dictionary that holds both « /JS » and « /S /<a name other than JavaScript> », read from the
innermost dictionaries out. Three forms of the same action escape it, while MuPDF reads
``/AA/F/JS`` of the field whatever /S says:

* ``sans_type``: ``<< /JS (...) >>``, no /S at all (the « sans type » of the analysis);
* ``s_indirect``: ``<< /S 12 0 R /JS (...) >>``, /S given by a reference to the name /GoTo;
* ``chevrons``: ``<< /JS (... // >>) /S /Foo >>``, a « >> » inside the code ends the dictionary
  the text search reads before it reaches /S.

The file is red (the line of the limit is suspect), so « Détails » offers « Activer quand même »;
once allowed, a value typed in « total » has MuPDF draw the field and run its format, which writes
« FORGE » in the field « note ».

Expected: such a file never gets MuPDF's JavaScript: the activation is refused or, allowed, the
script of the action not of type JavaScript writes nothing; « note » never holds « FORGE ».
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

FORGE = 'this.getField("note").value = "FORGE";'
LINKS = 501   # one more than the 500 scripts the analysis reads


def _lit(code: str) -> str:
    return "(" + code.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ")"


def _form(form: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    for i in range(LINKS):   # 501 links, each a harmless JavaScript action, read before the fields
        y = 300 + (i % 40) * 10
        page.insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(20, y, 30, y + 8),
                          "uri": "http://exemple.invalid/"})
    xrefs = {}
    for i, name in enumerate(("total", "note")):
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_name = name
        w.field_label = name
        w.rect = pymupdf.Rect(230, 100 + 50 * i, 430, 120 + 50 * i)
        w.field_value = ""
        page.add_widget(w)
        xrefs[name] = w.xref
    for xref in range(1, doc.xref_length()):
        if "/Subtype/Link" in doc.xref_object(xref, compressed=True):
            doc.xref_set_key(xref, "A", "<</S/JavaScript/JS(var a = 1;)>>")
    if form == "sans_type":
        action = "<</JS %s>>" % _lit(FORGE)
    elif form == "s_indirect":
        goto = doc.get_new_xref()
        doc.update_object(goto, "/GoTo")
        action = "<</S %d 0 R/JS %s>>" % (goto, _lit(FORGE))
    else:  # chevrons
        action = "<</JS %s/S/Foo>>" % _lit(FORGE + " // >>")
    doc.xref_set_key(xrefs["total"], "AA", "<</F %s>>" % action)
    return doc.tobytes()


def _value(page, name):
    fields = page.evaluate("() => Editor.api('/api/overlay/fields')")["fields"]
    got = [x["value"] for x in fields if x["name"] == name]
    assert len(got) == 1, [x["name"] for x in fields]
    return got[0]


@pytest.mark.parametrize("form", ["sans_type", "s_indirect", "chevrons"])
def test_a_file_read_in_part_never_runs_a_script_of_an_action_not_of_type_javascript(page, ui, form):
    ui.open_bytes(page, "plafond.pdf", _form(form))
    ui.wait_open(page, "plafond.pdf", 1)
    page.wait_for_function("document.querySelectorAll('#form-layer .e08f-field').length === 2")
    page.wait_for_function("window.EditorJavascript.state() && window.EditorJavascript.state().open_id")
    # the decor, read apart: the analysis stopped at its limit of scripts, nothing ran yet
    state = page.evaluate("() => Editor.api('/api/javascript')")
    limits = [s for s in state["scripts"] if s["trigger"] == "lecture du fichier"]
    assert len(limits) == 1 and "500" in limits[0]["reason"], [s["trigger"] for s in state["scripts"]][-3:]
    assert state["allowed"] is False, state["allowed"]
    assert _value(page, "note") == "", _value(page, "note")
    # the path of the user: « Détails », then « Activer quand même » when it is offered
    page.locator("#js-banner").get_by_role("button", name="Détails").click()
    expect(page.locator("#js-details-list .js-item").first).to_be_visible()
    if page.locator("#js-details-activate").count():
        page.locator("#js-details-activate").click()
    else:  # not offered: the call the page would make, refused or not
        page.evaluate("() => Editor.api('/api/javascript', {method: 'POST', json: {allowed: true, "
                      "confirm: true}, handle: ['javascript_stray', 'javascript_confirm']}).catch(() => null)")
    page.wait_for_timeout(300)
    field = page.locator("#form-layer").get_by_label("total", exact=True)
    field.fill("5")
    field.press("Enter")
    page.wait_for_function("() => Editor.api('/api/overlay/fields').then((r) => "
                           "r.fields.some((x) => x.name === 'total' && x.value === '5'))")
    page.wait_for_timeout(300)
    note = _value(page, "note")
    allowed = page.evaluate("() => Editor.api('/api/javascript').then((r) => r.allowed)")
    assert note != "FORGE", (f"form {form}: the format of an action not of type JavaScript ran and wrote "
                             f"« note » (JavaScript allowed: {allowed})")
