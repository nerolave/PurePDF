"""Defect (t5 ergonomics, step 53): after a stale refusal, « Pages choisies » kept by the fix of
B12 stamps other pages than the ones the human chose, under the same label.

The human chooses pages 2 and 4 in the thumbnails, opens « Numéros et tampons », checks
« Pages choisies (2, 4) ». Behind the page the first page is deleted (a stale view). « Valider »
is refused with « Le document a changé entre-temps : les pages sont à jour, recommencez. »;
reset({ keep: true }) keeps « Pages choisies », but the selection is kept by index (setDoc in
core.js), so it now designates the old pages 3 and 5 while the label still reads
« Pages choisies (2, 4) ». The second « Valider », the gesture the message asks for, stamps
« Feuille 3 » and « Feuille 5 », never chosen, and leaves « Feuille 2 » and « Feuille 4 ».

Distinct from B12 (scope widened to « Tout le document »): here the scope keeps its kind and its
label, and moves to other pages.

Expected: the second pose stamps only pages the human chose (« Feuille 2 », « Feuille 4 »), or
the window asks the pages again; never other pages under an unchanged label.

Rule of the arbiter (turn 6): the window asks the pages again. After the refusal no scope is
checked, « Le document a changé : choisissez de nouveau les pages. » stands under the field and
the second « Valider » poses nothing; a range typed then on the document of now stamps exactly
the sheets chosen.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures import e02_pdfs as f
from fixtures import e53_pdfs as g

STALE = "Le document a changé entre-temps\u00a0: les pages sont à jour, recommencez."
AGAIN = "Le document a changé\u00a0: choisissez de nouveau les pages."


def _delete_first_behind(page) -> int:
    return page.evaluate("""async () => {
      const t = new URLSearchParams(location.hash.slice(1)).get('token');
      const r = await fetch('/api/pages/delete', {method: 'POST',
        headers: {'X-Editor-Token': t, 'Content-Type': 'application/json'},
        body: JSON.stringify({pages: [0]})});
      return r.status; }""")


def test_pages_chosen_kept_after_a_stale_refusal_are_the_pages_chosen(page, ui, tmp_path):
    f.open_doc(page, g.long_pdf(5), name="cinq.pdf")
    f.thumb(page, 2).click()
    f.thumb(page, 4).click(modifiers=["Control"])
    page.wait_for_function("Editor.state.selection.length === 2")
    ui.open_task(page, "Ajouter")
    ui.command(page, "Numéros et tampons").click()
    dialog = page.locator("#tampons-dialog")
    expect(dialog).to_be_visible()
    dialog.get_by_label("Contenu").select_option(label="Copie")
    dialog.get_by_label("Pages choisies (2, 4)").check()
    assert _delete_first_behind(page) == 200
    dialog.get_by_role("button", name="Valider", exact=True).click()
    expect(dialog.locator("#tampons-error")).to_have_text(STALE)
    page.wait_for_function("() => Editor.state.doc.page_count === 4")
    page.wait_for_timeout(500)
    # no scope is left checked: a page number of the old document designates nothing sure
    checked = page.evaluate(
        "() => [...document.querySelectorAll('#tampons-dialog .scope input[type=radio]')].filter(r => r.checked).length")
    print("checked", checked, "selection", page.evaluate("Editor.state.selection"))
    assert checked == 0, checked
    again = dialog.locator(".scope .error")
    expect(again).to_have_text(AGAIN)
    revision = page.evaluate("() => Editor.state.doc.revision")
    # the second « Valider », the gesture the first message asks for, poses nothing
    dialog.get_by_role("button", name="Valider", exact=True).click()
    page.wait_for_timeout(800)
    expect(dialog).to_be_visible()
    expect(again).to_have_text(AGAIN)
    assert page.evaluate("() => Editor.state.doc.revision") == revision
    # the pages chosen again on the document of now: « Feuille 2 » and « Feuille 4 » are pages 1, 3
    dialog.get_by_label("Plage de pages").fill("1, 3")
    expect(again).to_be_hidden()
    dialog.get_by_role("button", name="Valider", exact=True).click()
    expect(dialog).to_be_hidden()
    out = tmp_path / "tampon.pdf"
    f.save_as(page, out)
    page.wait_for_function("(p) => Editor.state.doc && Editor.state.doc.path === p && !Editor.state.doc.modified",
                           arg=str(out))
    with pymupdf.open(str(out)) as doc:
        sheets = [[ln for ln in doc[k].get_text().split("\n") if ln.startswith("Feuille")][0]
                  for k in range(doc.page_count) if "Copie" in doc[k].get_text()]
    print("stamped sheets", sheets)
    assert sheets == ["Feuille 2", "Feuille 4"], sheets
