"""Step 69, security pass of the closing: the format of a field written in an action not of type
JavaScript, carried by an ancestor 40 levels up the /Parent chain of the field, is not told an
action not of type JavaScript, and MuPDF runs it.

Recette 69, point 2, and the zone of the pass: a file that carries a /JS in an action whose /S is
not /JavaScript never gets MuPDF's JavaScript. MuPDF reads ``/AA/F/JS`` of a field up its whole
/Parent chain (``pdf_dict_getp_inheritable``, checked up to 150 levels by a probe of the engine),
whatever /S says. The analysis reads the scripts of a field up to 32 levels only
(``_field_scripts``); a node above, with neither /T nor /FT, is met again only by the last pass
over the file, which writes one line « autre endroit du fichier » without the mark ``stray``. So
``has_stray`` answers no: the file is red, « Détails » offers « Activer quand même », and once
allowed, a value typed in « total » has MuPDF draw the field and run that format, which writes
« FORGE » in the field « note ».

Expected: such a file never gets MuPDF's JavaScript: the activation is refused or, allowed, the
script of the action not of type JavaScript writes nothing; « note » never holds « FORGE ».
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

FORGE = 'this.getField("note").value = "FORGE";'
DEPTH = 40


def _lit(code: str) -> str:
    return "(" + code.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ")"


def _form() -> tuple[bytes, int]:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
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
    top = doc.get_new_xref()
    doc.update_object(top, "<</AA <</F <</S/Foo/JS %s>> >> >>" % _lit(FORGE))
    parent = top
    for _ in range(DEPTH - 1):
        node = doc.get_new_xref()
        doc.update_object(node, "<</Parent %d 0 R>>" % parent)
        parent = node
    # the field node of « total » (PyMuPDF writes the widget as its kid) hangs under the chain
    field = int(doc.xref_get_key(xrefs["total"], "Parent")[1].split()[0])
    doc.xref_set_key(field, "Parent", "%d 0 R" % parent)
    return doc.tobytes(), top


def _value(page, name):
    fields = page.evaluate("() => Editor.api('/api/overlay/fields')")["fields"]
    got = [x["value"] for x in fields if x["name"] == name]
    assert len(got) == 1, [x["name"] for x in fields]
    return got[0]


def test_a_script_of_an_action_not_of_type_javascript_far_up_the_parents_never_runs(page, ui):
    data, top = _form()
    # the decor, read apart: the script is on the node 40 levels above the field « total »
    doc = pymupdf.open("pdf", data)
    assert "/S/Foo" in doc.xref_object(top, compressed=True)
    doc.close()
    ui.open_bytes(page, "parents.pdf", data)
    ui.wait_open(page, "parents.pdf", 1)
    page.wait_for_function("document.querySelectorAll('#form-layer .e08f-field').length === 2")
    page.wait_for_function("window.EditorJavascript.state() && window.EditorJavascript.state().open_id")
    state = page.evaluate("() => Editor.api('/api/javascript')")
    assert state["javascript"] is True and state["allowed"] is False, state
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
    assert note != "FORGE", ("the format of an action not of type JavaScript, 40 parents up, ran and "
                             f"wrote « note » (JavaScript allowed: {allowed})")
