"""Defect (t3 ergonomics): a Ctrl+click that removes a thumbnail from the selection still
displays that page, and its thumbnail is no longer marked.

Recipe 11: a click on a thumbnail displays this page and marks it selected. After Ctrl+click
on page 3 (added to the selection) then Ctrl+click on page 3 again (removed), the page shows
page 3 while only page 1 is marked: the user sees a page that is not selected, and a later
operation on the selection would act on page 1.

Expected: the page displayed always has its thumbnail marked selected (whatever the fix:
keep it selected, or display a page still selected).
"""

from __future__ import annotations

import pytest

from playwright.sync_api import expect

from fixtures import e01_pdfs


def test_displayed_page_stays_marked_after_ctrl_click_toggle(page, ui):
    ui.open_bytes(page, "trois pages.pdf", e01_pdfs.multi_page_pdf())
    ui.wait_open(page, "trois pages.pdf", 3)
    thumbs = page.locator(".thumb")

    thumbs.nth(2).click(modifiers=["Control"])
    # Precondition: the first Ctrl+click added page 3 to the selection and displays it.
    expect(thumbs.nth(0)).to_have_attribute("aria-current", "true")
    expect(thumbs.nth(2)).to_have_attribute("aria-current", "true")
    expect(page.locator("#page-image")).to_have_attribute("data-page", "2")

    # The click handler renders synchronously: the state is final when click() returns.
    thumbs.nth(2).click(modifiers=["Control"])

    displayed = page.locator("#page-image").get_attribute("data-page")
    expect(page.locator(f'.thumb[data-page="{displayed}"]')).to_have_attribute(
        "aria-current", "true",
        timeout=2000,
    )
