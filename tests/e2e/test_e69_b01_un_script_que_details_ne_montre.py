"""Step 69, defect: a script the analysis never shows runs as a calculation.

The calculation of the field « total » is an action /S /Foo whose /JS entry and /Next entry both
name one object, itself an action /S /JavaScript /JS (event.value = "CACHE";). Since step 69 the
analysis reads the /JS of an action not of type JavaScript (point 2) and marks the object it names
as read; the walk of the chain then skips that same object as /Next, and the last pass over the
file skips it too, as read. The run of the calculations does not read the /JS of an action not of
type JavaScript, so it follows /Next to the object and runs its script. « Détails » shows one
suspect line with no code at all; the script that runs is listed nowhere. On main (before the
step) the analysis followed /Next and showed it.

Expected (recette 69, point 2, and the analysis of step 68: every script that may run is listed):
a script that writes « total » once the JavaScript is allowed is shown in « Détails », or does
not run.
Observed: « total » holds « CACHE », and no line of « Détails » holds that script.
"""

from __future__ import annotations

import re

import pymupdf
from playwright.sync_api import expect

DANGER = re.compile(r"(^|\s)js-danger(\s|$)")


def _form() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    w = pymupdf.Widget()
    w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    w.field_name = "total"
    w.rect = pymupdf.Rect(230, 100, 430, 120)
    w.field_value = ""
    page.add_widget(w)
    total = w.xref
    hidden = doc.get_new_xref()
    doc.update_object(hidden, '<</S/JavaScript/JS (event.value = "CACHE";)>>')
    doc.xref_set_key(total, "AA", "<</C <</S/Foo/JS %d 0 R/Next %d 0 R>> >>" % (hidden, hidden))
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm/CO", "[%d 0 R]" % total)
    return doc.tobytes()


def _value(page, name):
    fields = page.evaluate("() => Editor.api('/api/overlay/fields')")["fields"]
    got = [x["value"] for x in fields if x["name"] == name]
    assert len(got) == 1, [x["name"] for x in fields]
    return got[0]


def test_a_script_that_runs_is_shown_in_the_details(page, ui):
    ui.open_bytes(page, "cache.pdf", _form())
    ui.wait_open(page, "cache.pdf", 1)
    page.wait_for_function("document.querySelectorAll('#form-layer .e08f-field').length === 1")
    expect(page.locator("#js-banner")).to_have_class(DANGER)
    assert _value(page, "total") == "", _value(page, "total")   # blocked, nothing ran
    page.locator("#js-banner").get_by_role("button", name="Détails").click()
    items = page.locator("#js-details-list .js-item")
    expect(items.first).to_be_visible()
    # every line of the details, the code of each script included (textContent: the <pre> too)
    listed = page.locator("#js-details-list").evaluate("(e) => e.textContent")
    # B02, B03 (step 69): such a file is never allowed, by the page or by a call of its own;
    # the button « Activer quand même » is not offered, the reason is said instead
    expect(page.locator("#js-details-activate")).to_have_count(0)
    expect(page.locator(".js-stray")).to_contain_text("n'active pas son JavaScript")
    code = page.evaluate("() => Editor.api('/api/javascript', {method: 'POST', json: {allowed: true, "
                         "confirm: true}, handle: ['javascript_stray']}).then(() => 'allowed', (e) => e.code)")
    assert code == "javascript_stray", code
    assert page.evaluate("() => Editor.api('/api/javascript').then((r) => r.allowed)") is False
    page.wait_for_timeout(300)
    ran = _value(page, "total") == "CACHE"
    assert not ran or "CACHE" in listed, ("a script ran that « Détails » never showed", listed)
