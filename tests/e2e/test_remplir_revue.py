"""Step 99-remplir, the review of the code of 2026-12-25: gestures faster than the replies of the engine."""

from __future__ import annotations

import time

import pytest
from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse
from test_e89_annotations import wait_items
from test_e89_barre_presentation import OFF, bar, key
from test_remplir_presentation import FILLING, aim, area, start, ticks, until
from fixtures import e08_cocher_pdfs, e08_formulaires_pdfs


def slow(page, path):
    """Each reply of ``path`` comes 300 ms late, as from a page of many drawings."""
    def late(route):
        time.sleep(0.3)
        route.continue_()
    page.route(f"**{path}*", late)


def test_a_double_click_on_the_button_starts_the_mode_once(page, ui):
    start(page, ui, e08_cocher_pdfs.form_pdf(), pages=3, fill=False)
    slow(page, "/api/remplir/droits")
    button = bar(page).get_by_role("button", name="Modifier")
    button.dblclick()
    page.wait_for_function(FILLING)
    page.wait_for_timeout(700)
    expect(button).to_have_attribute("aria-pressed", "true")
    assert page.evaluate("Editor.presentation.filler.on()")


@pytest.mark.parametrize("then", ["nothing", "Escape", "quit", "undo"])
def test_boxes_clicked_fast_are_all_ticked(page, ui, then):
    start(page, ui, e08_cocher_pdfs.form_pdf(), pages=3)
    before = len(ticks(page))
    slow(page, "/api/cocher/drawings/")
    for x, y in [box[1] for box in e08_cocher_pdfs.BOXES[0][:3]]:
        page.mouse.click(*aim(page, x, y))
        page.wait_for_timeout(60)
    if then == "undo":
        key(page, "Control+z")
    elif then != "nothing":
        page.keyboard.press("Escape")
        if then == "quit":
            bar(page).get_by_role("button", name="Quitter la présentation").click()
            page.wait_for_function(OFF)
    until(page, lambda p: len(ticks(p)) - before, 2 if then == "undo" else 3, "the ticks")
    page.wait_for_timeout(1200)
    assert len(ticks(page)) - before == (2 if then == "undo" else 3) and not area(page).count()


@pytest.mark.parametrize("field", [True, False])
def test_the_question_names_the_comments_only_when_one_changed(page, ui, field):
    start(page, ui, e08_formulaires_pdfs.kinds_pdf())
    page.mouse.click(*aim(page, 58, 168))
    page.wait_for_timeout(400)
    page.keyboard.press("Escape")
    page.keyboard.press("c")
    page.mouse.click(*aim(page, 400, 400))
    page.locator("dialog[open] textarea").fill("Une note")
    page.keyboard.press("Control+Enter")
    wait_items(page, 1)
    page.wait_for_timeout(300)
    if not field:
        page.evaluate("""async () => Editor.presentation.change('level',
          {id: (await Editor.api('/api/annoter/list')).items[0].id, level: 'important'})""")
    bar(page).get_by_role("button", name="Quitter la présentation").click()
    page.wait_for_function(OFF)
    ask = page.locator("#e89-garder-text")
    expect(ask).to_contain_text("Vous avez fait une annotation")
    assert ("modifié" in ask.inner_text()) is not field
