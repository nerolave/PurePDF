"""Step 99-remplir, ergonomics: what a person who fills a form in front of a client runs into.

Each test tells its defect and what is expected. The clicks last 80 ms, as those of a hand."""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import document
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse
from test_e71_glisser_au_doigt import finger_page  # noqa: F401
from test_e81_presentation import _enter
from test_e89_barre_presentation import OFF, in_the_window
from test_remplir_presentation import (ACTIVE, FILLING, aim, area, control, spot, start, texts, ticks, until,
                                       values)
from fixtures import e08_cocher_pdfs, e08_formulaires_pdfs


def mixed_pdf() -> bytes:
    """Three pages; on the first one round boxes only drawn, a text field and a list."""
    doc = pymupdf.open("pdf", e08_cocher_pdfs.form_pdf())
    page = doc[0]
    for kind, name, rect, more in (
            (pymupdf.PDF_WIDGET_TYPE_TEXT, "nom", (72, 250, 300, 270), {"field_value": ""}),
            (pymupdf.PDF_WIDGET_TYPE_COMBOBOX, "ville", (72, 280, 300, 300),
             {"field_value": "Paris", "choice_values": ["Paris", "Lyon", "Marseille"]})):
        widget = pymupdf.Widget()
        widget.field_type, widget.field_name, widget.rect = kind, name, pymupdf.Rect(rect)
        for key, value in more.items():
            setattr(widget, key, value)
        page.add_widget(widget)
    return doc.tobytes()


def press_at(page, x, y, n=0) -> None:
    page.mouse.click(*aim(page, x, y, n), delay=80)


def choose_lyon(page) -> None:
    """The list opened by the mouse, its next choice taken."""
    press_at(page, 100, 290)
    page.wait_for_function("() => document.activeElement.e08Field && document.activeElement.e08Field.name === 'ville'")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    until(page, lambda p: values(p)[("ville", None)], "Lyon", "the choice")
    page.wait_for_timeout(300)


@pytest.mark.parametrize("by", ["mouse", "finger"])
def test_the_text_typed_after_a_click_out_of_a_field_is_written(finger_page, ui, by):  # noqa: F811
    """Defect: a name typed in a field, then a click on the page to write there: this click only leaves
    the field, and says nothing. What is typed next is lost, and its spaces turn the pages (page 3
    here). Expected (recipe, points 2, 3 and 5; the guide): a click elsewhere on the page opens a text,
    as it does after another text; nothing typed is lost, no key of the presentation runs."""
    page = finger_page
    start(page, ui, mixed_pdf(), pages=3)
    press_at(page, 100, 260)
    page.keyboard.type("Zoe", delay=30)
    x, y = spot(page, 300, 340)
    if by == "mouse":
        page.mouse.click(x, y, delay=80)
    else:
        page.touchscreen.tap(x, y)
    until(page, lambda p: values(p)[("nom", None)], "Zoe", "the field")
    page.wait_for_timeout(300)
    page.keyboard.type("Lu et approuve", delay=30)
    shown = page.evaluate("Editor.presentation.page()")
    page.keyboard.press("Escape")
    page.wait_for_timeout(600)
    assert (shown, [t["settings"]["text"] for t in texts(page)]) == (0, ["Lu et approuve"])


@pytest.mark.parametrize("left", ["field", "list"])
def test_a_box_only_drawn_is_ticked_by_the_click_that_leaves_a_field(page, ui, left):
    """Defect: the first click on a box only drawn does nothing, and says nothing, when a field or a list
    was filled just before. Expected (recipe, point 2): the click ticks the box."""
    start(page, ui, mixed_pdf(), pages=3)
    if left == "field":
        press_at(page, 100, 260)
        page.keyboard.type("Zoe", delay=30)
    else:
        choose_lyon(page)
    press_at(page, 90, 200)
    until(page, lambda p: len(ticks(p)), 1, "the tick")


