"""Step 68, tour 9 ergonomics: a JavaScript allowed from the opening (file remembered as
allowed, or « Options » set to « Autorisé ») and blocked by pages inserted with a new script is
told « il reste bloqué tant que vous ne l'activez pas », never « de nouveau bloqué ».

Path of the user: allow the calculations of a form, open the same file again (recette 68,
point 6: it opens allowed, no banner, the calculations run), then insert the pages of a PDF with
a script of output. The JavaScript goes back to blocked and the red banner shows, but
« Messages » says the generic warning of a first opening (« Ce PDF contient du JavaScript : il
reste bloqué tant que vous ne l'activez pas »): javascript.js only records the scripts told
(``warned``) on a blocked reply, so an opening that was allowed from its first reading has no
record and falls on WARNING instead of BLOCKED_AGAIN. The line says the opposite of what
happened: the calculations ran until the insertion and stop now (B12, B17).

Expected: a JavaScript allowed just before and blocked by a change of content is told
« de nouveau bloqué », whatever the way it was allowed (banner, lock, memory, « Options »).
"""

from __future__ import annotations

import base64
import re

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e68_pdfs as f


def _red_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    w = pymupdf.Widget()
    w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    w.field_name = "autre_total"
    w.rect = pymupdf.Rect(230, 60, 430, 78)
    w.field_value = ""
    page.add_widget(w)
    doc.xref_set_key(w.xref, "AA", "<< /C << /S /JavaScript /JS (app.launchURL\\(\"http://exemple.invalid/\"\\);) >> >>")
    return doc.tobytes(garbage=3, deflate=True)


def _insert(page, data: bytes):
    page.evaluate("""async (b64) => {
        const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
        const form = new FormData();
        form.append('files', new Blob([bytes], {type: 'application/pdf'}), 'rouge.pdf');
        form.append('options', JSON.stringify({after: 0}));
        await Editor.api('/api/pages/insert', {form});
        await Editor.refresh();
    }""", base64.b64encode(data).decode())


def _open(page, ui, data, name):
    ui.open_bytes(page, name, data)
    ui.wait_open(page, name, 1)
    page.wait_for_function("document.querySelectorAll('#form-layer .e08f-field').length > 5")
    page.wait_for_function("window.EditorJavascript.state() && window.EditorJavascript.state().open_id")


def test_a_file_opened_allowed_then_blocked_by_inserted_pages_is_told_blocked_again(page, ui):
    data = f.human_scripts_pdf()
    _open(page, ui, data, "propre.pdf")
    banner = page.locator("#js-banner")
    banner.get_by_role("button", name="Activer les calculs").click()
    expect(banner).to_be_hidden()

    _open(page, ui, data, "encore.pdf")
    page.wait_for_timeout(300)
    # precondition, read apart: this opening is allowed from its first reading
    assert page.evaluate("window.EditorJavascript.state().allowed") is True
    expect(banner).to_be_hidden()

    _insert(page, _red_pdf())
    expect(page.locator("#doc-pages")).to_have_text("2 pages")
    after = page.evaluate("() => Editor.api('/api/javascript')")
    assert after["allowed"] is False and after["dangerous"] is True, after
    expect(banner).to_be_visible()
    expect(banner).to_have_class(re.compile(r"\bjs-danger\b"))

    # B18, closed by step 69: told « de nouveau bloqué » in « Messages » and in the banner
    try:
        expect(page.locator(".message", has_text="de nouveau bloqué")).to_have_count(1)
    except AssertionError:
        raise AssertionError("no line « de nouveau bloqué »; the messages say: "
                             + " | ".join(page.locator(".message").all_inner_texts())) from None
    expect(page.locator("#js-banner-text")).to_contain_text("de nouveau bloqué")
