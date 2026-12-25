"""The menu « Enregistrer » opened just after a document stays open when the page area settles.

core.js sends a « resize » of its own when the scroll bar of the page appears. On a loaded PC it came after the
click on the menu, which closed by itself (suite of 1.49, 2026-12-25). A true resize still closes it."""

import pymupdf
from playwright.sync_api import expect

from conftest import open_bytes_in_page, wait_open


def test_the_menu_stays_when_the_page_area_settles(page):
    with pymupdf.open() as doc:
        doc.new_page()
        data = doc.tobytes()
    open_bytes_in_page(page, "a.pdf", data)
    wait_open(page, "a.pdf", 1)
    page.locator("#btn-save-menu").click()
    menu = page.locator("#save-menu")
    expect(menu).to_be_visible()
    page.evaluate("window.dispatchEvent(new Event('resize'))")
    page.wait_for_timeout(200)
    expect(menu).to_be_visible()
    expect(page.locator("#btn-save-menu")).to_have_attribute("aria-expanded", "true")
    page.set_viewport_size({"width": 1100, "height": 700})
    expect(menu).to_be_hidden()
