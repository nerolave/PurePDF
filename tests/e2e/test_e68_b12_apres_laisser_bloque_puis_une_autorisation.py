"""Step 68, B12 (tour 7, ergonomics): the JavaScript is blocked again in silence after pages
are inserted, when the banner of this opening was closed once by « Laisser bloqué ».

Path of the user: open a clean form (three calculations), click « Laisser bloqué » on the
banner, later allow the JavaScript by the lock of « Protection » (« JavaScript autorisé »; the
messages say « JavaScript autorisé pour ce fichier : les calculs se font. »), then insert the
pages of a PDF with a script of output. Since B05 the JavaScript goes back to blocked
(``allowed`` false, ``dangerous`` true), but javascript.js kept the banner hidden for this
``open_id`` (the set ``dismissed`` of the closing, given for the content and the choice of
before) and its warning line was already given (``warned``): nothing on screen said the
calculations stopped. A field changed afterwards keeps its old computed total (« 9 000 € »
instead of « 12 000 € »), which a save writes in the file. Recette 68, point 2 (a PDF that holds
a script of output opens the red banner) and point 4 (the page shows the values computed).

Expected (B12, the whole category): a « Laisser bloqué » holds for the content analysed then
only; once the JavaScript is blocked again, or the content changes while blocked, the banner
shows again and « Messages » says the JavaScript is blocked again (B17: or, never allowed
just before, that the JavaScript added stays blocked). The user's own block by the
lock is not told as a blocking again, and the same scripts read again keep the banner closed.
"""

from __future__ import annotations

import base64
import re

import pymupdf
from playwright.sync_api import expect

from fixtures import e68_pdfs as f


def _red_pdf() -> bytes:
    """One page, one field ``autre_total`` whose calculation calls app.launchURL (output)."""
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


def _type(page, values):
    layer = page.locator("#form-layer")
    for name, value in values.items():
        field = layer.get_by_label(name, exact=True)
        field.fill(value)
        field.press("Enter")
        page.wait_for_function("([n, v]) => Editor.api('/api/overlay/fields').then((r) => "
                               "r.fields.some((x) => x.name === n && x.value === v))", arg=[name, value])


def _state(page):
    return page.evaluate("() => Editor.api('/api/javascript')")


def _again(page):
    return page.locator(".message", has_text="de nouveau bloqué")


def _more(page):
    """B17: other scripts while never allowed, told without « de nouveau »."""
    return page.locator(".message", has_text="le JavaScript ajouté reste bloqué")


def _insert(page, data: bytes):
    page.evaluate("""async (b64) => {
        const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
        const form = new FormData();
        form.append('files', new Blob([bytes], {type: 'application/pdf'}), 'rouge.pdf');
        form.append('options', JSON.stringify({after: 0}));
        await Editor.api('/api/pages/insert', {form});
        await Editor.refresh();
    }""", base64.b64encode(data).decode())


def _open(page, ui):
    ui.open_bytes(page, "propre.pdf", f.human_scripts_pdf())
    ui.wait_open(page, "propre.pdf", 1)
    page.wait_for_function("document.querySelectorAll('#form-layer .e08f-field').length > 5")


def test_pages_inserted_after_keep_blocked_then_allowed_say_the_javascript_is_blocked_again(page, ui):
    _open(page, ui)
    banner = page.locator("#js-banner")
    banner.get_by_role("button", name="Laisser bloqué").click()
    expect(banner).to_be_hidden()
    ui.open_task(page, "Protection")
    lock = page.locator("#protection-javascript")
    lock.click()
    expect(lock).to_have_text("JavaScript autorisé")
    _type(page, f.VALUES)
    total = page.locator("#form-layer").get_by_label("produit_b4_l4", exact=True)
    expect(total).to_have_value("9 000 €")

    _insert(page, _red_pdf())
    expect(page.locator("#doc-pages")).to_have_text("2 pages")
    # precondition, read apart: the content changed and the JavaScript is blocked again
    after = _state(page)
    assert after["dangerous"] is True and after["allowed"] is False, after
    expect(lock).to_have_text("JavaScript bloqué")

    # the defect: nothing in sight said so; the rule: the red banner shows again and « Messages » says so
    expect(banner).to_be_visible()
    expect(banner).to_have_class(re.compile(r"\bjs-danger\b"))
    expect(_again(page)).to_have_count(1)


def test_keep_blocked_holds_for_the_content_of_then_only(page, ui):
    """Closed by « Laisser bloqué » and never allowed: other scripts inserted show the banner again."""
    _open(page, ui)
    banner = page.locator("#js-banner")
    banner.get_by_role("button", name="Laisser bloqué").click()
    expect(banner).to_be_hidden()
    expect(_again(page)).to_have_count(0)
    _insert(page, _red_pdf())
    expect(page.locator("#doc-pages")).to_have_text("2 pages")
    expect(banner).to_be_visible()
    expect(banner).to_have_class(re.compile(r"\bjs-danger\b"))
    expect(_more(page)).to_have_count(1)
    # closed again, the same scripts read again keep it closed: a rotation changes no script
    banner.get_by_role("button", name="Laisser bloqué").click()
    expect(banner).to_be_hidden()
    revision = page.evaluate("() => Editor.state.doc.revision")
    page.evaluate("async () => { await Editor.api('/api/pages/rotate', {json: {pages: [0], delta: 90}}); "
                  "await Editor.refresh(); }")
    page.wait_for_function("(r) => Editor.state.doc.revision !== r", arg=revision)
    page.wait_for_timeout(800)
    expect(banner).to_be_hidden()
    expect(_more(page)).to_have_count(1)


def test_blocked_by_the_user_is_not_told_as_blocked_again(page, ui):
    """The user's own block by the lock is told by its own line, not as a blocking again."""
    _open(page, ui)
    ui.open_task(page, "Protection")
    lock = page.locator("#protection-javascript")
    lock.click()
    expect(lock).to_have_text("JavaScript autorisé")
    lock.click()
    expect(lock).to_have_text("JavaScript bloqué")
    expect(page.locator(".message", has_text="JavaScript bloqué pour ce fichier")).to_have_count(1)
    expect(_again(page)).to_have_count(0)
