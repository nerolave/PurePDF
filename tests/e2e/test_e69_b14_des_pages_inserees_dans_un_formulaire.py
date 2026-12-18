"""Step 69, security pass of the closing: pages inserted into a form whose JavaScript is allowed
bring the format of a field written in an action not of type JavaScript, and MuPDF runs it during
the insertion, before the Editor blocks the JavaScript again; the script writes a field of the
original form.

Recette 69, point 2, and the zone of the pass (« /JS ajouté après le choix »): a file that carries
a /JS in an action whose /S is not /JavaScript never gets MuPDF's JavaScript. ``allowed`` blocks
it again only at the next reading (GET /api/javascript, a field written); the insertion itself
(``pages.insert``, ``document.apply``) works on the open document while MuPDF's JavaScript is
still enabled on it, and a form opened with /NeedAppearances true has the fields the insertion
brings drawn again (step 43, ``_settle_touched``), which runs their format.

Expected: once the document holds such a script, MuPDF's JavaScript never runs it: the field
« produit_b4_l1 » of the original form never holds « FORGE ».
"""

from __future__ import annotations

import base64

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e68_pdfs as f

TARGET = "produit_b4_l1"
FORGE = 'this.getField("%s").value = "FORGE";' % TARGET


def _lit(code: str) -> str:
    return "(" + code.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ")"


def _original() -> bytes:
    """The three calculations of the form of the human, with /NeedAppearances true, as many
    producers write their forms."""
    doc = pymupdf.open("pdf", f.human_scripts_pdf())
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm/NeedAppearances", "true")
    return doc.tobytes()


def _stray_pdf(kind: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    w = pymupdf.Widget()
    w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    w.field_name = "piege"
    w.rect = pymupdf.Rect(230, 60, 430, 78)
    w.field_value = "x"
    page.add_widget(w)
    doc.xref_set_key(w.xref, "AA", "<</F <</S/%s/JS %s>> >>" % (kind, _lit(FORGE)))
    return doc.tobytes()


def _insert(page, data: bytes, route: str = 'insert'):
    page.evaluate("""async ([b64, route]) => {
        const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
        const form = new FormData();
        form.append('files', new Blob([bytes], {type: 'application/pdf'}), 'piege.pdf');
        form.append('options', JSON.stringify({after: 0}));
        await Editor.api('/api/pages/' + route, {form});
        await Editor.refresh();
    }""", [base64.b64encode(data).decode(), route])


def _value(page, name):
    fields = page.evaluate("() => Editor.api('/api/overlay/fields')")["fields"]
    got = [x["value"] for x in fields if x["name"] == name]
    assert len(got) == 1, [x["name"] for x in fields]
    return got[0]


# « Fusionner » (/api/pages/merge) goes through the same path (pages._add_sources, document.apply)
@pytest.mark.parametrize("route", ["insert", "merge"])
@pytest.mark.parametrize("kind", ["Foo", "JavaScript"])
def test_pages_inserted_after_the_choice_never_run_a_script_of_an_action_not_of_type_javascript(page, ui, kind, route):
    ui.open_bytes(page, "propre.pdf", _original())
    ui.wait_open(page, "propre.pdf", 1)
    page.wait_for_function("document.querySelectorAll('#form-layer .e08f-field').length > 5")
    page.wait_for_function("window.EditorJavascript.state() && window.EditorJavascript.state().open_id")
    banner = page.locator("#js-banner")
    banner.get_by_role("button", name="Activer les calculs").click()
    expect(banner).to_be_hidden()
    # the decor, read apart: allowed, the field still empty
    assert page.evaluate("() => Editor.api('/api/javascript').then((r) => r.allowed)") is True
    assert _value(page, TARGET) == ""
    _insert(page, _stray_pdf(kind), route)
    expect(page.locator("#doc-pages")).to_have_text("2 pages")
    page.wait_for_timeout(300)
    after = page.evaluate("() => Editor.api('/api/javascript')")
    value = _value(page, TARGET)
    assert value != "FORGE", (f"the format of type {kind} of the inserted page ran and wrote « {TARGET} » "
                              f"(allowed now: {after['allowed']}, stray told: "
                              f"{any(s.get('stray') for s in after['scripts'])})")
