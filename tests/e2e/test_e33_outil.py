"""Step 33, recette points 1 to 3: the tool « Sélectionner », its button and its place among
the other tools.

The button of the bar, with its icon, is shown once a document is open and pressed while the
tool is active: at the opening of any document, and again when another tool is left. Under
another tool, neither the layer of words nor the menu of the right click is in its way. Under
the tool, a text of « Texte » opens by a click as in step 19, a field of a form is filled on
the page as in step 29, and the menu of the thumbnails is unchanged.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e03_pdfs
from fixtures import e33_pdfs as F

BLOCK = ".e03-text"
AREA = "Texte à ajouter"
FORMAT = '#side [role=toolbar][aria-label="Mise en forme du texte"]'


def button(page):
    return page.get_by_role("button", name="Sélectionner", exact=True)


def test_the_button_is_shown_with_its_icon_and_pressed_once_a_document_is_open(page, server):
    expect(button(page)).to_be_hidden()
    F.open_pdf(page, server, F.fonts_pdf(), "polices.pdf", 1)
    expect(button(page)).to_be_visible()
    expect(button(page)).to_have_attribute("aria-pressed", "true")
    assert button(page).locator("svg use").get_attribute("href") == "#i-select"
    assert button(page).get_attribute("title")


def test_the_tool_is_active_after_any_opening(page, server, ui):
    """Point 2: a file, then a blank page (Ctrl+N), then a closed and reopened document."""
    F.open_pdf(page, server, F.fonts_pdf(), "polices.pdf", 1)
    ui.command(page, "Cocher").click()
    expect(button(page)).to_have_attribute("aria-pressed", "false")
    page.keyboard.press("Escape")
    page.locator("#viewer").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+n")
    page.wait_for_function("Editor.state.doc && Editor.state.doc.page_count === 1 && Editor.state.doc.name !== 'polices.pdf'")
    expect(button(page)).to_have_attribute("aria-pressed", "true")
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="Ouvrir", exact=True).click()
    chooser.value.set_files(files=[{"name": "tableau.pdf", "mimeType": "application/pdf",
                                    "buffer": F.table_pdf("lined")}])
    expect(page.locator("#doc-name")).to_have_text("tableau.pdf")
    expect(button(page)).to_have_attribute("aria-pressed", "true")
    F.wait_layer(page, 0)


def test_another_tool_turns_it_off_and_leaving_that_tool_turns_it_on(page, server, ui):
    """Point 2: under « Texte », the words take no click and the right click opens no menu of
    the tool; Échap leaves « Texte » and the tool is active again; a click on « Sélectionner »
    makes another tool leave."""
    F.open_pdf(page, server, F.fonts_pdf(), "polices.pdf", 1)
    word = F.words(page).filter(has_text="Facture").first
    ui.command(page, "Texte").click()
    expect(button(page)).to_have_attribute("aria-pressed", "false")
    expect(page.locator("#viewer")).not_to_have_class("sel-on")
    expect(word).to_be_hidden()
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + 300, box["y"] + 500, button="right")
    expect(F.menu(page)).to_be_hidden()
    page.keyboard.press("Escape")
    expect(button(page)).to_have_attribute("aria-pressed", "true")
    expect(word).to_be_visible()
    # Cocher, a command of the bar of a task: a click on « Sélectionner » leaves it
    ui.command(page, "Cocher").click()
    expect(button(page)).to_have_attribute("aria-pressed", "false")
    button(page).click()
    expect(button(page)).to_have_attribute("aria-pressed", "true")
    expect(ui.command(page, "Cocher")).to_have_attribute("aria-pressed", "false")


def test_a_click_on_a_text_of_texte_opens_it_as_before(page, server, ui):
    """Point 3: a text added by « Texte » opens by a click under the tool (step 19); its words
    in the layer never take the click."""
    F.grant_clipboard(page, server)
    ui.open_bytes(page, "e19.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "e19.pdf", 3)
    ui.command(page, "Texte").click()
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * 0.25, box["y"] + box["height"] * 0.3)
    page.get_by_label(AREA).fill("Rouvrir moi")
    page.locator(FORMAT).get_by_role("button", name="Valider", exact=True).click()
    expect(page.locator(BLOCK)).to_have_count(0)
    # « Texte » stays armed after « Valider » (step 19): Échap leaves it
    expect(button(page)).to_have_attribute("aria-pressed", "false")
    page.keyboard.press("Escape")
    expect(button(page)).to_have_attribute("aria-pressed", "true")
    F.wait_layer(page, 0)
    word = F.words(page).filter(has_text="Rouvrir").first
    expect(word).to_have_class("sel-w sel-ed")
    w = word.bounding_box()
    page.mouse.move(w["x"] + w["width"] / 2 - 2, w["y"] + w["height"] / 2)
    page.mouse.move(w["x"] + w["width"] / 2, w["y"] + w["height"] / 2)
    page.mouse.click(w["x"] + w["width"] / 2, w["y"] + w["height"] / 2)
    expect(page.get_by_label(AREA)).to_have_js_property("value", "Rouvrir moi")
    page.keyboard.press("Escape")


def test_a_field_of_a_form_is_filled_on_the_page_as_before(page, server):
    """Point 3: the fields of the page take the click and the keys, under the tool."""
    F.open_pdf(page, server, F.form_pdf(), "formulaire.pdf", 1)
    field = page.locator(".e08f-layer").get_by_label("nom", exact=True)
    expect(field).to_have_value("Dupont")
    field.click()
    field.fill("Durand")
    field.press("Tab")
    page.wait_for_function("Editor.state.doc.modified")
    expect(field).to_have_value("Durand")
    expect(button(page)).to_have_attribute("aria-pressed", "true")


def test_the_menu_of_the_thumbnails_is_unchanged(page, server):
    """Point 3: a right click on a thumbnail opens its own menu, never the menu of the tool."""
    F.open_pdf(page, server, F.turned_page_pdf(), "tournee.pdf", 2)
    page.locator('.thumb[data-page="1"]').click(button="right")
    expect(page.get_by_role("menuitem", name="Enregistrer dans un nouveau PDF", exact=True)).to_be_visible()
    expect(F.menu(page)).to_be_hidden()


def test_a_plain_click_on_a_word_still_reaches_the_page(page, server, ui):
    """Point 3: a click on a word, nothing selected, goes to the page as without the layer: an
    armed « Texte » is not needed; under « Cocher », the click on the page lays its mark."""
    F.open_pdf(page, server, F.turned_page_pdf(), "tournee.pdf", 2)
    # a click on a word of the other page makes that page the current one, as before
    page.locator('.page-slot[data-page="1"]').scroll_into_view_if_needed()
    F.wait_layer(page, 1)
    word = F.words(page, 1).filter(has_text="Deuxième").first
    word.scroll_into_view_if_needed()
    box = word.bounding_box()
    # the mouse at the point of the word: the words take no pointer, the page image is under it
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.wait_for_function("Editor.state.page === 1")
