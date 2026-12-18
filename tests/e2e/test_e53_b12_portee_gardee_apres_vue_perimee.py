"""B12 and B16 (step 53): a stamp refused on a stale view never widens nor moves the pages chosen.

The window « Numéros et tampons » refuses the pose when the document changed on the engine
behind the page (stale_revision). It read the document again and then checked « Tout le
document » (field.reset()), so the second « Valider » the message asks for stamped every page
(B12). Keeping the scope by its page numbers moved it to other sheets (B16). The rule now:
« Tout le document » checked stays checked; any other scope is unchecked, the range keeps its
text, « Le document a changé : choisissez de nouveau les pages. » stands under the field and a
« Valider » without a choice poses nothing. Each test then chooses again and reads with PyMuPDF
which pages carry the stamp « Copie ».
(The case « Page courante » is test_e53_tampons_vue_perimee_portee_remise.py, by the validator.)
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures import e02_pdfs as f
from fixtures import e53_pdfs as g

CHECKED = "() => document.querySelector('#tampons-dialog .scope input[type=radio]:checked').value"
CHECKED_COUNT = "() => document.querySelectorAll('#tampons-dialog .scope input[type=radio]:checked').length"
STALE = "Le document a changé entre-temps\u00a0: les pages sont à jour, recommencez."
AGAIN = "Le document a changé\u00a0: choisissez de nouveau les pages."


def _behind(page, path: str, body: str) -> None:
    """A change made on the engine behind the page: the view shown becomes stale."""
    status = page.evaluate("""async ([path, body]) => {
      const t = new URLSearchParams(location.hash.slice(1)).get('token');
      const r = await fetch(path, {method: 'POST',
        headers: {'X-Editor-Token': t, 'Content-Type': 'application/json'}, body});
      return r.status; }""", [path, body])
    assert status == 200, status


def _open_tool(page, ui):
    ui.open_task(page, "Ajouter")
    ui.command(page, "Numéros et tampons").click()
    dialog = page.locator("#tampons-dialog")
    expect(dialog).to_be_visible()
    dialog.get_by_label("Contenu").select_option(label="Copie")
    return dialog


def _refused(dialog):
    dialog.get_by_role("button", name="Valider", exact=True).click()
    expect(dialog.locator("#tampons-error")).to_have_text(STALE)


def _asked_again(page, dialog) -> None:
    """No scope left checked, the message asks the pages again, and « Valider » poses nothing."""
    assert page.evaluate(CHECKED_COUNT) == 0, page.evaluate(CHECKED_COUNT)
    again = dialog.locator(".scope .error")
    expect(again).to_have_text(AGAIN)
    revision = page.evaluate("() => Editor.state.doc.revision")
    dialog.get_by_role("button", name="Valider", exact=True).click()
    page.wait_for_timeout(800)
    expect(dialog).to_be_visible()
    expect(again).to_have_text(AGAIN)
    assert page.evaluate("() => Editor.state.doc.revision") == revision


def _pose_again(page, dialog, tmp_path) -> list[bool]:
    dialog.get_by_role("button", name="Valider", exact=True).click()
    expect(dialog).to_be_hidden()
    out = tmp_path / "tampon.pdf"
    f.save_as(page, out)
    page.wait_for_function("(p) => Editor.state.doc && Editor.state.doc.path === p && !Editor.state.doc.modified",
                           arg=str(out))
    with pymupdf.open(str(out)) as doc:
        return ["Copie" in doc[k].get_text() for k in range(doc.page_count)]


def test_a_stale_refusal_keeps_the_range_and_its_text(page, ui, tmp_path):
    f.open_doc(page, g.long_pdf(5), name="cinq.pdf")
    dialog = _open_tool(page, ui)
    dialog.get_by_label("Plage de pages").fill("2-3")
    assert page.evaluate(CHECKED) == "range"
    # A change made before « Valider » is refused by the reading of the range itself (its own
    # message under the field, no reset). The change here comes between that reading and the
    # pose, so that the pose is the one refused, the path of B12.
    token = page.evaluate("() => new URLSearchParams(location.hash.slice(1)).get('token')")
    origin = page.evaluate("() => location.origin")
    turned = []
    # the preview reads the range too: let it pass before the route is set
    page.wait_for_timeout(1000)

    def range_then_turn(route):
        reply = route.fetch()
        if not turned and route.request.method == "POST" and '"2-3"' in (route.request.post_data or ""):
            r = page.request.post(origin + "/api/pages/rotate", headers={"X-Editor-Token": token},
                                  data={"pages": [4], "delta": 90})
            turned.append(r.status)
        route.fulfill(response=reply)

    page.route("**/api/pages/range", range_then_turn)
    _refused(dialog)
    page.unroute("**/api/pages/range")
    assert turned == [200], turned
    page.wait_for_function("() => Editor.state.doc.pages[4].rotation === 90")
    page.wait_for_timeout(500)
    _asked_again(page, dialog)
    expect(dialog.get_by_label("Plage de pages")).to_have_value("2-3")
    dialog.get_by_label("Plage", exact=True).check()
    assert _pose_again(page, dialog, tmp_path) == [False, True, True, False, False]


def test_a_stale_refusal_asks_the_pages_chosen_again(page, ui, tmp_path):
    f.open_doc(page, g.long_pdf(5), name="cinq.pdf")
    f.thumb(page, 4).click()
    f.thumb(page, 2).click(modifiers=["Control"])
    page.wait_for_function("Editor.state.selection.length === 2")
    dialog = _open_tool(page, ui)
    dialog.get_by_label("Pages choisies (2, 4)").check()
    _behind(page, "/api/pages/rotate", '{"pages": [4], "delta": 90}')
    _refused(dialog)
    page.wait_for_function("() => Editor.state.doc.pages[4].rotation === 90")
    page.wait_for_timeout(500)
    _asked_again(page, dialog)
    dialog.get_by_label("Pages choisies (2, 4)").check()
    assert _pose_again(page, dialog, tmp_path) == [False, True, False, True, False]


def test_pages_chosen_gone_are_asked_again_never_the_whole_document(page, ui, tmp_path):
    f.open_doc(page, g.long_pdf(5), name="cinq.pdf")
    f.thumb(page, 4).click()
    f.thumb(page, 5).click(modifiers=["Control"])
    page.wait_for_function("Editor.state.selection.length === 2")
    dialog = _open_tool(page, ui)
    dialog.get_by_label("Pages choisies (4-5)").check()
    # the two pages chosen are deleted behind the page: no selection of them is left
    _behind(page, "/api/pages/delete", '{"pages": [3, 4]}')
    _refused(dialog)
    page.wait_for_function("() => Editor.state.doc.page_count === 3")
    expect(dialog.get_by_label("Page courante (3)")).to_be_visible()
    page.wait_for_timeout(500)
    expect(dialog.locator(".scope-selection")).to_be_hidden()
    _asked_again(page, dialog)
    dialog.get_by_label("Page courante (3)").check()
    assert _pose_again(page, dialog, tmp_path) == [False, False, True]
