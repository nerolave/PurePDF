"""Defect (t4 ergonomics, step 53): a stamp refused on a stale view puts the scope back to
« Tout le document ».

The window « Numéros et tampons » is opened with « Page courante » chosen; the document changes
on the engine before « Valider » (here a page turned behind the page, as a stale view). The pose
is refused with « Le document a changé entre-temps : les pages sont à jour, recommencez. », but
the window then checks « Tout le document » again (field.reset() after Editor.refresh()): a
second « Valider », the gesture the message asks for, stamps every page of the document instead
of the current page the human chose.

Expected: after the refusal the scope chosen by the human stays chosen (or nothing is chosen and
« Valider » asks again); never a wider scope than the one asked, checked behind his back.
Rule of turn 6 (B16): nothing is chosen and « Valider » asks again.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures import e02_pdfs as f
from fixtures import e53_pdfs as g

# a change made on the engine behind the page: the view shown becomes stale
TURN_BEHIND = """async () => { const t = new URLSearchParams(location.hash.slice(1)).get('token');
  const r = await fetch('/api/pages/rotate', {method: 'POST',
    headers: {'X-Editor-Token': t, 'Content-Type': 'application/json'},
    body: JSON.stringify({pages: [4], delta: 90})}); return r.status; }"""
CHECKED = "() => document.querySelector('#tampons-dialog .scope input[type=radio]:checked').value"
CHECKED_COUNT = "() => document.querySelectorAll('#tampons-dialog .scope input[type=radio]:checked').length"
AGAIN = "Le document a changé\u00a0: choisissez de nouveau les pages."


def test_a_stale_refusal_asks_the_current_page_again_never_the_whole_document(page, ui, tmp_path):
    f.open_doc(page, g.long_pdf(5), name="cinq.pdf")
    ui.open_task(page, "Ajouter")
    ui.command(page, "Numéros et tampons").click()
    dialog = page.locator("#tampons-dialog")
    expect(dialog).to_be_visible()
    dialog.get_by_label("Contenu").select_option(label="Copie")
    dialog.get_by_label("Page courante (1)").check()
    # precondition: the scope chosen is the current page, read before the stale gesture
    assert page.evaluate(CHECKED) == "current"
    assert page.evaluate(TURN_BEHIND) == 200
    dialog.get_by_role("button", name="Valider", exact=True).click()
    expect(dialog.locator("#tampons-error")).to_have_text(
        "Le document a changé entre-temps\u00a0: les pages sont à jour, recommencez.")
    page.wait_for_function("() => Editor.state.doc.pages[4].rotation === 90")
    page.wait_for_timeout(500)
    # the defect was « Tout le document » checked again; the rule now: nothing is checked, the
    # choice is asked again, and a second « Valider » without a choice poses nothing
    assert page.evaluate(CHECKED_COUNT) == 0, page.evaluate(CHECKED_COUNT)
    expect(dialog.locator(".scope .error")).to_have_text(AGAIN)
    revision = page.evaluate("() => Editor.state.doc.revision")
    dialog.get_by_role("button", name="Valider", exact=True).click()
    page.wait_for_timeout(800)
    expect(dialog).to_be_visible()
    assert page.evaluate("() => Editor.state.doc.revision") == revision
    # the choice made again goes exactly to the page chosen
    dialog.get_by_label("Page courante (1)").check()
    expect(dialog.locator(".scope .error")).to_be_hidden()
    dialog.get_by_role("button", name="Valider", exact=True).click()
    expect(dialog).to_be_hidden()
    out = tmp_path / "tampon.pdf"
    f.save_as(page, out)
    page.wait_for_function("(p) => Editor.state.doc && Editor.state.doc.path === p && !Editor.state.doc.modified",
                           arg=str(out))
    with pymupdf.open(str(out)) as doc:
        assert ["Copie" in doc[k].get_text() for k in range(doc.page_count)] == [True, False, False, False, False]
