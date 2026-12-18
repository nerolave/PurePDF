"""Step 39, tour 2: « Préparer » shown draws, and lets the user choose, the fields of a former
revision while the fields of the current one are being read.

Since commit ff6026e (B01) the panel Formulaire keeps the reply of the former revision when a
revision comes while it is not shown (``sync`` of ``app/static/formprep.js``), so that « Préparer »
shows its bar of types without a note of failure. But ``draw`` then draws ``prep.fields`` of that
former revision on the page, a click chooses them, and Suppr posts their xrefs with the former
``doc_token``.

Expected (recipe, point 4: once the panel is shown, it shows the state of the current revision,
never the one of a former revision): no field drawn nor chosen until the read of the current
revision answers; the bar of types stays and no note of failure shows (B01). The read is held by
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


def test_preparer_draws_no_field_of_a_former_revision(page, ui, tmp_path):
    path = tmp_path / "formulaire.pdf"
    _pdf(path)
    page.evaluate("p => { window.__opened = Editor._openPath(p); }", str(path))
    ui.wait_open(page, "formulaire.pdf", 1)
    side = page.locator("#side")
    fields = page.locator(".e29-field")
    types = page.locator(".e29-types")
    note = page.locator(".e29-prep p[role=note]")

    # precondition: « Préparer » draws the two fields of this revision
    ui.open_task(page, "Formulaire")
    page.wait_for_function("() => Editor.callsAnswered().then(() => true)")
    side.get_by_role("button", name="Préparer", exact=True).click()
    expect(fields).to_have_count(2)
    side.get_by_role("button", name="Remplir", exact=True).click()

    page.evaluate(HOLD)
    # a gesture made with the task Formulaire not shown moves the fields (a new revision)
    before = page.evaluate("Editor.state.doc.revision")
    ui.command(page, "Tourner à droite").click()
    page.wait_for_function("(r) => Editor.state.doc.revision !== r", arg=before)
    page.wait_for_timeout(300)
    ui.open_task(page, "Formulaire")
    side.get_by_role("button", name="Préparer", exact=True).click()
    expect(page.locator("#app-frame")).to_have_attribute("data-formulaire", "preparer")
    page.wait_for_timeout(300)
    drawn = fields.count()
    # a click where the former first field was drawn must choose nothing
    if drawn:
        fields.first.click()
    chosen = page.evaluate("() => window.EditorFormPrep.selection().length")
    bar = types.is_visible()
    shown_note = note.is_visible() and note.text_content()
    page.evaluate("() => window.__release()")
    expect(fields).to_have_count(2)
    assert drawn == 0 and chosen == 0, (
        f"while the fields of the current revision were read, « Préparer » drew {drawn} fields "
        f"of the former revision ({chosen} chosen by a click)")
    assert bar and shown_note is False, f"bar of types visible={bar}, note {shown_note!r} (B01)"
