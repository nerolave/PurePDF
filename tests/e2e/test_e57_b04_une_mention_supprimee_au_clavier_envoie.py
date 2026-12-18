"""Step 57, validator t1 (ergonomics), defect B04 of the list (validator number B03): a mention deleted by the keyboard sends the
focus to the first entry of the drawer (« Date du jour »), not to « Annuler ».

Entrée on « Supprimer la mention « Bon pour accord » »: the message « Mention supprimée. » and its
« Annuler » come under the list, but the focus is on « Date du jour », at the head of the drawer;
« Annuler » is reached only by Tab through every entry and its buttons. The redraw of mentions.js
means the focus to go to « Annuler » when « Supprimer » is gone (its comment of point 6), but the
first redraw (the deletion answered, `removed` not yet set) already moved it to the first entry.

Expected: after Entrée on « Supprimer », the focus is on « Annuler » of the message.
"""

from __future__ import annotations
import pytest

from playwright.sync_api import expect

from fixtures import e03_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401


def test_after_a_deletion_by_the_keyboard_the_focus_is_on_annuler(page, ui):
    ui.open_bytes(page, "mentions.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "mentions.pdf", 3)
    ui.open_task(page, "Ajouter")
    page.locator("#side").get_by_role("button", name="Mes mentions", exact=True).click()
    expect(page.locator("#panel-slot-title")).to_have_text("Mes mentions")
    drawer = page.locator("#panel-slot")
    for text in ("Lu et approuvé", "Bon pour accord", "Sans réserve"):
        drawer.get_by_label("Nouvelle mention").fill(text)
        drawer.get_by_role("button", name="Ajouter", exact=True).click()
        expect(drawer.get_by_role("button", name=text, exact=True)).to_be_visible()
    remove = drawer.get_by_role("button", name="Supprimer la mention « Bon pour accord »")
    remove.focus()
    expect(remove).to_be_focused()
    page.keyboard.press("Enter")
    said = drawer.get_by_role("status")
    expect(said).to_contain_text("Mention supprimée.")  # precondition
    expect(said.get_by_role("button", name="Annuler", exact=True)).to_be_focused()
