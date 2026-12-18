"""Step 57, point 1 (defect B03 of step 48): deleting a mention was immediate and silent.

Defect: in « Mes mentions », « Supprimer » of a mention removed it from the drawer and from
mentions.json without a word and without a way back (the log of the messages kept only
« Document ouvert »).

Expected: the mention goes, and a message stays in the drawer, « Mention supprimée. », with a
button « Annuler » that puts the mention back at its place (in the drawer and in mentions.json).
No message quotes the text of the mention.
"""

from __future__ import annotations

import json

from playwright.sync_api import expect

from fixtures import e03_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

PICKS = ".mm-list li[data-id] .mm-pick"


def _drawer(page, ui):
    ui.open_bytes(page, "mentions.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "mentions.pdf", 3)
    ui.open_task(page, "Ajouter")
    page.locator("#side").get_by_role("button", name="Mes mentions", exact=True).click()
    expect(page.locator("#panel-slot-title")).to_have_text("Mes mentions")
    return page.locator("#panel-slot")


def test_a_deleted_mention_says_so_and_annuler_puts_it_back_at_its_place(page, ui, _preferences_file):
    store = _preferences_file.parent / "mentions.json"
    drawer = _drawer(page, ui)
    for text in ("Lu et approuvé", "Bon pour accord", "Sans réserve"):
        drawer.get_by_label("Nouvelle mention").fill(text)
        drawer.get_by_role("button", name="Ajouter", exact=True).click()
        expect(drawer.get_by_role("button", name=text, exact=True)).to_be_visible()

    drawer.get_by_role("button", name="Supprimer la mention « Bon pour accord »").click()
    expect(drawer.locator(PICKS)).to_have_text(["Lu et approuvé", "Sans réserve"])
    said = drawer.get_by_role("status")
    expect(said).to_contain_text("Mention supprimée.")
    undo = said.get_by_role("button", name="Annuler", exact=True)
    expect(undo).to_be_visible()
    for text in page.locator(".message").all_inner_texts() + [said.inner_text()]:
        assert "Bon pour accord" not in text, text

    undo.click()
    expect(drawer.locator(PICKS)).to_have_text(["Lu et approuvé", "Bon pour accord", "Sans réserve"])
    expect(drawer.get_by_role("status")).to_have_count(0)
    stored = json.loads(store.read_text(encoding="utf-8"))
    assert [m["text"] for m in stored["mentions"]] == ["Lu et approuvé", "Bon pour accord", "Sans réserve"]
