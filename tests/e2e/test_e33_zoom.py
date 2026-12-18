"""Step 33, recette Z1: « Réinitialiser le zoom » in the zoom pill, and Ctrl+0.

The button shows its icon only; its tooltip and its accessible name are « Réinitialiser le
zoom (100 %) ». It puts the zoom back to 100 %, the page shown stays the one shown, it is
disabled without a document and at 100 %, and it overlaps no other button of the pill, in
both themes, without widening the pill out of the viewer.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e33_pdfs as F

NAME = "Réinitialiser le zoom (100 %)"


def reset(page):
    return page.locator("#zoom-pill").get_by_role("button", name=NAME, exact=True)


def test_reset_is_an_icon_with_its_tooltip_disabled_without_document_and_at_100(page, server):
    button = reset(page)
    expect(button).to_be_visible()
    expect(button).to_be_disabled()
    expect(button).to_have_attribute("title", NAME)
    assert button.inner_text().strip() == ""
    assert button.locator("svg use").get_attribute("href") == "#i-zoom100"
    F.open_pdf(page, server, F.turned_page_pdf(), "tournee.pdf", 2)
    expect(page.locator("#zoom-factor")).to_have_text("100 %")
    expect(button).to_be_disabled()


def test_reset_puts_the_zoom_back_to_100_on_the_same_page(page, server):
    F.open_pdf(page, server, F.turned_page_pdf(), "tournee.pdf", 2)
    page.get_by_role("button", name="Page 2").click()
    page.wait_for_function("Editor.state.page === 1")
    page.get_by_role("button", name="Zoom avant").click()
    page.get_by_role("button", name="Zoom avant").click()
    expect(page.locator("#zoom-factor")).not_to_have_text("100 %")
    button = reset(page)
    expect(button).to_be_enabled()
    button.click()
    expect(page.locator("#zoom-factor")).to_have_text("100 %")
    assert page.evaluate("Editor.state.zoom") == 1
    assert page.evaluate("Editor.state.page") == 1
    expect(button).to_be_disabled()
    # after « Ajuster à la largeur » too
    page.get_by_role("button", name="Ajuster à la largeur").click()
    expect(button).to_be_enabled()
    button.click()
    expect(page.locator("#zoom-factor")).to_have_text("100 %")
    assert page.evaluate("Editor.state.page") == 1


def test_ctrl_0_resets_the_zoom_of_the_page_not_of_the_browser(page, server):
    F.open_pdf(page, server, F.turned_page_pdf(), "tournee.pdf", 2)
    page.get_by_role("button", name="Zoom arrière").click()
    expect(page.locator("#zoom-factor")).not_to_have_text("100 %")
    page.locator("#viewer").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+0")
    expect(page.locator("#zoom-factor")).to_have_text("100 %")
    assert page.evaluate("Editor.state.zoom") == 1
    assert page.evaluate("window.devicePixelRatio") == 1


@pytest.mark.parametrize("theme", ["clair", "sombre"])
def test_the_button_overlaps_nothing_and_the_pill_stays_in_the_viewer(page, server, theme):
    F.open_pdf(page, server, F.turned_page_pdf(), "tournee.pdf", 2)
    page.evaluate("t => document.documentElement.dataset.theme = t", theme)
    page.get_by_role("button", name="Zoom avant").click()
    boxes = page.evaluate("""() => [...document.querySelectorAll('#zoom-pill > *')]
        .filter(e => e.offsetParent !== null).map(e => { const r = e.getBoundingClientRect();
          return [e.id || e.className, r.left, r.top, r.right, r.bottom]; })""")
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            apart = a[3] <= b[1] + 0.5 or b[3] <= a[1] + 0.5 or a[4] <= b[2] + 0.5 or b[4] <= a[2] + 0.5
            assert apart, (a, b)
    pill = page.locator("#zoom-pill").bounding_box()
    viewer = page.locator("#viewer").bounding_box()
    assert pill["x"] >= viewer["x"] and pill["x"] + pill["width"] <= viewer["x"] + viewer["width"]
    # one row: the pill keeps the height of its buttons
    assert pill["height"] < 50
    # the icon is drawn in a colour of the theme, visible on the pill
    colour = page.evaluate("getComputedStyle(document.getElementById('btn-zoom-reset')).color")
    background = page.evaluate("getComputedStyle(document.getElementById('zoom-pill')).backgroundColor")
    assert colour != background


def test_the_wheel_zoom_of_finition_still_works_with_the_button(page, server):
    """finition.js clicks the zoom buttons for Ctrl + wheel: the new button changes nothing."""
    F.open_pdf(page, server, F.turned_page_pdf(), "tournee.pdf", 2)
    box = page.locator("#page-image").bounding_box()
    page.mouse.move(box["x"] + 100, box["y"] + 100)
    page.keyboard.down("Control")
    page.mouse.wheel(0, -100)
    page.keyboard.up("Control")
    expect(page.locator("#zoom-factor")).to_have_text("125 %")
    expect(reset(page)).to_be_enabled()
    reset(page).click()
    expect(page.locator("#zoom-factor")).to_have_text("100 %")
