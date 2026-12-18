"""Step 68, tour 8 ergonomics: moving a page brings back the banner closed by « Laisser bloqué ».

Path of the user: a two-page form, a calculation on each page; the user clicks « Laisser
bloqué » on the banner, then moves page 2 before page 1. The scripts are the same, only their
page changed, and nothing was ever allowed: yet the banner shows again and « Messages » says
« Le contenu du PDF a changé : son JavaScript est de nouveau bloqué et les calculs ne se font
plus ». javascript.js keys « Laisser bloqué » on the ordered list of the scripts
(contentKey), and the list follows the order of the pages.

Expected (B12 rule of tour 8): « Laisser bloqué » holds for the scripts analysed then; a page
moved changes no script, so the banner stays closed and no line says the JavaScript is blocked
again, which is false here.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures import e68_pdfs as f


def _two_pages() -> bytes:
    """Page 1: the clean form of three calculations; page 2: one more field with its own calculation."""
    doc = pymupdf.open(stream=f.human_scripts_pdf(), filetype="pdf")
    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 40), "Page deux", fontsize=14)
    w = pymupdf.Widget()
    w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    w.field_name = "total_page_deux"
    w.field_label = "total_page_deux"
    w.rect = pymupdf.Rect(230, 60, 430, 78)
    w.field_value = ""
    page.add_widget(w)
    doc.xref_set_key(w.xref, "AA", "<< /C << /S /JavaScript /JS (AFSimple_Calculate\\(\"SUM\", "
                     "new Array \\(\"produit_b4_l1\"\\)\\);) >> >>")
    return doc.tobytes(garbage=3, deflate=True)


def _scripts(page):
    reply = page.evaluate("() => Editor.api('/api/javascript')")
    return reply, sorted((s["class"], s["trigger"], s["field"]) for s in reply["scripts"])


def test_a_page_moved_after_keep_blocked_keeps_the_banner_closed(page, ui):
    ui.open_bytes(page, "deux.pdf", _two_pages())
    ui.wait_open(page, "deux.pdf", 2)
    page.wait_for_function("document.querySelectorAll('#form-layer .e08f-field').length > 5")
    banner = page.locator("#js-banner")
    expect(banner).to_be_visible()
    banner.get_by_role("button", name="Laisser bloqué").click()
    expect(banner).to_be_hidden()
    _before, scripts_before = _scripts(page)

    revision = page.evaluate("() => Editor.state.doc.revision")
    page.evaluate("async () => { await Editor.api('/api/pages/move', {json: {pages: [1], before: 0}}); "
                  "await Editor.refresh(); }")
    page.wait_for_function("(r) => Editor.state.doc.revision !== r", arg=revision)
    page.wait_for_timeout(800)
    # precondition, read apart: the same scripts, still blocked, the field of page 2 now on page 1
    after, scripts_after = _scripts(page)
    assert scripts_after == scripts_before, (scripts_before, scripts_after)
    assert after["allowed"] is False
    assert next(s["page"] for s in after["scripts"] if s["field"] == "total_page_deux") == 1

    expect(page.locator(".message", has_text="de nouveau bloqué")).to_have_count(0)
    expect(banner).to_be_hidden()


def test_a_page_deleted_after_keep_blocked_keeps_the_banner_closed(page, ui):
    """Same category: a page deleted removes scripts and adds none, so « Laisser bloqué » holds."""
    ui.open_bytes(page, "deux.pdf", _two_pages())
    ui.wait_open(page, "deux.pdf", 2)
    page.wait_for_function("document.querySelectorAll('#form-layer .e08f-field').length > 5")
    banner = page.locator("#js-banner")
    expect(banner).to_be_visible()
    banner.get_by_role("button", name="Laisser bloqué").click()
    expect(banner).to_be_hidden()
    _before, scripts_before = _scripts(page)
    revision = page.evaluate("() => Editor.state.doc.revision")
    page.evaluate("async () => { await Editor.api('/api/pages/delete', {json: {pages: [0]}}); "
                  "await Editor.refresh(); }")
    page.wait_for_function("(r) => Editor.state.doc.revision !== r", arg=revision)
    expect(page.locator("#doc-pages")).to_have_text("1 page")
    page.wait_for_timeout(800)
    # precondition, read apart: still blocked, and no script the user did not see (B14: the
    # scripts of the deleted page stay in the file, read without page)
    after, scripts_after = _scripts(page)
    assert after["allowed"] is False and after["dangerous"] is False, after
    assert set(scripts_after) <= set(scripts_before), (scripts_before, scripts_after)
    expect(page.locator(".message", has_text="Le contenu du PDF a changé")).to_have_count(0)
    expect(banner).to_be_hidden()
