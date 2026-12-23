"""Step 09, lot B2, in Chromium: recipe points 2, 8, 10 and 16 for the Signature window, the pill
of Cocher, the button « … » of a thumbnail and the window « PDF vers images ».

* Point 10: « Signature » opens a window « Signature » of three tabs « Image », « Dessiner »,
  « Saisir son nom » (role tab, arrows of the keyboard), a white drawing frame in both themes, a
  footer « Annuler » « Valider »; each way poses its signature (a drawing by the mouse, a name
  typed in a handwriting font, an image file), written and counted in the document; each button
  under « Signature » opens the window on its own tab.
* Point 8: Cocher announces itself in the pill at the top of the page with its commands
  (« Dans un carré », the count of the marks, « Écrire les marques », « Fermer ») and « Quitter »;
  « Quitter » and Échap close it without writing.
* Points 2 and 16: the button « … » of a thumbnail (32 px at least, name « Actions de la page N »)
  is shown on hover and on the keyboard focus of its thumbnail, opens the menu of the right click
  for the same pages; Échap closes it and gives the focus back to the button.
* Point 10: the window « PDF vers images » wears the dressing of the socle windows (header with
  its cross « Fermer », footer), its names and fields unchanged.
"""

from __future__ import annotations

import re

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e02_pdfs as f2
from fixtures import e03_pdfs
from fixtures import e08_cocher_pdfs as fc

BLOCK = ".e03-image"
WHITE = "rgb(255, 255, 255)"


def _open(page, ui, data=None, name="b2.pdf", pages=3):
    ui.open_bytes(page, name, data or e03_pdfs.pages_pdf())
    ui.wait_open(page, name, pages)


def _stroke(page, canvas, points):
    box = canvas.bounding_box()
    xs = [(box["x"] + box["width"] * px, box["y"] + box["height"] * py) for px, py in points]
    page.mouse.move(*xs[0])
    page.mouse.down()
    for x, y in xs[1:]:
        page.mouse.move(x, y, steps=4)
    page.mouse.up()


def _images(page):
    return page.evaluate("Editor.api('/api/document')")


@pytest.mark.parametrize("theme", ["clair", "sombre"])
def test_signature_window_has_three_tabs_and_a_white_frame(page, ui, theme):
    _open(page, ui)
    page.evaluate(f"document.documentElement.dataset.theme = '{theme}'")
    ui.command(page, "Signature").click()
    dialog = page.get_by_role("dialog", name="Signature")
    expect(dialog).to_be_visible()
    tabs = dialog.get_by_role("tablist", name="Type de signature").get_by_role("tab")
    expect(tabs).to_have_text(["Image", "Dessiner", "Saisir son nom"])
    drawing = dialog.get_by_role("tab", name="Dessiner", exact=True)
    expect(drawing).to_have_attribute("aria-selected", "true")
    expect(drawing).to_be_focused()
    frame = dialog.get_by_label("Cadre de dessin")
    pad = frame.locator("xpath=..")
    assert pad.evaluate("e => getComputedStyle(e).backgroundColor") == WHITE
    # the footer of the mock-up of step 96; « Effacer » is next to the frame it clears
    expect(dialog.locator(".dlg-f button")).to_have_text(
        ["Annuler", "Poser la date seule", "Poser la signature seule", "Poser les deux"])
    expect(dialog.get_by_role("region", name="Ma signature").get_by_role("button", name="Effacer")).to_be_visible()
    # tabs by the keyboard: the arrows move and choose, the panel follows
    page.keyboard.press("ArrowRight")
    typed = dialog.get_by_role("tab", name="Saisir son nom", exact=True)
    expect(typed).to_be_focused()
    expect(typed).to_have_attribute("aria-selected", "true")
    expect(dialog.get_by_label("Cadre de dessin")).to_have_count(0)
    expect(dialog.get_by_label("Nom", exact=True)).to_be_visible()
    page.keyboard.press("ArrowRight")
    expect(dialog.get_by_role("tab", name="Image", exact=True)).to_be_focused()
    expect(dialog.get_by_role("button", name="Choisir une image")).to_be_visible()
    # every target of the window is 32 px high at least
    low = dialog.evaluate("""d => Array.from(d.querySelectorAll('button, input, select'))
        .filter(e => e.getClientRects().length && e.getBoundingClientRect().height < 32)
        .map(e => e.outerHTML.slice(0, 80))""")
    assert not low, low
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    assert page.evaluate("Editor.state.doc.can_undo") is False


