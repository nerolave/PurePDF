"""Step 39, closing security pass (tour 6): in « Préparer », an arrow pressed just after
« Annuler » undid a move still puts back the move undone when the read of the fields of the
revision undone answers before the nudge is written (700 ms after the last arrow), which is the
ordinary case: one ``GET /api/formprep/fields`` of a small document answers in a few tens of ms.

B09 (closed) holds that read 1 200 ms, longer than the quiet time of the arrows: the nudge then
leaves with the token of the revision before « Annuler » and the engine refuses it. Here the read
is held only 200 ms, as a read that answers while the user is still pressing. The nudge was
computed from the place the page drew during the read (the place the move undone had taken the
field to, revision before « Annuler »); ``flushNudge`` of ``app/static/formprep.js`` writes it
700 ms later as an absolute rectangle (route ``rect``) with the token of the reply read since
(revision after « Annuler »), and the engine accepts it: the field goes back where « Annuler »
had taken it from, the undo is cancelled without a word.

Expected (property 5 of the pass, recipe « Rien de ce que l'humain voit ne change », B09): no
gesture of « Préparer » computed on another revision is written into the current one; the nudge
either moves the field from the place « Annuler » gave back, or is refused with a message.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

ART = "tmp/boucle/editeur-pdf-39/t6-securite/"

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


def test_an_arrow_after_annuler_with_a_quick_read_does_not_put_back_the_move_undone(page, ui, tmp_path):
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

    # « Annuler » (Ctrl+Z): the field is back in the engine; the read of its fields is held 200 ms
    page.evaluate(HOLD)
    rev = page.evaluate("Editor.state.doc.revision")
    page.keyboard.press("Control+z")
    page.wait_for_function("(r) => Editor.state.doc.revision !== r", arg=rev)
    # precondition: what « Annuler » undid is the move (offered back by « Rétablir »)
    assert page.evaluate("Editor.state.doc.redo_label") == "Déplacer le champ Nom"
    # one arrow, 1 point right, while the read is under way; the read answers 200 ms later
    expect(page.locator(".e29-field.e29-sel")).to_have_count(1)
    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(200)
    page.evaluate("() => window.__release()")
    page.wait_for_timeout(1500)
    _settle(page)
    page.wait_for_timeout(300)
    _settle(page)
    page.locator("#page-image").screenshot(path=ART + "fleche_apres_annuler_lecture_rapide.png")
    log = page.evaluate("window.__log")
    final = page.evaluate(X0)
    messages = page.evaluate(
        "Array.from(document.querySelectorAll('#messages > .message')).map(m => m.textContent.trim())")
    print("\nlog:", log, "\nstart", start, "moved", moved, "final", final, "\nmessages", messages[-3:])

    # precondition, read apart: the read of the revision after « Annuler » answered before the
    # nudge left (the ordinary order in use)
    answered = [e for e in log if e[0] == "fields answered"]
    sent = [e for e in log if e[0] == "rect sent"]
    assert answered and sent, log
    assert answered[0][1] < sent[0][1], log

    assert final < start + 10, (
        f"« Annuler » took the field « Nom » back to x={start}, then one arrow (1 point) pressed during "
        f"a read of 200 ms put it at x={final} (the move undone was at x={moved}); "
        f"messages: {messages[-2:]}")
