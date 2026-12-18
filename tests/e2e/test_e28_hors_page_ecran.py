"""Step 28 from the page, B06 of step 27 (recette 28, point 5): a text that would leave the page.

« Valider » or Ctrl+Entrée of a case whose text would leave the page shows the French message of
``textlayer_off_page`` (MESSAGES of overlay.js); the case stays open with its text and the
formatting of each passage, and nothing enters the history. A text of the editor reopened and
dragged by the grip « Déplacer » of its case until it leaves the page shows the same message and
stays at its place before the drag, on the screen and in the PDF.

Before this step the formatted case made the route answer 500 (a generic message) and the plain
text moved off the page was written and cut at the edge.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

import test_e19_texte_reeditable as T
from test_e27_pinceau_texte import AREA, CASE, arm, bar, lay, open_doc, spans

MESSAGE = ("Le texte sortirait de la page\u00a0: réduisez-le (taille ou longueur) ou déplacez-le pour "
           "qu'il tienne dans la page.")


def _history(page) -> list:
    """What the server says of the document: revision, modified, history."""
    return page.evaluate("Editor.api('/api/document').then((d) => [d.revision, d.modified, d.can_undo, "
                         "d.undo_label, d.can_redo])")


@pytest.mark.parametrize("how", ["valider", "ctrl_entree"])
def test_a_case_that_would_leave_the_page_is_refused_and_stays_open_with_its_passages(page, ui, how):
    open_doc(page, ui)
    T._add(page, ui, "Avant")  # one real action, to see that the history is left as it was
    before = _history(page)
    objects = T._objects(page)
    arm(page, ui)
    case = lay(page, 0.6, 0.3, "Un début puis une suite bien trop longue gras")
    bar(page).get_by_label("Taille").fill("24")
    field = case.get_by_role("textbox", name=AREA)
    field.press("End")
    for _ in range(4):
        page.keyboard.press("Shift+ArrowLeft")
    bar(page).get_by_role("button", name="Gras", exact=True).click()
    shown = spans(case)
    if [(s[0], s[3]) for s in shown] != [("Un début puis une suite bien trop longue ", False), ("gras", True)]:
        raise RuntimeError(f"precondition: two passages, the last one bold: {shown}")
    if how == "valider":
        bar(page).get_by_role("button", name="Valider", exact=True).click()
    else:
        field.focus()
        page.keyboard.press("Control+Enter")
    expect(page.locator(".message.error").last).to_contain_text(MESSAGE)
    expect(page.locator(CASE)).to_have_count(1)
    assert spans(case) == shown, "the case lost its text or the formatting of a passage"
    page.wait_for_timeout(300)
    assert _history(page) == before, "the refusal changed the document or its history"
    assert T._objects(page) == objects


def test_a_text_dragged_by_its_grip_off_the_page_stays_at_its_place(page, ui):
    open_doc(page, ui)
    T._add(page, ui, "Par la poignée", fx=0.5, fy=0.3)
    obj = T._one(page, "Par la poignée")
    before = _history(page)
    T._hover(page, obj)
    page.mouse.click(*T._centre(page, obj))
    expect(page.get_by_label(T.AREA)).to_have_js_property("value", "Par la poignée")
    grip = page.locator(T.BLOCK + " .e03-grip")
    expect(grip).to_have_text("Déplacer")
    g = grip.bounding_box()
    img = page.locator("#page-image").bounding_box()
    x, y = g["x"] + g["width"] / 2, g["y"] + g["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 40, y)
    page.mouse.move(img["x"] + img["width"] - 30, y)
    page.mouse.up()
    dragged = grip.bounding_box()
    if dragged["x"] < g["x"] + 100:
        raise RuntimeError(f"precondition: the case dragged to the right edge: {g} then {dragged}")
    page.get_by_label(T.AREA).focus()
    page.keyboard.press("Control+Enter")
    expect(page.locator(".message.error").last).to_contain_text(MESSAGE)
    # the case stays open, back at the place of the text before the drag
    expect(page.locator(T.BLOCK)).to_have_count(1)
    expect(page.get_by_label(T.AREA)).to_have_js_property("value", "Par la poignée")
    back, now = grip.bounding_box(), page.locator("#page-image").bounding_box()
    # read against the page image: the view may scroll while the case is dragged to the edge
    shift = (back["x"] - now["x"] - (g["x"] - img["x"]), back["y"] - now["y"] - (g["y"] - img["y"]))
    assert abs(shift[0]) <= 2 and abs(shift[1]) <= 2, (g, img, back, now)
    page.wait_for_timeout(300)
    assert _history(page) == before, "the refusal changed the document or its history"
    assert T._one(page, "Par la poignée") == obj, "the text moved in the PDF"
    # Échap: the case closes, the text is shown where it was
    page.keyboard.press("Escape")
    expect(page.locator(T.BLOCK)).to_have_count(0)
    T._hover(page, obj)
    T._hover_matches(page, obj)
