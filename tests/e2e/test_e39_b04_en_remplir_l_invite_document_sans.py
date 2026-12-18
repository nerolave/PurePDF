"""Step 39, tour 2: in « Remplir », the invite of a document without field is computed on the
reply of a former revision while the fields of the current one are being read.

Since commit ff6026e (B01) the panel Formulaire keeps the reply of the former revision when a
revision comes while it is not shown (``sync`` of ``app/static/formprep.js``); ``renderLead``
shows the invite « Ce document n'a aucun champ de formulaire. » from ``prep.fields`` of that
former revision until the read of the current one answers.

Expected (recipe, point 4): no invite « sans champ » until the read of the current revision
answers, then the invite of the current revision. The read is held by the test.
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
INVITE = "Ce document n'a aucun champ de formulaire."


def _pdf(path) -> None:
    doc = pymupdf.open()
    p = doc.new_page(width=595, height=842)
    p.insert_text((72, 100), "Sans champ", fontsize=14)
    doc.save(str(path))
    doc.close()


def test_remplir_shows_no_invite_from_a_former_revision(page, ui, tmp_path):
    path = tmp_path / "sans_champ.pdf"
    _pdf(path)
    page.evaluate("p => { window.__opened = Editor._openPath(p); }", str(path))
    ui.wait_open(page, "sans_champ.pdf", 1)
    # the invite of formprep.js (formulaire.js shows a note of the same start of its own)
    invite = page.locator("#side div.e29-note").filter(has_text=INVITE + " Choisissez")

    # precondition: « Remplir » shows the invite for this revision
    ui.open_task(page, "Formulaire")
    page.wait_for_function("() => Editor.callsAnswered().then(() => true)")
    expect(invite).to_be_visible()

    page.evaluate(HOLD)
    # a gesture made with the task Formulaire not shown (a new revision)
    before = page.evaluate("Editor.state.doc.revision")
    ui.command(page, "Tourner à droite").click()
    page.wait_for_function("(r) => Editor.state.doc.revision !== r", arg=before)
    page.wait_for_timeout(300)
    ui.open_task(page, "Formulaire")
    expect(page.locator("#app-frame")).to_have_attribute("data-formulaire", "remplir")
    page.wait_for_timeout(300)
    early = invite.is_visible()
    page.evaluate("() => window.__release()")
    expect(invite).to_be_visible()
    assert early is False, (
        "while the fields of the current revision were read, « Remplir » showed the invite "
        "computed on the reply of the former revision")
