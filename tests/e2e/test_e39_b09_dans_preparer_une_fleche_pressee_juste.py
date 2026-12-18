"""Step 39, closing ergonomics pass (tour 5): in « Préparer », an arrow pressed just after
« Annuler » undid a move, while the fields of the revision undone are read, moves the field from
the place the undo had just taken it from: the undo is silently cancelled.

« Préparer » shown, « Annuler » gives a new revision; the fields of that revision are read, and
until the read answers the page still draws the fields of the revision before (the moved place).
Since 3df06a2 (B08) a gesture asked during that read waits for it (``readCurrent`` in ``send`` of
``app/static/formprep.js``), then leaves with the token of the new revision: the nudge, computed
from the place drawn (the place the move had taken the field to), is written as an absolute
rectangle, and the field goes back near where « Annuler » had taken it from. At commit 1dab332
the same nudge left at once with the token of the read revision and was refused (« Le document a
changé entre-temps : refaites ce geste. »): the undo held, the field stayed where it had come
back to.

Expected (recipe, « Rien de ce que l'humain voit ne change »; the comment of ``readCurrent``: « A
gesture is never aimed at a former revision »): the nudge either moves the field from the place
« Annuler » gave back, or is refused with a message; never does it put back the move undone. The
read is held by the test so that the window can be seen; in use it lasts one
``GET /api/formprep/fields`` of the document open.
"""

from __future__ import annotations

import pymupdf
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

X0 = "Editor.api('/api/formprep/fields', {quiet: true}).then(r => r.fields.find(f => f.name === 'Nom').rect[0])"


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


def test_an_arrow_after_annuler_does_not_put_back_the_move_undone(page, ui, tmp_path):
    path = tmp_path / "formulaire.pdf"
    _pdf(path)
    side = page.locator("#side")
    page.evaluate("p => { window.__opened = Editor._openPath(p); }", str(path))
    ui.wait_open(page, "formulaire.pdf", 1)
    ui.open_task(page, "Formulaire")
    _settle(page)
    side.get_by_role("button", name="Préparer", exact=True).click()
    expect(page.locator(".e29-field")).to_have_count(2)
    start = page.evaluate(X0)
    assert abs(start - 72) < 0.5

    # the field « Nom » is chosen and moved 30 points right by Maj+flèche, written
    nom = page.locator(".e29-field").first
    nom.click()
    expect(page.locator(".e29-field.e29-sel")).to_have_count(1)
    for _ in range(3):
        page.keyboard.press("Shift+ArrowRight")
    moved = start
    for _ in range(40):
        page.wait_for_timeout(100)
        moved = page.evaluate(X0)
        if moved > start + 20:
            break
    _settle(page)
    moved = page.evaluate(X0)
    assert abs(moved - start - 30) < 0.5

    # « Annuler » (Ctrl+Z): the field is back in the engine; the read of its fields is held
    page.evaluate(HOLD)
    rev = page.evaluate("Editor.state.doc.revision")
    page.keyboard.press("Control+z")
    page.wait_for_function("(r) => Editor.state.doc.revision !== r", arg=rev)
    # precondition: what « Annuler » undid is the move (offered back by « Rétablir »)
    assert page.evaluate("Editor.state.doc.redo_label") == "Déplacer le champ Nom"
    # one arrow, 1 point right, while the read is held; the nudge is written after 700 ms
    expect(page.locator(".e29-field.e29-sel")).to_have_count(1)
    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(1200)
    page.evaluate("() => window.__release()")
    _settle(page)
    page.wait_for_timeout(500)
    _settle(page)
    page.locator("#page-image").screenshot(path=ART + "fleche_apres_annuler.png")
    final = page.evaluate(X0)
    messages = page.evaluate(
        "Array.from(document.querySelectorAll('#messages > .message')).map(m => m.textContent.trim())")

    assert final < start + 10, (
        f"« Annuler » took the field « Nom » back to x={start}, then one arrow (1 point) pressed during "
        f"the read put it at x={final} (the move undone was at x={moved}); messages: {messages[-2:]}")
