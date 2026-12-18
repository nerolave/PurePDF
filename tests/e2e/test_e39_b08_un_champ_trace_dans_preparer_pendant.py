"""Step 39, closing ergonomics pass (tour 4): a field drawn in « Préparer » just after the task
Formulaire is shown again, after a gesture made while it was not shown, is lost without a word.

Since step 39 (``sync`` of ``app/static/formprep.js``) a revision that comes while the task
Formulaire is not shown keeps of the former reply only what describes the document
(``editable``, ``reason``, ``xfa``), marked ``stale``, and asks the fields of the current revision
only once « Préparer » is shown. During that read the bar of types is offered (the document is
editable), a type can be pressed and a rectangle drawn on the page; but ``send`` returns null for
a ``stale`` reply (« no gesture is aimed at a former revision »), without any message, and the
type is let go: the field the user drew never comes, and nothing tells him. At commit 1dab332
the fields were read at the revision itself, so « Préparer » shown afterwards held the current
fields and the same gesture created the field.

Expected (recipe, « Rien de ce que l'humain voit ne change », points 4 and 6: shown, the panel
shows the state of the current revision): during the read, either no type is offered, or the
field drawn is created (or the user is told why not). The read is held by the test so that the
window can be seen; in use it lasts one ``GET /api/formprep/fields`` of the document open.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

ART = "tmp/boucle/editeur-pdf-39/t4-ergonomie/"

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


def test_a_field_drawn_while_preparer_reads_is_not_lost(page, ui, tmp_path):
    path = tmp_path / "formulaire.pdf"
    _pdf(path)
    side = page.locator("#side")
    texte = page.locator('[role=toolbar][aria-label="Types de champ"]').get_by_role(
        "button", name="Texte", exact=True)
    page.evaluate("p => { window.__opened = Editor._openPath(p); }", str(path))
    ui.wait_open(page, "formulaire.pdf", 1)

    # precondition: « Préparer » shows the two fields of the document, then back to « Remplir »
    ui.open_task(page, "Formulaire")
    _settle(page)
    side.get_by_role("button", name="Préparer", exact=True).click()
    expect(page.locator(".e29-field")).to_have_count(2)
    side.get_by_role("button", name="Remplir", exact=True).click()

    # a gesture made with the task Formulaire not shown: a new revision, every read answered
    before = page.evaluate("Editor.state.doc.revision")
    ui.command(page, "Tourner à droite").click()
    page.wait_for_function("(r) => Editor.state.doc.revision !== r", arg=before)
    _settle(page)
    assert page.evaluate(COUNT) == 2

    # the read of « Préparer » shown is held; the user presses Texte and draws a rectangle
    page.evaluate(HOLD)
    ui.open_task(page, "Formulaire")
    side.get_by_role("button", name="Préparer", exact=True).click()
    expect(page.locator("#app-frame")).to_have_attribute("data-formulaire", "preparer")
    page.wait_for_timeout(300)
    offered = texte.is_visible() and texte.is_enabled()
    messages_before = page.locator(".message").count()
    if offered:
        texte.click()
        _draw(page, 0.6)
        page.wait_for_timeout(500)
        page.locator("#panel-form").screenshot(path=ART + "preparer_champ_dessine_pendant_lecture.png")
    page.evaluate("() => window.__release()")
    _settle(page)
    page.wait_for_timeout(300)
    _settle(page)
    after = page.evaluate(COUNT)
    told = page.locator(".message").count() > messages_before

    # control: once the read has answered, the same drawing creates a field
    expect(texte).to_be_visible()
    texte.click()
    _draw(page, 0.75)
    _settle(page)
    page.wait_for_timeout(300)
    _settle(page)
    control = page.evaluate(COUNT)
    assert control == after + 1, f"control: a field drawn after the read gave {after} -> {control} fields"

    assert not offered or after == 3 or told, (
        "during the read of the fields, « Préparer » offered its type Texte; the rectangle drawn "
        f"with it created nothing (the engine still has {after} fields) and no message told why")
