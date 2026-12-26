"""Points left aside by the steps 15 to 99, taken up after 1.50: the keyboard, « Remplir », the calculations."""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from test_e04_selection import activate, click_word
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse
from test_e87_section_calculs import _open as open_form
from test_remplir_presentation import area, click, start, ticks, until
from fixtures import e30_pdfs, e87_pdfs
from fixtures.e08_formulaires_pdfs import readonly_pdf
from fixtures.e88_pdfs import lesson_pdf



def boxes_pdf() -> bytes:
    """Three boxes far apart, the second holding the letter X, and a grid of five squares that touch."""
    doc = pymupdf.open()
    page = doc.new_page()
    for x in (80, 180, 280):
        page.draw_rect(pymupdf.Rect(x, 100, x + 14, 114))
        page.insert_text((x + 20, 111), "Choix", fontsize=11)
    page.insert_text((183, 111.5), "X", fontsize=12)
    for i in range(5):
        page.draw_rect(pymupdf.Rect(80 + 18 * i, 200, 98 + 18 * i, 218))
    data = doc.tobytes()
    doc.close()
    return data


def test_escape_closes_the_about_view(page, ui):
    ui.open_bytes(page, "cours.pdf", lesson_pdf(1))
    ui.wait_open(page, "cours.pdf", 1)
    about = page.locator("#btn-about")
    about.click()
    expect(about).to_have_attribute("aria-expanded", "true")
    page.keyboard.press("Escape")
    expect(about).to_have_attribute("aria-expanded", "false")


@pytest.mark.parametrize("keys", ["ContextMenu", "Shift+F10"])
def test_the_menu_key_opens_the_menu_of_the_page(page, ui, keys):
    ui.open_bytes(page, "cours.pdf", lesson_pdf(1))
    ui.wait_open(page, "cours.pdf", 1)
    page.wait_for_timeout(600)
    page.locator("#viewer").click(position={"x": 5, "y": 300})
    page.keyboard.press(keys)
    expect(page.get_by_role("menuitem", name="Copier tout le texte du document")).to_be_visible()


def test_a_proposal_made_by_the_keyboard_gives_the_focus_to_the_next(page, ui):
    ui.open_bytes(page, "plat.pdf", e30_pdfs.flat_form())
    ui.wait_open(page, "plat.pdf", 1)
    page.evaluate("Editor.openTask('formulaire')")
    page.get_by_role("button", name="Préparer", exact=True).click()
    page.get_by_role("button", name="Détecter les champs", exact=True).click()
    boxes = page.locator(".e30-prop")
    expect(boxes.first).to_be_visible()
    count = boxes.count()
    boxes.nth(1).focus()
    page.keyboard.press("Enter")
    expect(boxes).to_have_count(count - 1)
    page.wait_for_function("() => document.activeElement.classList.contains('e30-prop')", timeout=4000)


def test_a_thousand_typed_with_a_space_counts_the_same_allowed_or_not(page, ui):
    total = 'AFSimple_Calculate("SUM", new Array("A", "B"));'
    # a script of its own keeps the document one to be allowed
    box = open_form(page, ui, e87_pdfs.form([[("A", None), ("B", None), ("Total", total),
                                              ("Autre", 'event.value = AFMakeNumber(getField("A").value) * 2 + (0, 0);')]]))
    page.locator("#js-keep-blocked").click()
    read = "() => Editor.api('/api/overlay/fields').then((r) => r.fields.find((x) => x.name === 'Total').value)"

    def put(name, value):
        field = page.locator("#form-layer").get_by_label(name, exact=True)
        field.fill(value)
        field.press("Enter")
        page.wait_for_timeout(500)
    put("A", "1 200")
    put("B", "3")
    assert page.evaluate(read).startswith("1203")
    box.locator("#calculs-choix").click()
    expect(box.locator(".e87-count")).to_have_text("2 calculs, actifs")
    put("B", "4")
    assert page.evaluate(read).startswith("1204"), page.evaluate(read)
    assert page.evaluate(read.replace("'Total'", "'Autre'")).startswith("2400")


def test_a_box_holding_a_written_x_is_already_ticked(page, ui):
    start(page, ui, boxes_pdf())
    click(page, 187, 107)
    expect(page.get_by_text("Case déjà cochée")).to_be_visible()
    assert ticks(page) == []
    click(page, 87, 107)
    until(page, lambda p: len(ticks(p)), 1, "the empty box beside it is ticked")


def test_a_grid_of_squares_takes_text(page, ui):
    start(page, ui, boxes_pdf())
    click(page, 125, 209)
    expect(area(page)).to_be_visible()
    page.keyboard.type("7")
    page.keyboard.press("Escape")
    until(page, lambda p: [o["settings"]["text"] for o in p.evaluate(
        "Editor.api('/api/textlayer/list', {json: {page: 0}})")["objects"]], ["7"], "the digit")
    assert ticks(page) == []


@pytest.mark.parametrize("places", [
    [(80, 100 + 12 * i) for i in range(4)],                       # a list of boxes one under the other
    [(80, 100 + 10 * i) for i in range(4)],                       # the same, touching
    [(80 + 12 * i, 100) for i in range(4)],                       # side by side, a blank between
    [(80 + 10 * i, 100 + 10 * j) for i in range(4) for j in range(3)],  # a table of boxes
], ids=["stacked", "stacked-touching", "apart", "table"])
def test_close_boxes_are_still_ticked(page, ui, places):
    doc = pymupdf.open()
    sheet = doc.new_page()
    for x, y in places:
        sheet.draw_rect(pymupdf.Rect(x, y, x + 10, y + 10))
    start(page, ui, doc.tobytes())
    x, y = places[1]
    click(page, x + 5, y + 5)
    until(page, lambda p: len(ticks(p)), 1, "the box")
    expect(area(page)).to_have_count(0)


def test_a_grid_on_a_page_turned_takes_text(page, ui):
    doc = pymupdf.open()
    sheet = doc.new_page()
    for i in range(5):
        sheet.draw_rect(pymupdf.Rect(200, 80 + 18 * i, 218, 98 + 18 * i))
    sheet.set_rotation(90)
    where = pymupdf.Point(209, 125) * sheet.rotation_matrix
    start(page, ui, doc.tobytes())
    click(page, where.x, where.y)
    expect(area(page)).to_be_visible()


def test_a_locked_field_says_so(page, ui):
    start(page, ui, readonly_pdf())
    shut = page.locator("#form-layer .e08f-field:disabled").first
    box = shut.bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    expect(page.get_by_text("Ce champ est verrouillé par le PDF")).to_be_visible()


def test_the_font_of_a_word_has_a_readable_name(page, ui):
    doc = pymupdf.open()
    doc.new_page().insert_text((80, 100), "Bonjour", fontsize=14, fontname="hebo")
    data = doc.tobytes()
    ui.open_bytes(page, "police.pdf", data)
    ui.wait_open(page, "police.pdf", 1)
    activate(page, ui=ui)
    click_word(page, data, "Bonjour")
    font = page.locator("dd[title='Helvetica-Bold']")
    expect(font).to_have_text("Helvetica gras")
