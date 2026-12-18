"""Step 39, closing ergonomics pass (tour 5): « Annuler » pressed while a field drawn in
« Préparer » waits for the read of the fields undoes the field, but says it undid the operation
before it.

Since 3df06a2 (B08) a gesture of « Préparer » asked during the read of the fields of the current
revision waits for that read (``readCurrent`` in ``send`` of ``app/static/formprep.js``) before its
call leaves. While it waits, no call that changes the document runs (``changing`` of core.js is
0), so « Annuler » is not held by « Une opération est en cours » : ``stepHistory`` reads the label
of the last step (the rotation), then its call waits for the writes of « Préparer » (the watcher
``before`` awaits ``flushAll``), so the field is created first and it is the field that is undone.
The message says « Opération annulée : rotation des pages. » while the page is still turned and
the field is gone. At commit 1dab332 the fields were read at the revision itself, the field was
created at once, and the same « Annuler » said « Opération annulée : créer le champ Texte1. »
(probe ``sonde_annuler.py`` of the artefacts, case without a held read).

Expected (recipe, « Rien de ce que l'humain voit ne change »): the message of « Annuler » names the
step it undid (or « Annuler » is held while the gesture is under way, as it is while its call
runs). The read is held by the test so that the window can be seen; in use it lasts one
``GET /api/formprep/fields`` of the document open.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

ART = "tmp/boucle/editeur-pdf-39/t5-ergonomie/"

HOLD = """() => {
  const fetch0 = window.fetch;
  window.__hold = new Promise((r) => { window.__release = r; });
  window.fetch = function (input, init) {
    const url = String((input && input.url) || input);
    const reply = fetch0.apply(this, arguments);
    return /\\/api\\/formprep\\/fields(\\?|$)/.test(url) ? reply.then((r) => window.__hold.then(() => r)) : reply;
  };
}"""

COUNT = "Editor.api('/api/formprep/fields', {quiet: true}).then(r => r.fields.length)"
MESSAGES = "Array.from(document.querySelectorAll('#messages > .message')).map(m => m.textContent.trim())"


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


def _settle(page) -> None:
    page.wait_for_function("() => Editor.callsAnswered().then(() => true)")


def _draw(page, fy: float) -> None:
    box = page.locator("#page-image").bounding_box()
    x0, y0 = box["x"] + box["width"] * 0.2, box["y"] + box["height"] * fy
    page.mouse.move(x0, y0)
    page.mouse.down()
    page.mouse.move(x0 + box["width"] * 0.15, y0 + box["height"] * 0.02, steps=4)
    page.mouse.move(x0 + box["width"] * 0.3, y0 + box["height"] * 0.03, steps=4)
    page.mouse.up()


def test_undo_during_the_wait_names_the_step_it_undid(page, ui, tmp_path):
    path = tmp_path / "formulaire.pdf"
    _pdf(path)
    side = page.locator("#side")
    texte = page.locator('[role=toolbar][aria-label="Types de champ"]').get_by_role(
        "button", name="Texte", exact=True)
    page.evaluate("p => { window.__opened = Editor._openPath(p); }", str(path))
    ui.wait_open(page, "formulaire.pdf", 1)

    # precondition: « Préparer » shows the two fields, then back to « Remplir »
    ui.open_task(page, "Formulaire")
    _settle(page)
    side.get_by_role("button", name="Préparer", exact=True).click()
    expect(page.locator(".e29-field")).to_have_count(2)
    side.get_by_role("button", name="Remplir", exact=True).click()

    # a rotation made with the task Formulaire not shown, every read answered
    before = page.evaluate("Editor.state.doc.revision")
    ui.command(page, "Tourner à droite").click()
    page.wait_for_function("(r) => Editor.state.doc.revision !== r", arg=before)
    _settle(page)
    assert page.evaluate("Editor.state.doc.pages[0].rotation") == 90
    assert page.evaluate(COUNT) == 2

    # the read of « Préparer » shown is held; the user draws a field, then presses « Annuler »
    page.evaluate(HOLD)
    ui.open_task(page, "Formulaire")
    side.get_by_role("button", name="Préparer", exact=True).click()
    expect(texte).to_be_visible()
    expect(texte).to_be_enabled()
    texte.click()
    _draw(page, 0.6)
    page.wait_for_timeout(300)
    seen = len(page.evaluate(MESSAGES))
    page.locator("#btn-undo").click()
    page.wait_for_timeout(500)
    page.evaluate("() => window.__release()")
    _settle(page)
    page.wait_for_timeout(500)
    _settle(page)

    rotation = page.evaluate("Editor.state.doc.pages[0].rotation")
    fields = page.evaluate(COUNT)
    redo = page.evaluate("Editor.state.doc.redo_label") or ""
    told = [m for m in page.evaluate(MESSAGES)[seen:] if m.startswith("Opération annulée")]
    page.locator("#messages").screenshot(path=ART + "annuler_pendant_attente.png")

    # what was undone is the step « Rétablir » now offers; the message must name that step
    undone = redo[:1].lower() + redo[1:]
    assert all(undone and undone in m for m in told), (
        f"« Annuler » pressed while the field waited said {told}, but the step it undid is "
        f"« {redo} » (page rotation {rotation}, {fields} fields in the engine)")
