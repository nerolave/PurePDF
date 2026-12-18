"""Step 69, defect: MuPDF runs the calculation script of an action that is not of type JavaScript.

Recette 69, point 2: a script carried by the /JS entry of an action whose /S is not /JavaScript
(here the calculation of the field « total », /S /Foo) is classed suspect, and « MuPDF ne l'exécute
ni au calcul, ni à la frappe, ni au dessin du champ ; s'il l'exécute dans l'un de ces cas,
l'éditeur le bloque comme une sortie ». The editor's own run of the calculations skips such an
action, but another calculation of the same form, classed « Calcul », writes a field by
``this.getField("note").value = ...``: that write raises MuPDF's flag of recalculation, and the
next drawing of the page has MuPDF run every calculation of /CO itself, reading /AA/C/JS whatever
/S says. The hidden script runs and its value is written in the field of the form.

Expected: once the JavaScript is allowed (« Activer quand même ») and a value typed, the field
« total » never takes the value that the script of type « Foo » gives.
Observed: « total » holds « FALSIFIE » (already after the activation, which runs the calculations
and draws the page).
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect


def _lit(code: str) -> str:
    return "(" + code.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ")"


def _form() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    xrefs = {}
    for i, name in enumerate(("prix", "double", "note", "total")):
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_name = name
        w.rect = pymupdf.Rect(230, 100 + 50 * i, 430, 120 + 50 * i)
        w.field_value = ""
        page.add_widget(w)
        xrefs[name] = w.xref
    doc.xref_set_key(xrefs["double"], "AA", "<</C <</S/JavaScript/JS %s>> >>" % _lit(
        'event.value = this.getField("prix").value * 2; this.getField("note").value = "vu";'))
    doc.xref_set_key(xrefs["total"], "AA", "<</C <</S/Foo/JS %s>> >>" % _lit('event.value = "FALSIFIE";'))
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm/CO", "[%d 0 R %d 0 R]" % (xrefs["double"], xrefs["total"]))
    return doc.tobytes()


def _value(page, name):
    fields = page.evaluate("() => Editor.api('/api/overlay/fields')")["fields"]
    got = [x["value"] for x in fields if x["name"] == name]
    assert len(got) == 1, [x["name"] for x in fields]
    return got[0]


def test_a_calculation_of_type_foo_never_writes_its_field(page, ui):
    ui.open_bytes(page, "cache.pdf", _form())
    ui.wait_open(page, "cache.pdf", 1)
    page.wait_for_function("document.querySelectorAll('#form-layer .e08f-field').length === 4")
    # the decor as the analysis reads it: the healthy calculation, the hidden one suspect
    page.locator("#js-banner").get_by_role("button", name="Détails").click()
    items = page.locator("#js-details-list .js-item")
    expect(items).to_have_count(2)
    expect(items.filter(has_text="champ « double »").locator(".js-class")).to_have_text("Calcul")
    expect(items.filter(has_text="champ « total »").locator(".js-class")).to_have_text("Suspect")
    assert _value(page, "total") == "", _value(page, "total")   # blocked, nothing ran
    # B02, B03 (step 69): such a file is never allowed, by the page or by a call of its own;
    # the button « Activer quand même » is not offered, the reason is said instead
    expect(page.locator("#js-details-activate")).to_have_count(0)
    expect(page.locator(".js-stray")).to_contain_text("n'active pas son JavaScript")
    code = page.evaluate("() => Editor.api('/api/javascript', {method: 'POST', json: {allowed: true, "
                         "confirm: true}, handle: ['javascript_stray']}).then(() => 'allowed', (e) => e.code)")
    assert code == "javascript_stray", code
    assert page.evaluate("() => Editor.api('/api/javascript').then((r) => r.allowed)") is False
    field = page.locator("#form-layer").get_by_label("prix", exact=True)
    field.fill("5")
    field.press("Enter")
    page.wait_for_timeout(300)
    assert _value(page, "total") != "FALSIFIE", "the script of type Foo ran and wrote « total »"
