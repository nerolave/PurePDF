"""Step 39, B11 extended to the mouse: in « Préparer », a field dragged (or resized by a handle)
from the place drawn during the read that follows « Annuler » does not put back the move undone.

Same flaw as the arrow of test_e39_b11_une_fleche_pressee_juste_apres_annuler.py: the press
computes the drag from the fields of the revision before « Annuler » (the read of the revision
undone is under way, held here), the read answers while the mouse is down, and the release wrote
the rectangle with the token of the reply read since: the engine accepted it and the field went
back to the place « Annuler » had taken it from, plus the drag.

Expected: the release leaves with the token of the reply the drag started from; the engine
refuses it (stale_document), the user is told to redo the gesture and the field stays where
« Annuler » put it.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

# holds every reply of GET /api/formprep/fields until __release(), and logs the reads and writes
HOLD = """() => {
  const fetch0 = window.fetch;
  window.__log = [];
  window.__hold = new Promise((r) => { window.__release = r; });
  window.fetch = function (input, init) {
    const url = String((input && input.url) || input);
    if (/\\/api\\/formprep\\/rect/.test(url)) {
      window.__log.push(["rect sent", performance.now(), JSON.parse(init.body).doc_token]);
    }
    const reply = fetch0.apply(this, arguments);
    if (!/\\/api\\/formprep\\/fields(\\?|$)/.test(url)) return reply;
    return reply.then((r) => window.__hold.then(() => {
      r.clone().json().then((j) => window.__log.push(["fields answered", performance.now(), j.doc_token]));
      return r;
    }));
  };
}"""

X0 = "Editor.api('/api/formprep/fields', {quiet: true}).then(r => r.fields.find(f => f.name === 'Nom').rect[0])"
STALE = "Le document a changé entre-temps\u00a0: recommencez."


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


@pytest.mark.parametrize("grip", ["field", "handle"])
def test_a_drag_started_during_the_read_after_annuler_does_not_put_back_the_move_undone(page, ui, tmp_path, grip):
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
    page.locator(".e29-field").first.click()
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
    assert page.evaluate("Editor.state.doc.redo_label") == "Déplacer le champ Nom"

    # the press, during the read: on the field, or on its handle of the right side, both still
    # drawn at the place of the move undone
    chosen = page.locator(".e29-field.e29-sel")
    expect(chosen).to_have_count(1)
    target = chosen if grip == "field" else chosen.locator('.e29-h[data-h="e"]')
    # the layer may be drawn again between the count and the read of the place, which then comes
    # back empty (net of step 46, 2026-11-27): the place is read again until the frame gives one
    box = None
    for _ in range(50):
        box = target.bounding_box()
        if box:
            break
        page.wait_for_timeout(100)
    if not box:
        raise RuntimeError("precondition: the chosen field never gave its place")
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    for i in range(1, 5):
        page.mouse.move(x + 5 * i, y)
    # the read answers while the mouse is down, then the release writes
    page.evaluate("() => window.__release()")
    page.wait_for_function("() => window.__log.some((e) => e[0] === 'fields answered')")
    page.wait_for_timeout(200)
    page.mouse.up()
    page.wait_for_function("() => window.__log.some((e) => e[0] === 'rect sent')")
    _settle(page)
    page.wait_for_timeout(300)
    _settle(page)
    log = page.evaluate("window.__log")
    final = page.evaluate(X0)
    messages = page.evaluate(
        "Array.from(document.querySelectorAll('#messages > .message')).map(m => m.textContent.trim())")

    # precondition: the read of the revision after « Annuler » answered before the release wrote
    answered = [e for e in log if e[0] == "fields answered"]
    sent = [e for e in log if e[0] == "rect sent"]
    assert answered and sent, log
    assert answered[0][1] < sent[0][1], log

    assert abs(final - start) < 0.5, (
        f"« Annuler » took the field « Nom » back to x={start}, then a drag by its {grip} started during "
        f"the read left it at x={final} (the move undone was at x={moved}); log: {log}; messages: {messages[-2:]}")
    assert any(STALE in m for m in messages), messages
