"""Step 84: the strip and the proposal in the other states of the page: narrow window, search open,
tool in use, presentation, keyboard, scrolled view, closing during the reading."""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from app.engine import document
from test_e84_avancement import BANNER, RECOGNISE, STRIP, _share, slow_ocr  # noqa: F401
from test_e84_proposition import CARD, LATER, READ, _open, _scan, quick_ocr  # noqa: F401

WHOLE = "e => e.scrollWidth <= e.clientWidth + 1 && e.scrollHeight <= e.clientHeight + 1"


@pytest.mark.parametrize("width", [640, 800, 1280])
def test_the_strip_is_whole_and_the_pills_lie_under_it(quick_ocr, make_page, server, ui, width):  # noqa: F811
    page = make_page(server)
    _open(page, ui, "scan.pdf", _scan(), 2)
    page.locator(CARD).get_by_role("button", name=LATER).click()
    page.set_viewport_size({"width": width, "height": 800})
    ui.command(page, "Texte").click()
    expect(page.locator("#tool-pill")).to_be_visible()
    page.evaluate("EditorOcr.showProgress('Reconnaissance du texte', 120, 1500)")
    strip = page.locator(STRIP)
    assert strip.evaluate(WHOLE), "the share is cut"
    bottom = strip.bounding_box()["y"] + strip.bounding_box()["height"]
    pills = [p.bounding_box() for p in page.locator("#stage > .float.ctx").all() if p.is_visible()]
    assert pills, "precondition: the pill of the tool is shown"
    assert all(p["y"] >= bottom for p in pills)


@pytest.mark.parametrize("width", [640, 1280])
def test_the_proposal_fits_and_the_field_of_the_search_leaves_it_free(quick_ocr, make_page, server, ui, width):  # noqa: F811
    page = make_page(server)
    page.set_viewport_size({"width": width, "height": 800})
    ui.open_bytes(page, "scan.pdf", _scan())
    card = page.locator(CARD)
    expect(card).to_be_visible()
    page.keyboard.press("Control+f")
    page.wait_for_timeout(300)
    box, stage = card.bounding_box(), page.locator("#stage").bounding_box()
    assert box["x"] >= stage["x"] - 1 and box["x"] + box["width"] <= stage["x"] + stage["width"] + 1
    # step 86: the field is in the top bar, nothing opens over the page before a text is typed
    expect(page.locator("#find-input")).to_be_focused()
    field = page.locator(".find-field").bounding_box()
    assert field["y"] + field["height"] <= box["y"]
    expect(page.locator("#find-panel")).to_be_hidden()
    assert page.locator("#page-image").bounding_box()["y"] >= box["y"] + box["height"]


def test_the_keyboard_and_a_scrolled_view(quick_ocr, make_page, server, ui):  # noqa: F811
    page = make_page(server)
    _open(page, ui, "scan.pdf", _scan(5), 5)
    card = page.locator(CARD)
    expect(card).to_be_visible()
    viewer = page.locator("#viewer")
    viewer.evaluate("e => { e.scrollTop = 500; }")
    page.wait_for_timeout(300)
    third = page.locator("#viewer img[alt='Page 2']")
    before = third.bounding_box()["y"]
    card.get_by_role("button", name=READ).focus()
    page.keyboard.press("Tab")
    page.keyboard.press("Tab")  # past the second button
    expect(card.get_by_role("button", name=LATER)).to_be_focused()
    page.keyboard.press("Enter")
    expect(card).to_be_hidden()
    assert abs(third.bounding_box()["y"] - before) <= 1.5, "the view jumped"
    assert page.evaluate("document.activeElement.id") == "viewer"


def test_the_presentation_shows_the_document_alone(quick_ocr, make_page, server, ui):  # noqa: F811
    page = make_page(server)
    _open(page, ui, "scan.pdf", _scan(), 2)
    expect(page.locator(CARD)).to_be_visible()
    page.keyboard.press("F5")
    expect(page.locator(CARD)).to_be_hidden()
    page.keyboard.press("Escape")
    expect(page.locator(CARD)).to_be_visible()


def test_closing_during_the_reading_leaves_a_clean_page(slow_ocr, make_page, server, ui):  # noqa: F811
    page = make_page(server)
    page.on("dialog", lambda d: d.accept())
    _open(page, ui, "scan.pdf", _scan(), 2)
    ui.command(page, RECOGNISE).click()
    expect(page.locator(STRIP)).to_be_visible()
    page.locator("#btn-close").click()
    expect(page.locator("#empty-state")).to_be_visible(timeout=4000)
    expect(page.locator(STRIP)).to_be_hidden()
    page.wait_for_timeout(7500)
    expect(page.locator(BANNER)).to_be_hidden()
    assert document.info() == {"open": False}
    assert not page.locator(".message.error, .message.warning").count()


def test_one_page_read_by_the_correction_of_the_scan_shows_its_share(slow_ocr, make_page, server, ui):  # noqa: F811
    page = make_page(server)
    _open(page, ui, "scan.pdf", _scan(3), 3)
    ui.open_task(page, "Corriger")
    page.evaluate("void EditorOcr.fixAt({page: 1, x: 30, y: 26})")
    expect(page.locator(STRIP)).to_have_text(_share(0, 1))
    expect(page.locator(".message.success").last).to_have_text("1 page reconnue (2).", timeout=20000)
