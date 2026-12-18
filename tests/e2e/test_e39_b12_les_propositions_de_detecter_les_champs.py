"""Step 39, B12: the proposals of « Détecter les champs » do not outlive a renumbering of the pages.

A proposal is kept under the rank of its page. A page deleted or moved by the thumbnails while
« Préparer » shows the proposals left them drawn on the page that took the rank: the nine
proposals of the flat form in dashes over the scanned page, the panel still saying
« Page 1 : 9 propositions », a click (or « Tout créer ») creating the fields on the wrong page.
« Annuler » of such an operation did the same.

Expected: the detection is let go when the pages are renumbered (deleted, moved, or such a step
undone): no proposal on the page, the region « Champs détectés » hidden, « Détecter les champs »
not pressed, « Préparer » still on. The proposals survive « Annuler » when no page was renumbered
(tests/e2e/test_e30_b08_propositions_recouvertes.py).
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures import e02_pdfs as f2
from fixtures import e30_pdfs

MODE = '[role=group][aria-label="Partie du formulaire"]'
FOUND = '[role=region][aria-label="Champs détectés"]'
PROPOSAL = "#formprep-layer .e30-prop"


def _settle(page) -> None:
    page.wait_for_function("() => Editor.callsAnswered().then(() => true)")


def _detect_button(page):
    return page.get_by_role("toolbar", name="Outils de préparation").get_by_role(
        "button", name="Détecter les champs", exact=True)


def _prepare(page, ui, data: bytes, pages: int) -> None:
    ui.open_bytes(page, "mixte.pdf", data)
    ui.wait_open(page, "mixte.pdf", pages)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    # the thumbnails are on the tab « Pages » of the navigation pane (step 38)
    tab = page.get_by_role("tablist", name="Volet de navigation").get_by_role("tab", name="Pages", exact=True)
    tab.click()
    expect(tab).to_have_attribute("aria-selected", "true")
    expect(page.locator(".thumb")).to_have_count(pages)


def _detect(page, said: str) -> None:
    _detect_button(page).click()
    expect(page.locator(FOUND)).to_contain_text(said)
    expect(page.locator(PROPOSAL)).to_have_count(9)
    expect(_detect_button(page)).to_have_attribute("aria-pressed", "true")


def _delete_by_thumbnail(page, n: int) -> None:
    f2.thumb(page, n).click(button="right")
    menu = page.get_by_role("menu", name="Pages")
    expect(menu).to_be_visible()
    with page.expect_response("**/api/pages/delete"):
        menu.get_by_role("menuitem", name="Supprimer", exact=True).click()
    f2.wait_message(page, "success", "1 page supprimée")
    _settle(page)


def _no_detection_left(page, what: str) -> None:
    # « Préparer » is still on: the proposals did not leave with the mode
    assert page.evaluate("document.getElementById('app-frame').dataset.formulaire") == "preparer"
    shown = page.evaluate("Editor.state.page")
    expect(page.locator(PROPOSAL), f"{what}: proposals still drawn on page {shown + 1}").to_have_count(0)
    expect(page.locator(FOUND)).to_be_hidden()
    expect(_detect_button(page)).to_have_attribute("aria-pressed", "false")


def test_the_proposals_leave_when_their_page_is_deleted(page, ui):
    _prepare(page, ui, e30_pdfs.mixed_pages(), 3)
    _detect(page, "Page 1 : 9 propositions")
    _delete_by_thumbnail(page, 1)
    # the scanned page took the rank of the flat form
    assert page.evaluate("Editor.state.doc.pages.length") == 2
    assert page.evaluate("Editor.state.page") == 0
    _no_detection_left(page, "page 1 deleted")


def test_the_proposals_leave_when_their_page_is_moved(page, ui):
    _prepare(page, ui, e30_pdfs.mixed_pages(), 3)
    _detect(page, "Page 1 : 9 propositions")
    page.wait_for_function("""Array.from(document.querySelectorAll('.thumb img'))
                              .every(i => i.complete && i.naturalHeight > 0)""")
    # page 1 dragged after page 2 (dropped on the top of thumbnail 3)
    src = f2.thumb(page, 1).locator("img").bounding_box()
    dst = f2.thumb(page, 3).bounding_box()
    start = (src["x"] + src["width"] / 2, src["y"] + src["height"] / 2)
    end = (dst["x"] + dst["width"] / 2, dst["y"] + dst["height"] * 0.1)
    page.mouse.move(*start)
    page.mouse.down()
    with page.expect_response("**/api/pages/move") as response:
        for i in range(1, 9):
            page.mouse.move(start[0] + (end[0] - start[0]) * i / 8, start[1] + (end[1] - start[1]) * i / 8)
        page.mouse.up()
    assert response.value.json()["moved"] is True
    f2.wait_message(page, "success", "1 page déplacée")
    _settle(page)
    # the scanned page is shown at rank 1, where the proposals of the flat form were kept
    f2.thumb(page, 1).click()
    page.wait_for_function("() => Editor.state.page === 0")
    _settle(page)
    _no_detection_left(page, "page 1 moved after page 2")


def test_the_proposals_leave_when_a_page_operation_is_undone(page, ui):
    # blank page, flat form, scanned page
    doc = pymupdf.open()
    for data in (e30_pdfs.blank_page(), e30_pdfs.flat_form(), e30_pdfs.scanned_page()):
        with pymupdf.open("pdf", data) as part:
            doc.insert_pdf(part)
    data = doc.tobytes()
    doc.close()
    _prepare(page, ui, data, 3)
    # the blank page deleted: the flat form is page 1 and its proposals are found there
    _delete_by_thumbnail(page, 1)
    assert page.evaluate("Editor.state.page") == 0
    _detect(page, "Page 1 : 9 propositions")
    # « Annuler » gives the blank page back at rank 1
    page.locator("#btn-undo").click()
    page.wait_for_function("() => Editor.state.doc.pages.length === 3")
    _settle(page)
    f2.thumb(page, 1).click()
    page.wait_for_function("() => Editor.state.page === 0")
    _settle(page)
    _no_detection_left(page, "deletion of the blank page undone")
    fields = page.evaluate("Editor.api('/api/formprep/fields', {quiet: true})")["fields"]
    assert fields == [], fields
