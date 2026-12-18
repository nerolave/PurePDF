"""Step 68, B17 (tour 8, ergonomics): the line « de nouveau bloqué … les calculs ne se font plus »
was shown for a document never allowed.

Path of the user: open the clean form (three calculations), click « Laisser bloqué », then
insert the pages of a PDF with other scripts. The JavaScript was never allowed: « de nouveau »
and « ne se font plus » are false there, the calculations were never made.

Expected: two lines, after docs/charte-redaction.md. A JavaScript allowed just before and
blocked again says « de nouveau bloqué »; other scripts that come in while it stays blocked say
that the JavaScript added stays blocked, without « de nouveau » nor « plus ».
"""

from __future__ import annotations

import base64

import pymupdf
from playwright.sync_api import expect

from fixtures import e68_pdfs as f

MORE = "Le contenu du PDF a changé\u00a0: le JavaScript ajouté reste bloqué, comme le reste"


def _other_pdf() -> bytes:
    """One page, one field ``autre_total`` with a calculation of its own."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    w = pymupdf.Widget()
    w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    w.field_name = "autre_total"
    w.rect = pymupdf.Rect(230, 60, 430, 78)
    w.field_value = ""
    page.add_widget(w)
    doc.xref_set_key(w.xref, "AA", "<< /C << /S /JavaScript /JS (AFSimple_Calculate\\(\"SUM\", "
                     "new Array \\(\"produit_b4_l1\"\\)\\);) >> >>")
    return doc.tobytes(garbage=3, deflate=True)


def _insert(page, data: bytes):
    page.evaluate("""async (b64) => {
        const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
        const form = new FormData();
        form.append('files', new Blob([bytes], {type: 'application/pdf'}), 'autre.pdf');
        form.append('options', JSON.stringify({after: 0}));
        await Editor.api('/api/pages/insert', {form});
        await Editor.refresh();
    }""", base64.b64encode(data).decode())


def _open(page, ui):
    ui.open_bytes(page, "propre.pdf", f.human_scripts_pdf())
    ui.wait_open(page, "propre.pdf", 1)
    page.wait_for_function("document.querySelectorAll('#form-layer .e08f-field').length > 5")


def test_scripts_added_to_a_document_never_allowed_are_not_told_as_blocked_again(page, ui):
    _open(page, ui)
    banner = page.locator("#js-banner")
    banner.get_by_role("button", name="Laisser bloqué").click()
    expect(banner).to_be_hidden()
    _insert(page, _other_pdf())
    expect(page.locator("#doc-pages")).to_have_text("2 pages")
    expect(banner).to_be_visible()
    expect(page.locator(".message", has_text=MORE)).to_have_count(1)
    expect(page.locator(".message", has_text="de nouveau bloqué")).to_have_count(0)
    expect(page.locator(".message", has_text="ne se font plus")).to_have_count(0)


def test_a_javascript_allowed_then_blocked_by_new_scripts_is_told_blocked_again(page, ui):
    _open(page, ui)
    ui.open_task(page, "Protection")
    lock = page.locator("#protection-javascript")
    lock.click()
    expect(lock).to_have_text("JavaScript autorisé")
    _insert(page, _other_pdf())
    expect(page.locator("#doc-pages")).to_have_text("2 pages")
    expect(lock).to_have_text("JavaScript bloqué")
    expect(page.locator(".message", has_text="de nouveau bloqué")).to_have_count(1)
    expect(page.locator(".message", has_text=MORE)).to_have_count(0)
