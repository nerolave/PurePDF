"""Step 39, security pass of tour 3: « Préparer » shows the note of another document while the
fields of the document just opened are being read.

Since commits ff6026e and f649d61 (B01, B03, B04), ``sync`` of ``app/static/formprep.js`` keeps,
when a revision comes while the task Formulaire is not shown, « what describes the document » of
the former reply (``editable``, ``reason``, ``xfa``). A new revision is also the opening of
another document: the kept reply then describes the document closed. Shown again, « Préparer »
writes its note (here « Ce formulaire est au format XFA ... ») and hides its bar of types for a
document that has neither XFA nor protection, until the read of the new document answers.

Expected (recipe, points 4 and 6; property 5 of the pass: a panel shown never shows the data of
another document): while the fields of the document opened are read, no note of the former
document; once the read answers, the bar of types of this editable form. The read is held by
the test so that the window can be seen.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

HOLD = """() => {
  const fetch0 = window.fetch;
  window.__hold = new Promise((r) => { window.__release = r; });
  window.fetch = function (input, init) {
    const url = String((input && input.url) || input);
    const reply = fetch0.apply(this, arguments);
    return /\\/api\\/formprep\\/fields(\\?|$)/.test(url) ? reply.then((r) => window.__hold.then(() => r)) : reply;
  };
}"""

XFA_NOTE = "Ce formulaire est au format XFA"


def _form(path, xfa: bool) -> None:
    doc = pymupdf.open()
    p = doc.new_page(width=595, height=842)
    p.insert_text((72, 100), "Formulaire XFA" if xfa else "Formulaire simple", fontsize=14)
    for i, name in enumerate(("Nom", "Ville")):
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_name = name
        w.rect = pymupdf.Rect(72, 200 + 40 * i, 300, 224 + 40 * i)
        p.add_widget(w)
    if xfa:
        doc.xref_set_key(doc.pdf_catalog(), "AcroForm/XFA", "(template)")
    doc.save(str(path))
    doc.close()


def test_preparer_shows_no_note_of_the_document_closed(page, ui, tmp_path):
    first, second = tmp_path / "xfa.pdf", tmp_path / "simple.pdf"
    _form(first, xfa=True)
    _form(second, xfa=False)
    side = page.locator("#side")
    note = page.locator(".e29-prep p[role=note]")
    types = page.locator(".e29-types")

    # precondition: on the XFA document, « Préparer » shows the note of XFA, no bar of types
    page.evaluate("p => { window.__opened = Editor._openPath(p); }", str(first))
    ui.wait_open(page, "xfa.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.wait_for_function("() => Editor.callsAnswered().then(() => true)")
    side.get_by_role("button", name="Préparer", exact=True).click()
    expect(note).to_be_visible()
    expect(note).to_contain_text(XFA_NOTE)
    side.get_by_role("button", name="Remplir", exact=True).click()

    # the task Formulaire is left (not shown), then the other document is opened
    ui.open_task(page, "Structure")
    page.evaluate(HOLD)
    page.evaluate("p => { window.__opened = Editor._openPath(p); }", str(second))
    ui.wait_open(page, "simple.pdf", 1)
    page.wait_for_timeout(300)
    ui.open_task(page, "Formulaire")
    side.get_by_role("button", name="Préparer", exact=True).click()
    expect(page.locator("#app-frame")).to_have_attribute("data-formulaire", "preparer")
    page.wait_for_timeout(300)
    shown_note = note.is_visible() and note.text_content()
    bar_while_read = types.is_visible()
    page.evaluate("() => window.__release()")
    # the read of the document opened answers: an editable form, its bar of types, no note
    expect(types).to_be_visible()
    expect(note).to_be_hidden()
    assert not (shown_note and XFA_NOTE in shown_note), (
        f"while the fields of simple.pdf were read, « Préparer » showed the note of xfa.pdf: "
        f"{shown_note!r} (bar of types visible: {bar_while_read})")
