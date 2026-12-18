"""Step 08, point 27 for the form filled on the page (points 21 to 23) in the real window (WebView2).

Skipped unless EDITOR_TEST_REAL_WINDOW=1: it opens a real window on the desktop.
Every gesture is an input event of CDP (page.mouse, page.keyboard), never a
dispatchEvent: a click in a text field and typing, Tab to the next one, a click
on a check box and on a radio button, a choice in a combo box by the keyboard
and in a multiple choice list by the mouse; each value read back by the API.
The signature field opens the menu of « Signature » at a click of the mouse; the
push button does nothing.
"""

from __future__ import annotations

import os

import pytest
from playwright.sync_api import expect

from fixtures import e08_formulaires_pdfs as f
from fixtures.e08_fenetre import real_window

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")

FIELDS_JS = "async () => (await Editor.api('/api/overlay/fields')).fields"


def _centre(box):
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def _click(page, locator):
    locator.scroll_into_view_if_needed()
    page.mouse.click(*_centre(locator.bounding_box()))


def _wait_api(page, js_predicate):
    return f.wait_fields(page, js_predicate)


def _ready(page):
    page.wait_for_function("document.querySelectorAll('#form-layer .e08f-field, #form-layer .e08f-other').length > 0")


def test_every_kind_filled_by_the_mouse_and_the_keyboard_in_the_real_window(browser, tmp_path):
    pdf = tmp_path / "formulaire.pdf"
    pdf.write_bytes(f.kinds_pdf())
    with real_window(pdf, tmp_path, browser.browser_type, ready_pages=1) as page:
        _ready(page)
        layer = page.locator("#form-layer")
        nom = layer.get_by_label("nom", exact=True)
        _click(page, nom)
        expect(nom).to_be_focused()
        page.keyboard.type("Jeanne Martin")
        page.keyboard.press("Tab")
        remarque = layer.get_by_label("remarque")
        expect(remarque).to_be_focused()
        page.keyboard.type("Une remarque")
        _wait_api(page, "(fs) => fs.find((x) => x.name === 'nom').value === 'Jeanne Martin'")
        _click(page, layer.get_by_label("accord"))
        _wait_api(page, "(fs) => fs.find((x) => x.name === 'remarque').value === 'Une remarque'")
        _wait_api(page, "(fs) => fs.find((x) => x.name === 'accord').value === true")
        _click(page, layer.get_by_label("Nature : Résidence secondaire"))
        _wait_api(page, "(fs) => fs.some((x) => x.name === 'Nature' && x.on_state === 'Résidence secondaire'"
                        " && x.value)")
        # combo box: focused by Maj+Tab from the next field, then a choice by the arrow key
        _click(page, layer.get_by_label("ville_libre"))
        page.keyboard.press("Shift+Tab")
        ville = layer.get_by_label("ville", exact=True)
        expect(ville).to_be_focused()
        page.keyboard.press("ArrowDown")
        _wait_api(page, "(fs) => fs.find((x) => x.name === 'ville').value === 'Lyon'")
        # multiple choice list: the mouse on one line of the list
        couleurs = layer.get_by_label("couleurs")
        couleurs.scroll_into_view_if_needed()
        box = couleurs.bounding_box()
        line = box["height"] / len(f.COLOURS)
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + line * 2.5)  # third line: Bleu
        _wait_api(page, "(fs) => fs.find((x) => x.name === 'couleurs').values.join() === 'Bleu'")
        by = {x["name"] + ("/" + x["on_state"] if x["kind"] == "radio" else ""): x
              for x in page.evaluate(FIELDS_JS)}
        assert by["nom"]["value"] == "Jeanne Martin" and by["remarque"]["value"] == "Une remarque"
        assert by["accord"]["value"] is True and by["optin"]["value"] is False
        assert [n for n in f.NATURE if by["Nature/" + n]["value"]] == ["Résidence secondaire"]
        assert by["ville"]["value"] == "Lyon" and by["couleurs"]["values"] == ["Bleu"]
        assert page.evaluate("Editor.state.doc.undo_label") == "Remplissage d'un champ"


def test_signature_field_and_push_button_by_the_mouse_in_the_real_window(browser, tmp_path):
    pdf = tmp_path / "signature.pdf"
    pdf.write_bytes(f.signature_pdf())
    with real_window(pdf, tmp_path, browser.browser_type, ready_pages=1) as page:
        _ready(page)
        _click(page, page.locator("#form-layer").get_by_role("button", name="Signer\u00a0: signature"))
        # step 09: the window « Signature » and its three tabs, in the place of the menu
        window = page.get_by_role("dialog", name="Signature")
        expect(window.get_by_role("tab")).to_have_text(["Image", "Dessiner", "Saisir son nom"])
        page.keyboard.press("Escape")
        expect(window).to_have_count(0)
    second = tmp_path / "b"
    second.mkdir()
    pdf = second / "bouton.pdf"
    pdf.write_bytes(f.button_pdf())
    with real_window(pdf, second, browser.browser_type, ready_pages=1) as page:
        _ready(page)
        button = page.locator("#form-layer .e08f-button")
        expect(button).to_have_text("Envoyer")
        _click(page, button)
        page.wait_for_timeout(300)
        assert page.evaluate("Editor.state.doc.can_undo") is False
        expect(page.get_by_role("dialog")).to_have_count(0)
