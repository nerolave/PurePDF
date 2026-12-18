"""Defect: a text typed in the open block vanishes without a word when the page changes.

Recette 03, point 3: only Annuler or Échap close the block without writing. A
click on another thumbnail closes the block and drops the text typed in it, with
no question and no message: the user loses the text and is not told.
Expected (any of these): the block and its text are still there, or the page
asks before dropping it (confirmation), or a warning message says the text was
not written.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e03_pdfs


def test_changing_page_does_not_drop_a_typed_text_silently(page, ui):
    ui.open_bytes(page, "pages.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "pages.pdf", 3)
    ui.command(page, "Texte").click()
    img = page.locator("#page-image").bounding_box()
    page.mouse.click(img["x"] + img["width"] * 0.2, img["y"] + img["height"] * 0.3)
    area = page.get_by_label("Texte à ajouter")
    area.fill("Texte important\nseconde ligne")
    expect(area).to_have_js_property("value", "Texte important\nseconde ligne")  # precondition: typed

    asked = []
    page.on("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    messages = page.locator("#messages .message").count()
    page.locator('.thumb[data-page="1"]').click()
    page.wait_for_timeout(800)

    kept = page.evaluate(
        "Array.from(document.querySelectorAll('.e03-text .e27-input')).some("
        "t => t.value.includes('Texte important'))")
    warned = page.evaluate(
        f"Array.from(document.querySelectorAll('#messages .message')).slice({messages}).some("
        "m => (m.classList.contains('warning') || m.classList.contains('error'))"
        " && m.textContent.toLowerCase().includes('texte'))")
    assert kept or asked or warned, "typed text dropped with no confirmation and no message"
