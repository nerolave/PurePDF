"""Step 68, defect B02: on a PDF with a red banner, the help of the lock of « Protection » said
« Cliquez pour l'autoriser » while the click opens « Détails » and allows nothing (recette 68,
point 5; the red banner allows only from « Détails », point 2). The help says what the click does.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e68_pdfs as f

HINT_END = " Cliquez pour ouvrir les détails."


def test_the_lock_of_a_red_banner_says_its_click_opens_the_details(page, ui):
    ui.open_bytes(page, "suspect.pdf", f.suspect_pdf())
    ui.wait_open(page, "suspect.pdf", 1)
    banner = page.locator("#js-banner")
    expect(banner).to_have_class("banner js-danger")
    sentence = page.locator("#js-banner-text").inner_text()
    ui.open_task(page, "Protection")
    hint = page.locator(".js-lock-hint")
    expect(hint).to_have_text(sentence + HINT_END)
    lock = page.locator("#protection-javascript")
    lock.click()
    # the click does what the help says: the details open, nothing is allowed
    expect(page.locator("#js-details-list .js-item")).to_have_count(1)
    expect(lock).to_have_text("JavaScript bloqué")
    assert page.evaluate("window.EditorJavascript.state().allowed") is not True