def test_each_button_of_the_trio_opens_its_tab(page, ui):
    _open(page, ui)
    ui.open_task(page, "Ajouter")
    trio = page.locator("#side").get_by_role("group", name="Façons de signer")
    for name in ("Image", "Dessiner", "Saisir son nom"):
        trio.get_by_role("button", name=name, exact=True).click()
        dialog = page.get_by_role("dialog", name="Signature")
        expect(dialog.get_by_role("tab", name=name, exact=True)).to_have_attribute("aria-selected", "true")
        # while the window is open, the command and the way of the shown tab are marked (mock-up)
        expect(page.locator("#tool-signature")).to_have_class(re.compile(r"\bis-on\b"))
        expect(trio.locator("button.is-on")).to_have_text(name)
        dialog.get_by_role("button", name="Annuler").click()
        expect(dialog).to_have_count(0)
        expect(trio.locator("button.is-on")).to_have_count(0)
        expect(page.locator("#tool-signature")).not_to_have_class(re.compile(r"\bis-on\b"))
        expect(trio.get_by_role("button", name=name, exact=True)).to_be_focused()


def test_drawn_signature_posed_from_its_tab(page, ui):
    _open(page, ui)
    dialog = ui.signature_tab(page, "Dessiner")
    _stroke(page, dialog.get_by_label("Cadre de dessin"), [(0.1, 0.5), (0.3, 0.3), (0.6, 0.7), (0.9, 0.4)])
    dialog.get_by_role("button", name="Poser la signature seule").click()
    expect(dialog).to_have_count(0)
    page.locator(BLOCK).get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_have_text("Signature ajoutée.")
    assert _images(page)["undo_label"] == "Ajout d'une signature dessinée"


def test_typed_signature_posed_from_its_tab(page, ui):
    _open(page, ui)
    fonts = page.evaluate("Editor.api('/api/overlay/signature-fonts')")["fonts"]
    if not fonts:
        pytest.skip("no handwriting font installed")
    dialog = ui.signature_tab(page, "Saisir son nom")
    dialog.get_by_label("Nom", exact=True).fill("Jeanne Martin")
    expect(dialog.get_by_label("Aperçu")).to_have_text("Jeanne Martin")
    dialog.get_by_role("button", name="Poser la signature seule").click()
    expect(dialog).to_have_count(0)
    expect(page.get_by_label("Nom à poser")).to_have_text("Jeanne Martin")
    page.locator(BLOCK).get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_have_text("Signature ajoutée.")
    assert _images(page)["undo_label"] == "Ajout d'une signature tapée"


def test_image_signature_posed_from_its_tab_and_kept_on_cancel(page, ui, tmp_path):
    _open(page, ui)
    dialog = ui.signature_tab(page, "Image")
    # no file chosen: the window comes back on its tab Image
    with page.expect_file_chooser() as chooser:
        dialog.get_by_role("button", name="Poser la signature seule").click()
    chooser.value.set_files(files=[])
    dialog = page.get_by_role("dialog", name="Signature")
    expect(dialog.get_by_role("tab", name="Image", exact=True)).to_have_attribute("aria-selected", "true")
    with page.expect_file_chooser() as chooser:
        dialog.get_by_role("button", name="Poser la signature seule").click()
    chooser.value.set_files(files=[{"name": "s.png", "mimeType": "image/png", "buffer": e03_pdfs.png_alpha()}])
    expect(page.get_by_role("dialog")).to_have_count(0)
    page.locator(BLOCK).get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_have_text("Signature ajoutée.")
    target = tmp_path / "image.pdf"
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(target))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    assert pymupdf.open(target)[0].get_images()


