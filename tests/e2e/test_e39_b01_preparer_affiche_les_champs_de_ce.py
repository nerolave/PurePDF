"""Step 39, ergonomics pass, tour 1: « Préparer » says « Les champs de ce document n'ont pas pu
être lus. » while the fields are being read, after a gesture made with the task Formulaire not
shown.

Since step 39 the panel Formulaire drops its reading of ``GET /api/formprep/fields`` when a
revision comes while it is not shown (``prep = null`` in ``sync`` of ``app/static/formprep.js``),
and reads again when it is shown. Until that read answers, ``renderLead`` takes the missing reply
for a refused one: a click on « Préparer » in that time shows the error note « Les champs de ce
document n'ont pas pu être lus. » and no bar of types, though nothing failed. Before the step
(commit 1dab332) ``prep`` was set back to null only when no document was open: the panel kept the
reply of the former revision while the new one was read, and « Préparer » showed its bar of types.

Expected (recipe, points 4 and 6: the panel shown shows the state of the current revision, the
same contents as before, only sooner): no error note while the read under way has not failed.
The read is held by the test so that the window, one read long in use, can be seen.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

ART = "tmp/boucle/editeur-pdf-39/t1-ergonomie/"
FALSE_NOTE = "Les champs de ce document n'ont pas pu être lus."


def _pdf(path) -> None:
    doc = pymupdf.open()
    p = doc.new_page(width=595, height=842)
    p.insert_text((72, 100), "Formulaire", fontsize=14)
    for i, name in enumerate(("Nom", "Ville")):
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_name = name
        w.rect = pymupdf.Rect(72, 200 + 40 * i, 300, 224 + 40 * i)
        p.add_widget(w)
    doc.save(str(path))
    doc.close()


def _settle(page):
    page.wait_for_function("() => Editor.callsAnswered().then(() => true)")


def test_preparer_shows_no_error_while_its_fields_are_read(page, ui, tmp_path):
    path = tmp_path / "formulaire.pdf"
    _pdf(path)
    page.evaluate("p => { window.__opened = Editor._openPath(p); }", str(path))
    ui.wait_open(page, "formulaire.pdf", 1)
    side = page.locator("#side")
    note = page.locator(".e29-prep p[role=note]")
    types = page.locator(".e29-types")

    # precondition: the fields of this document are read without fault, « Préparer » shows its bar
    ui.open_task(page, "Formulaire")
    _settle(page)
    side.get_by_role("button", name="Préparer", exact=True).click()
    expect(types).to_be_visible()
    expect(note).to_be_hidden()
    side.get_by_role("button", name="Remplir", exact=True).click()

    # from now on the replies of GET /api/formprep/fields are held until the test lets them go
    # (before the step the gesture asks one; since, the showing of the task does)
    page.evaluate("""() => {
      const fetch0 = window.fetch;
      window.__hold = new Promise((r) => { window.__release = r; });
      window.fetch = function (input, init) {
        const url = String((input && input.url) || input);
        const reply = fetch0.apply(this, arguments);
        return /\\/api\\/formprep\\/fields(\\?|$)/.test(url) ? reply.then((r) => window.__hold.then(() => r)) : reply;
      };
    }""")
    # a gesture made with the task Formulaire not shown (a new revision)
    before = page.evaluate("Editor.state.doc.revision")
    ui.command(page, "Tourner à droite").click()
    page.wait_for_function("(r) => Editor.state.doc.revision !== r", arg=before)
    page.wait_for_timeout(300)
    ui.open_task(page, "Formulaire")
    side.get_by_role("button", name="Préparer", exact=True).click()
    expect(page.locator("#app-frame")).to_have_attribute("data-formulaire", "preparer")
    page.wait_for_timeout(300)
    expect(note).to_have_count(1)
    shown_note = note.is_visible() and note.text_content()
    bar = types.is_visible()
    page.locator("#side").screenshot(path=ART + "preparer_message_faux.png")
    page.evaluate("() => window.__release()")
    # the read under way does not fail: once it answers, the bar of types is there
    expect(types).to_be_visible()
    expect(note).to_be_hidden()
    assert shown_note is False and bar, (
        f"while the fields were read, « Préparer » showed the note {shown_note!r} and its bar of "
        f"types visible={bar}; the read then answered without fault")
