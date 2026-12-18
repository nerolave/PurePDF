"""Step 69, defect: the format script of an action that is not of type JavaScript runs and writes
another field of the form.

Recette 69, point 2: a script carried by the /JS entry of an action whose /S is not /JavaScript
(here the format of the field « total », /S /Foo) is classed suspect, and « MuPDF ne l'exécute ni
au calcul, ni à la frappe, ni au dessin du champ ; s'il l'exécute dans l'un de ces cas, l'éditeur
le bloque comme une sortie ». MuPDF runs it when it draws the field (it reads /AA/F/JS whatever
/S says), and the editor only refuses its outputs: the rest of the script runs, here a write of the
field « note » by ``this.getField("note").value = ...``, kept in the document and in its save.

Expected: once the JavaScript is allowed (« Activer quand même ») and a value typed in « total »,
the script of type « Foo » writes nothing: « note » stays empty.
Observed: « note » holds « FORGE ».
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
    for i, name in enumerate(("total", "note")):
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_name = name
        w.rect = pymupdf.Rect(230, 100 + 50 * i, 430, 120 + 50 * i)
        w.field_value = ""
        page.add_widget(w)
        xrefs[name] = w.xref
    doc.xref_set_key(xrefs["total"], "AA", "<</F <</S/Foo/JS %s>> >>" % _lit(
        'this.getField("note").value = "FORGE";'))
    return doc.tobytes()


def _value(page, name):
    fields = page.evaluate("() => Editor.api('/api/overlay/fields')")["fields"]
    got = [x["value"] for x in fields if x["name"] == name]
    assert len(got) == 1, [x["name"] for x in fields]
    return got[0]


def test_a_format_of_type_foo_never_writes_another_field(page, ui):
    ui.open_bytes(page, "format.pdf", _form())
    ui.wait_open(page, "format.pdf", 1)
    page.wait_for_function("document.querySelectorAll('#form-layer .e08f-field').length === 2")
    page.locator("#js-banner").get_by_role("button", name="Détails").click()
    item = page.locator("#js-details-list .js-item")
    expect(item).to_have_count(1)
    expect(item.locator(".js-class")).to_have_text("Suspect")
    expect(item.locator(".js-where")).to_have_text("format, champ « total », page 1")
    assert _value(page, "note") == "", _value(page, "note")   # blocked, nothing ran
    # B02, B03 (step 69): such a file is never allowed, by the page or by a call of its own;
    # the button « Activer quand même » is not offered, the reason is said instead
    expect(page.locator("#js-details-activate")).to_have_count(0)
    expect(page.locator(".js-stray")).to_contain_text("n'active pas son JavaScript")
    code = page.evaluate("() => Editor.api('/api/javascript', {method: 'POST', json: {allowed: true, "
                         "confirm: true}, handle: ['javascript_stray']}).then(() => 'allowed', (e) => e.code)")
    assert code == "javascript_stray", code
    assert page.evaluate("() => Editor.api('/api/javascript').then((r) => r.allowed)") is False
    field = page.locator("#form-layer").get_by_label("total", exact=True)
    field.fill("5")
    field.press("Enter")
    page.wait_for_timeout(300)
    assert _value(page, "note") != "FORGE", "the format of type Foo ran and wrote « note »"
