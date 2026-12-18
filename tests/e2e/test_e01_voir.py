"""Viewing: thumbnails in order, selection, zoom rendered again at the factor."""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e01_pdfs


def _natural_width(page) -> int:
    page.wait_for_function(
        "() => { const i = document.getElementById('page-image'); return i.complete && i.naturalWidth > 0; }")
    return page.evaluate("document.getElementById('page-image').naturalWidth")


def test_one_thumbnail_per_page_in_order(page, ui):
    ui.open_bytes(page, "trois.pdf", e01_pdfs.multi_page_pdf())
    ui.wait_open(page, "trois.pdf", 3)
    thumbs = page.locator(".thumb")
    expect(thumbs).to_have_count(3)
    assert [thumbs.nth(i).get_attribute("aria-label") for i in range(3)] == ["Page 1", "Page 2", "Page 3"]
    srcs = [thumbs.nth(i).locator("img").get_attribute("src") for i in range(3)]
    assert [s.split("/page/")[1].split(".png")[0] for s in srcs] == ["0", "1", "2"]
    expect(thumbs.nth(0)).to_have_attribute("aria-current", "true")


def test_thumbnail_click_shows_and_selects_page(page, ui):
    ui.open_bytes(page, "trois.pdf", e01_pdfs.multi_page_pdf())
    ui.wait_open(page, "trois.pdf", 3)
    page.get_by_role("button", name="Page 3", exact=True).click()
    expect(page.get_by_role("button", name="Page 3", exact=True)).to_have_attribute("aria-current", "true")
    expect(page.get_by_role("button", name="Page 1", exact=True)).to_have_attribute("aria-current", "false")
    image = page.locator("#page-image")
    expect(image).to_have_attribute("alt", "Page 3")
    assert "/page/2.png" in image.get_attribute("src")
    response = page.request.get(image.evaluate("i => i.src"))
    assert response.ok and response.headers["content-type"] == "image/png"
    assert page.evaluate("Editor.state.page") == 2 and page.evaluate("Editor.state.selection") == [2]


def test_zoom_in_out_and_fit_render_again(page, ui):
    ui.open_bytes(page, "un.pdf", e01_pdfs.simple_pdf())
    ui.wait_open(page, "un.pdf", 1)
    factor = page.locator("#zoom-factor")
    expect(factor).to_have_text("100 %")
    base = _natural_width(page)
    ratio = page.evaluate("window.devicePixelRatio")
    assert abs(base - 595 * ratio) <= 2

    page.get_by_role("button", name="Zoom avant").click()
    expect(factor).to_have_text("125 %")
    assert "zoom=1.25" in page.locator("#page-image").get_attribute("src")
    page.wait_for_timeout(200)
    assert abs(_natural_width(page) - 595 * 1.25 * ratio) <= 2

    page.get_by_role("button", name="Zoom arrière").click()
    page.get_by_role("button", name="Zoom arrière").click()
    expect(factor).to_have_text("75 %")
    page.wait_for_timeout(200)
    assert abs(_natural_width(page) - 595 * 0.75 * ratio) <= 2

    page.get_by_role("button", name="Ajuster à la largeur").click()
    # The width left to the page: the viewer less its padding (read from its style, 24 px each
    # side since step 09) and 2 px, so that no horizontal bar appears.
    available = page.evaluate("""() => { const v = document.getElementById('viewer');
        const s = getComputedStyle(v);
        return v.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight) - 2; }""")
    expected = available / 595
    expect(factor).to_have_text(f"{round(expected * 100)} %")
    page.wait_for_timeout(200)
    assert abs(_natural_width(page) - 595 * expected * ratio) <= 3
    shown = page.locator("#page-image").bounding_box()["width"]
    assert abs(shown - available) <= 2
