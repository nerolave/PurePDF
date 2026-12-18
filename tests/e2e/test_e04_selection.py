"""Step 04, the page: tool "Corriger le texte", click on a word, Shift+click (recipe 3, 4, 13)."""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e04_pdfs


def open_pdf(page, ui, name, data):
    ui.open_bytes(page, name, data)
    ui.wait_open(page, name, 1)
    page.wait_for_function("document.getElementById('page-image').complete")


def click_word(page, data, word, nth=0, modifiers=None):
    x, y, width = e04_pdfs.displayed_point(data, word, nth)
    img = page.locator("#page-image")
    box = img.bounding_box()
    scale = box["width"] / width
    img.click(position={"x": x * scale, "y": y * scale}, modifiers=modifiers or [])


def activate(page, *, ui):
    tool = ui.command(page, "Corriger le texte")
    tool.click()
    expect(tool).to_have_attribute("aria-pressed", "true")
    return tool


def test_tool_click_selects_word_and_fills_panel(page, ui):
    data = e04_pdfs.arial_subset_pdf()
    open_pdf(page, ui, "s.pdf", data)
    panel = page.locator("#panel-textedit")
    tool = activate(page, ui=ui)
    click_word(page, data, "Facture")
    expect(panel).to_be_visible()
    expect(page.get_by_label("Nouveau texte")).to_have_value("Facture")
    expect(panel).to_contain_text("Arial Regular (partielle)")
    expect(panel).to_contain_text("12 pt")
    expect(panel).to_contain_text("#cc1a1a")
    frame = page.locator("#textedit-frame")
    expect(frame).to_be_visible()
    # The frame surrounds the word on the displayed image.
    x, y, width = e04_pdfs.displayed_point(data, "Facture")
    img = page.locator("#page-image").bounding_box()
    scale = img["width"] / width
    fb = frame.bounding_box()
    cx, cy = img["x"] + x * scale, img["y"] + y * scale
    assert fb["x"] < cx < fb["x"] + fb["width"] and fb["y"] < cy < fb["y"] + fb["height"]
    assert fb["width"] < 60 * scale
    # Tool off: no selection, a click does nothing. Step 09: the chosen word takes the
    # place of the list of Corriger; the tool is turned off by « Quitter » of its pill,
    # the exit of the tool.
    page.locator("#tool-pill").get_by_role("button", name="Quitter", exact=True).click()
    expect(tool).to_have_attribute("aria-pressed", "false")
    expect(panel).to_be_hidden()
    expect(frame).to_be_hidden()
    click_word(page, data, "Facture")
    expect(panel).to_be_hidden()


def test_click_outside_a_word_says_so(page, ui):
    data = e04_pdfs.base14_pdf()
    open_pdf(page, ui, "b.pdf", data)
    activate(page, ui=ui)
    box = page.locator("#page-image").bounding_box()
    page.locator("#page-image").click(position={"x": box["width"] * 0.8, "y": box["height"] * 0.8})
    expect(page.locator(".message.error")).to_have_text(
        "Aucun mot à cet endroit\u00a0: cliquez sur un mot de la page.")
    expect(page.locator("#panel-textedit")).to_be_hidden()


def test_shift_click_extends_on_the_same_line(page, ui):
    data = e04_pdfs.amount_pdf()
    open_pdf(page, ui, "m.pdf", data)
    activate(page, ui=ui)
    click_word(page, data, "1")
    expect(page.get_by_label("Nouveau texte")).to_have_value("1")
    click_word(page, data, "€", modifiers=["Shift"])
    expect(page.get_by_label("Nouveau texte")).to_have_value("1 234,56 €")
    field = page.get_by_label("Nouveau texte")
    field.fill("2 000,00 €")
    field.press("Enter")
    expect(page.locator(".message.success").last).to_have_text("Texte remplacé.")
    text = page.evaluate("""async () => (await Editor.api('/api/textedit/locate',
        {json: {page: 0, points: [[80, 145]]}, quiet: true}).catch(e => e.code))""")
    assert text["text"] == "Montant"


def test_shift_click_on_another_line_is_refused(page, ui):
    data = e04_pdfs.base14_pdf()
    open_pdf(page, ui, "b.pdf", data)
    activate(page, ui=ui)
    click_word(page, data, "Facture")
    click_word(page, data, "Ligne", nth=1, modifiers=["Shift"])
    expect(page.locator(".message.error")).to_have_text(
        "Maj+clic étend la sélection sur la même ligne seulement.")


def test_rotated_page_click_selects_the_word(page, ui):
    data = e04_pdfs.rotated_pdf()
    open_pdf(page, ui, "r.pdf", data)
    activate(page, ui=ui)
    click_word(page, data, "Tourné")
    expect(page.get_by_label("Nouveau texte")).to_have_value("Tourné")
    fb = page.locator("#textedit-frame").bounding_box()
    assert fb["width"] > fb["height"]  # the word reads across the screen


def test_unreadable_word_is_refused_in_french(page, ui):
    data = e04_pdfs.no_tounicode_pdf()
    open_pdf(page, ui, "u.pdf", data)
    activate(page, ui=ui)
    click_word(page, data, "�" * 6)
    expect(page.locator(".message.error")).to_contain_text("ne permet pas de retrouver les lettres de sa police")
    expect(page.locator("#panel-textedit")).to_be_hidden()
