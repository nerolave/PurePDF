"""The button « Corriger » of the top bar, next to « Sélectionner » (request of the human, 2026-11-26).

A pencil named « Corriger » turns « Modifier le paragraphe » on at once, without going to the
task « Corriger » first; « Modifier le paragraphe » is its default. A second click leaves the tool.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e33_pdfs as F


def test_the_pencil_turns_the_paragraph_tool_on_then_off(page, server):
    correct = page.locator("#btn-correct")
    expect(correct).to_be_hidden()  # no document: nothing to correct
    F.open_pdf(page, server, F.table_pdf("lined"), "tableau.pdf", 1)
    expect(correct).to_be_visible()
    expect(correct).to_have_text("Corriger")
    assert correct.locator("use").get_attribute("href") == "#i-pencil"
    # placed right after « Sélectionner »
    # step 67: the tool « Main » sits between « Sélectionner » and « Corriger »
    assert page.evaluate("document.getElementById('btn-main').nextElementSibling.id") == "btn-correct"
    # at the opening of a PDF the tool stays « Sélectionner » (human, 2026-11-26)
    expect(correct).to_have_attribute("aria-pressed", "false")
    expect(page.locator("#btn-select")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#tool-richtext-paragraph")).to_have_attribute("aria-pressed", "false")

    correct.click()
    paragraph = page.locator("#tool-richtext-paragraph")
    expect(paragraph).to_have_attribute("aria-pressed", "true")
    expect(correct).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#btn-select")).to_have_attribute("aria-pressed", "false")
    expect(paragraph).to_be_visible()  # the task « Corriger » is open, its other ways at hand

    correct.click()
    expect(paragraph).to_have_attribute("aria-pressed", "false")
    expect(correct).to_have_attribute("aria-pressed", "false")
    expect(page.locator("#btn-select")).to_have_attribute("aria-pressed", "true")


def test_the_pencil_is_pressed_under_another_text_tool_and_leaves_it(page, server):
    """« Modifier la ligne » chosen in the panel: the pencil shows it in use, and a click leaves it."""
    F.open_pdf(page, server, F.table_pdf("lined"), "tableau.pdf", 1)
    page.locator("#btn-correct").click()
    page.locator("#tool-richtext-line").click()
    expect(page.locator("#tool-richtext-line")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#btn-correct")).to_have_attribute("aria-pressed", "true")
    page.locator("#btn-correct").click()
    expect(page.locator("#tool-richtext-line")).to_have_attribute("aria-pressed", "false")
    expect(page.locator("#btn-correct")).to_have_attribute("aria-pressed", "false")