def test_cocher_lives_in_the_pill_and_quits_by_quitter_and_escape(page, ui):
    f2.open_doc(page, fc.form_pdf(0), "nature.pdf")
    page.wait_for_function("document.getElementById('page-image').complete")
    ui.command(page, "Cocher").click()
    pill = page.locator("#tool-pill")
    expect(pill).to_be_visible()
    expect(pill).to_have_attribute("aria-label", "Outil Cocher")
    expect(pill.locator("b")).to_have_text("Cocher")
    expect(pill.get_by_label("Marque dans un carré")).to_be_visible()
    expect(pill).to_contain_text("Aucune marque")
    expect(pill.get_by_role("button", name="Écrire les marques")).to_be_disabled()
    expect(pill.get_by_role("button", name="Fermer", exact=True)).to_be_visible()
    # no message "Cliquez sur": the pill says it
    expect(page.locator("#messages")).not_to_contain_text("Cliquez sur")
    expect(pill).to_contain_text("Cliquez sur une case dessinée")
    # a mark, then Quitter: the tool closes and nothing is written
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    expect(page.locator(".e08c-mark")).to_have_count(1)
    expect(pill).to_contain_text("1 marque")
    pill.get_by_role("button", name="Quitter").click()
    expect(page.locator(".e08c-mark")).to_have_count(0)
    expect(page.locator("#tool-pill")).to_be_hidden()
    expect(ui.command(page, "Cocher")).to_have_attribute("aria-pressed", "false")
    # Échap does the same
    ui.command(page, "Cocher").click()
    expect(page.locator("#tool-pill")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#tool-pill")).to_be_hidden()
    expect(ui.command(page, "Cocher")).to_have_attribute("aria-pressed", "false")
    assert page.evaluate("Editor.state.doc.can_undo") is False


def test_more_button_of_a_thumbnail_opens_the_menu_and_escape_gives_the_focus_back(page, ui):
    _open(page, ui)
    thumb = page.locator('.thumb[data-page="2"]')
    more = page.get_by_role("button", name="Actions de la page 3", exact=True)
    expect(more).to_be_hidden()
    thumb.hover()
    expect(more).to_be_visible()
    size = more.bounding_box()
    assert size["width"] >= 32 and size["height"] >= 32, size
    more.click()
    menu = page.get_by_role("menu", name="Pages")
    expect(menu).to_be_visible()
    expect(menu.get_by_role("menuitem")).to_contain_text(
        ["Tourner à gauche", "Tourner à droite", "Supprimer", "Enregistrer dans un nouveau PDF",
         "Insérer un PDF après cette page"])
    expect(menu).to_contain_text("Page 3")
    # at the place of the mock-up: 18 px left of the right edge of the sheet, 34 px under its top
    sheet = page.locator('.thumb[data-page="2"] .sheet').bounding_box()
    at = menu.bounding_box()
    assert abs(at["x"] - round(sheet["x"] + sheet["width"] - 18)) <= 1, (at, sheet)
    assert abs(at["y"] - round(sheet["y"] + 34)) <= 1, (at, sheet)
    page.keyboard.press("Escape")
    expect(menu).to_be_hidden()
    expect(page.get_by_role("button", name="Actions de la page 3", exact=True)).to_be_focused()
    # the same pages as the right click: a selection of two pages
    page.mouse.move(0, 0)
    page.locator('.thumb[data-page="0"]').click()
    page.locator('.thumb[data-page="2"]').click(modifiers=["Control"])
    page.locator('.thumb[data-page="2"]').hover()
    before = [p["rotation"] for p in _images(page)["pages"]]
    page.get_by_role("button", name="Actions de la page 3", exact=True).click()
    expect(menu).to_contain_text("2 pages sélectionnées")
    menu.get_by_role("menuitem", name="Tourner à droite").click()
    expect(menu).to_be_hidden()
    page.wait_for_function("Editor.state.doc.can_undo")
    after = [p["rotation"] for p in _images(page)["pages"]]
    assert after == [(before[0] + 90) % 360, before[1], (before[2] + 90) % 360], (before, after)


def test_more_button_is_reached_by_the_keyboard(page, ui):
    _open(page, ui)
    # the keyboard reaches the first thumbnail (focus ring of the keyboard), then its button
    page.locator('.thumb[data-page="0"]').focus()
    page.keyboard.press("Shift")
    expect(page.get_by_role("button", name="Actions de la page 1", exact=True)).to_be_visible()
    page.keyboard.press("Tab")
    more = page.get_by_role("button", name="Actions de la page 1", exact=True)
    expect(more).to_be_focused()
    expect(more).to_be_visible()
    page.keyboard.press("Enter")
    menu = page.get_by_role("menu", name="Pages")
    expect(menu).to_be_visible()
    page.keyboard.press("Escape")
    expect(more).to_be_focused()


def test_pdf_to_images_window_wears_the_dressing_of_the_socle(page, ui):
    _open(page, ui)
    ui.command(page, "PDF vers images").click()
    dialog = page.get_by_role("dialog", name="PDF vers images")
    expect(dialog).to_be_visible()
    assert "dlg" in (dialog.get_attribute("class") or "")
    expect(dialog.locator(".dlg-h h2")).to_have_text("PDF vers images")
    expect(dialog.locator(".dlg-h .dlg-close")).to_have_attribute("aria-label", "Fermer")
    expect(dialog.locator(".dlg-f button")).to_have_text(["Choisir le fichier", "Fermer"])
    expect(dialog.get_by_label("Résolution")).to_have_value("150")
    expect(dialog.get_by_label("Pages sélectionnées")).to_be_checked()
    expect(dialog.get_by_label("Tout le document")).not_to_be_checked()
    radius = dialog.evaluate("e => getComputedStyle(e).borderRadius")
    assert radius == "14px", radius
    dialog.locator(".dlg-h .dlg-close").click()
    expect(dialog).to_be_hidden()


def test_rotate_all_is_greyed_without_a_document_as_the_other_commands(page, ui):
    """Known gap of the socle: without a document « Tourner toutes les pages » is greyed as
    « Tourner à gauche » is (same colour of the name and of the sentence), and accepts no click."""
    ui.open_task(page, "Pages")
    left = page.locator("#side").get_by_role("button", name="Tourner à gauche", exact=True)
    expect(left).to_be_disabled()
    switch = page.locator("#pages-rotate-all")
    expect(switch).to_be_disabled()
    read = """(el) => { const row = el.closest('.pages-all, .cmd');
        return [getComputedStyle(row.querySelector('.ct b')).color,
                getComputedStyle(row.querySelector('.ct small')).color, getComputedStyle(row).cursor]; }"""
    got = switch.evaluate(read)
    want = left.evaluate(read)
    assert got == want, f"Tourner toutes les pages {got}, Tourner à gauche {want}"
    _open(page, ui)
    expect(switch).to_be_enabled()
    assert switch.evaluate(read)[0] != want[0], "the row stays greyed with a document"


def test_page_header_of_the_form_list_sticks_under_the_panel_header(page, ui):
    """Known gap of the socle: on scroll the header « Page N » of the list of Formulaire sticks
    under the header of the panel (.ph), never slides beneath it."""
    from test_e09_captures_aide import atelier_pdf

    page.set_viewport_size({"width": 1024, "height": 420})
    _open(page, ui, atelier_pdf(), "atelier.pdf", 6)
    ui.open_task(page, "Formulaire")
    head = page.locator("#panel-form .frm-h").first
    expect(head).to_be_visible()
    body = page.locator("#side .pb")
    box = body.bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.wheel(0, 400)
    page.wait_for_function("document.querySelector('#side .pb').scrollTop > 60")
    page.wait_for_timeout(100)
    ph = page.locator("#panel-form > .ph").bounding_box()
    frm = head.bounding_box()
    assert frm["y"] >= ph["y"] + ph["height"] - 1, f"Page header at {frm['y']}, panel header ends at {ph['y'] + ph['height']}"
    top = page.evaluate("""() => { const h = document.querySelector('#panel-form .frm-h');
        const p = document.querySelector('#panel-form > .ph');
        const a = h.getBoundingClientRect(), b = p.getBoundingClientRect();
        return document.elementFromPoint(a.x + 20, a.y + a.height / 2) &&
               h.contains(document.elementFromPoint(a.x + 20, a.y + a.height / 2)); }""")
    assert top, "the header « Page N » is covered"
