"""Step 69, security pass of the closing: for a file read only in part by the analysis (more than
500 scripts) in which the server does find a script in an action not of type JavaScript, « Détails »
still offers « Activer quand même », which the server then refuses.

Recette 69, point 2, and the zone of the pass (« bouton absent de Détails »): a file that hides a
script in an action not of type JavaScript is never allowed, and « Détails » says why instead of
offering the button (``.js-stray``, B02 and B03). The page decides from the mark ``stray`` of the
lines of the analysis; for a file read in part, ``has_stray`` finds the action by its text search
on the server, but no line carries the mark: the page shows « Activer quand même », and its click
only brings the refusal ``javascript_stray`` (409) as a passing notice.

Expected: « Détails » of such a file offers no « Activer quand même » and says the reason, as for
the same action in a file read whole.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

FORGE = 'this.getField("note").value = "FORGE";'
LINKS = 501   # one more than the 500 scripts the analysis reads


def _lit(code: str) -> str:
    return "(" + code.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ")"


def _form() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    for i in range(LINKS):
        y = 300 + (i % 40) * 10
        page.insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(20, y, 30, y + 8),
                          "uri": "http://exemple.invalid/"})
    xrefs = {}
    for i, name in enumerate(("total", "note")):
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_name = name
        w.rect = pymupdf.Rect(230, 100 + 50 * i, 430, 120 + 50 * i)
        w.field_value = ""
        page.add_widget(w)
        xrefs[name] = w.xref
    for xref in range(1, doc.xref_length()):
        if "/Subtype/Link" in doc.xref_object(xref, compressed=True):
            doc.xref_set_key(xref, "A", "<</S/JavaScript/JS(var a = 1;)>>")
    doc.xref_set_key(xrefs["total"], "AA", "<</F <</S/Foo/JS %s>> >>" % _lit(FORGE))
    return doc.tobytes()


def test_details_of_a_file_read_in_part_with_such_an_action_offer_no_activation(page, ui):
    ui.open_bytes(page, "plafond.pdf", _form())
    ui.wait_open(page, "plafond.pdf", 1)
    page.wait_for_function("window.EditorJavascript.state() && window.EditorJavascript.state().open_id")
    # the decor, read apart: read in part, and the server refuses to allow it
    state = page.evaluate("() => Editor.api('/api/javascript')")
    assert any(s["trigger"] == "lecture du fichier" for s in state["scripts"])
    code = page.evaluate("() => Editor.api('/api/javascript', {method: 'POST', json: {allowed: true, "
                         "confirm: true}, handle: ['javascript_stray']}).then(() => 'allowed', (e) => e.code)")
    assert code == "javascript_stray", code
    page.locator("#js-banner").get_by_role("button", name="Détails").click()
    expect(page.locator("#js-details-list .js-item").first).to_be_visible()
    expect(page.locator("#js-details-activate")).to_have_count(0)
    expect(page.locator(".js-stray")).to_contain_text("n'active pas son JavaScript")
