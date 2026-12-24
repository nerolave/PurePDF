"""Step 98 (B10 of step 07): a text typed in « Modifier le paragraphe », « Modifier la ligne » or
« Corriger le texte » stays, on its own page, when the column scrolls to another page; it is
written on the page where it was typed."""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

import test_e24_pinceau_page as e24


def _scroll_to(page, n):
    page.evaluate("""(n) => { const v = document.getElementById('viewer');
        const s = document.querySelectorAll('.page-slot')[n]; v.scrollTop = s.offsetTop; }""", n)
    page.wait_for_timeout(600)  # longer than the delay after which a scroll changes the current page


@pytest.mark.parametrize("name", ["Modifier le paragraphe", "Modifier la ligne"])
def test_the_block_typed_in_stays_through_a_scroll(page, ui, name):
    e24.open_doc(page, ui)
    e24.tool(page, ui, name)
    first = e24.analysis(page, 0)["blocks"][0]["text"].split()[0]
    e24.open_block(page, 0, first, line=0)
    page.keyboard.press("End")
    page.keyboard.type(" ajout")
    _scroll_to(page, 1)
    expect(e24.zone(page)).to_have_count(1)
    assert "ajout" in e24.zone(page).inner_text()
    page.locator("#panel-slot").get_by_role("button", name="Valider").click()
    expect(e24.zone(page)).to_have_count(0)
    page.wait_for_function("Editor.state.doc.modified")
    assert any("ajout" in b["text"] for b in e24.analysis(page, 0)["blocks"])
    assert not any("ajout" in b["text"] for b in e24.analysis(page, 1)["blocks"])


def test_the_word_retyped_stays_through_a_scroll(page, ui):
    e24.open_doc(page, ui)
    ui.command(page, "Corriger le texte").click()
    b = e24.analysis(page, 0)["blocks"][0]
    page.locator("#page-image").click(position=e24.at(page, b["lines"][0]["display_rect"], fx=0.03))
    field = page.locator("#textedit-input")
    expect(field).to_be_visible()
    field.fill("ZQ")
    _scroll_to(page, 1)
    expect(field).to_have_value("ZQ")
    field.press("Enter")
    page.wait_for_function("Editor.state.doc.modified")
    assert any("ZQ" in b["text"] for b in e24.analysis(page, 0)["blocks"])