@pytest.mark.parametrize("name", ["ArrowRight", "ArrowDown", "PageDown"])
def test_the_arrows_after_a_choice_in_a_list_change_no_value(page, ui, name):
    """Defect: a town chosen in a list by the mouse, then → for the next page: the page stays and the town
    becomes the next one of the list, written without a word. Expected (guide: « Les flèches et la
    molette changent toujours de page »; a box or a round button clicked already does it): the choice
    stays, the page turns."""
    start(page, ui, mixed_pdf(), pages=3)
    choose_lyon(page)
    page.keyboard.press(name)
    page.wait_for_timeout(700)
    assert (values(page)[("ville", None)], page.evaluate("Editor.presentation.page()")) == ("Lyon", 1)


def test_ctrl_z_takes_back_a_choice_in_a_list(page, ui):
    """Defect: Ctrl+Z just after a choice in a list does nothing, and says nothing, until Échap is
    pressed; in the editor the same keys take the choice back. Expected (recipe, point 4): Ctrl+Z takes
    back what was just filled."""
    start(page, ui, mixed_pdf(), pages=3)
    choose_lyon(page)
    page.keyboard.press("Control+z")
    until(page, lambda p: values(p)[("ville", None)], "Paris", "the choice taken back")


@pytest.mark.parametrize("cap", [document.HISTORY_CAP, 0])
def test_no_puts_a_removed_comment_back_after_many_fields(page, ui, monkeypatch, cap):
    """Defect: a comment removed in the presentation, then so many values filled that the history of the
    document drops its oldest steps (512 MB: about twelve steps of a file of 40 MB, seen in the real
    application). At the end no question is asked, and the comment is lost. Expected (recipe, point 4;
    the guide): « Garder les annotations ? », and « Non » puts the comment back. The case of the full
    history kept (first value) passes: the control of this test. The cap is lowered as the engine
    foresees it, the last five steps being always kept."""
    monkeypatch.setattr(document, "HISTORY_CAP", cap)
    doc = pymupdf.open("pdf", e08_formulaires_pdfs.kinds_pdf())
    note = doc[0].add_text_annot((400, 400), "Remarque du client")
    note.set_info(title="Alice")
    note.update()
    in_the_window(page)
    ui.open_bytes(page, "a-remplir.pdf", doc.tobytes())
    ui.wait_open(page, "a-remplir.pdf", 1)
    _enter(page)

    def comments(p):
        return [i["text"] for i in p.evaluate("Editor.api('/api/annoter/list')")["items"]]
    page.keyboard.press("v")
    card = page.locator(".marge-card", has_text="Remarque du client")
    expect(card).to_be_visible()
    page.wait_for_timeout(400)
    box = card.bounding_box()
    page.mouse.click(box["x"] + 25, box["y"] + 10, delay=80)
    page.keyboard.press("Delete")
    until(page, comments, [], "the comment removed")
    page.wait_for_timeout(300)
    page.keyboard.press("e")
    page.wait_for_function(FILLING)
    for n in range(7):
        press_at(page, 58, 168)
        until(page, lambda p: values(p)[("accord", None)], n % 2 == 0, "the box")
        page.wait_for_timeout(200)
    page.keyboard.press("Escape")
    page.wait_for_timeout(200)
    page.keyboard.press("Escape")
    page.wait_for_function(OFF)
    page.wait_for_timeout(1000)
    asked = page.locator("#e89-garder").is_visible()
    if asked:
        page.locator("#e89-garder").get_by_role("button", name="Non").click()
        page.wait_for_timeout(1000)
    assert (asked, comments(page), values(page)[("accord", None)]) == (True, ["Remarque du client"], True)


def test_shift_tab_comes_back_from_the_bar_to_the_last_field(page, ui):
    """Defect: past the last field Tab enters the bar; Maj+Tab from there first goes nowhere (no focus on
    the screen), then to the field before the last one: the last one is skipped. Expected (guide:
    « Maj+Tab au précédent »; focus always visible): Maj+Tab gives the last field back."""
    start(page, ui, e08_formulaires_pdfs.kinds_pdf())
    control(page, "couleurs").focus()
    page.keyboard.press("Tab")
    page.wait_for_function("() => document.activeElement.closest('#e89-bar')")
    seen = []
    for _ in range(2):
        page.keyboard.press("Shift+Tab")
        page.wait_for_timeout(150)
        seen.append(page.evaluate(ACTIVE))
    assert seen[0] == "couleurs", seen
