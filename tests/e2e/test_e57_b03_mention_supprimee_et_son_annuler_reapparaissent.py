"""Step 57, validator t1 (ergonomics), defect B03 of the list (validator number B02): « Mention supprimée. » and its « Annuler » stay
in « Mes mentions » after the drawer is left and opened again.

docs/e57_guide.md (section « Mes mentions ») says the message « s'efface au geste suivant du
tiroir ». Choosing a mention, « Retour », then « Mes mentions » again, the message is still there
(the deletion kept by mentions.js, `removed`, ends only with a write of the drawer): at a later
opening the drawer says « Mention supprimée. » about a deletion made before.

Expected: once the drawer is left by « Retour », opening it again shows no « Mention supprimée. ».
"""

from __future__ import annotations
import pytest

from playwright.sync_api import expect

from fixtures import e03_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401


def _open(page):
    page.locator("#side").get_by_role("button", name="Mes mentions", exact=True).click()
    expect(page.locator("#panel-slot-title")).to_have_text("Mes mentions")
    return page.locator("#panel-slot")


def test_the_deleted_message_does_not_come_back_with_the_drawer(page, ui):
    ui.open_bytes(page, "mentions.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "mentions.pdf", 3)
    ui.open_task(page, "Ajouter")
    drawer = _open(page)
    for text in ("Lu et approuvé", "Bon pour accord"):
        drawer.get_by_label("Nouvelle mention").fill(text)
        drawer.get_by_role("button", name="Ajouter", exact=True).click()
        expect(drawer.get_by_role("button", name=text, exact=True)).to_be_visible()
    drawer.get_by_role("button", name="Supprimer la mention « Bon pour accord »").click()
    expect(drawer.get_by_role("status")).to_contain_text("Mention supprimée.")  # precondition

    drawer.get_by_role("button", name="Retour à Ajouter").click()
    expect(page.locator("#mm-open")).to_be_visible()
    drawer = _open(page)
    expect(drawer.get_by_role("button", name="Lu et approuvé", exact=True)).to_be_visible()
    expect(drawer.get_by_text("Mention supprimée.")).to_have_count(0)
