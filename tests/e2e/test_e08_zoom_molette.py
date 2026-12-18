"""Step 08, point 15 bis in Chromium: Ctrl + mouse wheel on the displayed page zooms it.

One step per notch, the steps and bounds of the "+" and "−" buttons; the point under
the mouse stays there when the scrolling allows it; the interface itself never
zooms (the wheel event is cancelled with Ctrl); without Ctrl, the wheel scrolls.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e02_pdfs as f2
from fixtures import e08_pdfs as f

STEPS = [0.25, 0.5, 0.75, 1, 1.25, 1.5, 2, 3, 4, 6, 8]   # ZOOM_STEPS of core.js


def _open(page):
    f2.open_doc(page, f.named_pages_pdf(2), "lettres.pdf")
    expect(page.locator("#page-image")).to_be_visible()


def _factor(page) -> str:
    return page.locator("#zoom-factor").text_content()


def _ctrl_wheel(page, x, y, dy):
    page.mouse.move(x, y)
    page.keyboard.down("Control")
    page.mouse.wheel(0, dy)
    page.keyboard.up("Control")


def _image_point(page, fx, fy):
    box = page.locator("#page-image").bounding_box()
    return box["x"] + box["width"] * fx, box["y"] + box["height"] * fy


def test_ctrl_wheel_zooms_by_the_steps_of_the_buttons_within_their_bounds(page):
    _open(page)
    ratio = page.evaluate("devicePixelRatio")
    bar = page.locator("#toolbar, header").first.bounding_box()
    x, y = _image_point(page, 0.5, 0.3)
    _ctrl_wheel(page, x, y, -100)
    expect(page.locator("#zoom-factor")).to_have_text("125 %")
    _ctrl_wheel(page, x, y, 100)
    _ctrl_wheel(page, x, y, 100)
    expect(page.locator("#zoom-factor")).to_have_text("75 %")
    # the same factors as the buttons
    page.get_by_role("button", name="Zoom avant").click()
    expect(page.locator("#zoom-factor")).to_have_text("100 %")
    # bounded as the buttons: never under 25 %, never over 800 %
    for _ in range(len(STEPS) + 2):
        _ctrl_wheel(page, *_image_point(page, 0.5, 0.5), 100)
    expect(page.locator("#zoom-factor")).to_have_text("25 %")
    # at the bound the button has no step left: disabled (step 25, 01/B09)
    expect(page.get_by_role("button", name="Zoom arrière")).to_be_disabled()
    expect(page.locator("#zoom-factor")).to_have_text("25 %")
    for _ in range(len(STEPS) + 2):
        _ctrl_wheel(page, 700, 400, -100)
    expect(page.locator("#zoom-factor")).to_have_text("800 %")
    # the interface did not zoom
    assert page.evaluate("devicePixelRatio") == ratio
    assert page.locator("#toolbar, header").first.bounding_box() == bar


def test_the_point_under_the_mouse_stays_under_the_mouse(page):
    _open(page)
    page.get_by_role("button", name="Zoom avant").click()
    page.get_by_role("button", name="Zoom avant").click()
    expect(page.locator("#zoom-factor")).to_have_text("150 %")
    # a point well inside the page, so that the scrolling can keep it
    x, y = _image_point(page, 0.6, 0.4)
    for expected in ("200 %", "300 %"):
        _ctrl_wheel(page, x, y, -100)
        expect(page.locator("#zoom-factor")).to_have_text(expected)
        nx, ny = _image_point(page, 0.6, 0.4)
        assert abs(nx - x) <= 3 and abs(ny - y) <= 3, (x, y, nx, ny)
    _ctrl_wheel(page, x, y, 100)
    expect(page.locator("#zoom-factor")).to_have_text("200 %")
    nx, ny = _image_point(page, 0.6, 0.4)
    assert abs(nx - x) <= 3 and abs(ny - y) <= 3, (x, y, nx, ny)


def test_the_wheel_event_is_cancelled_with_ctrl_and_scrolls_without(page):
    _open(page)
    page.get_by_role("button", name="Zoom avant").click()
    page.get_by_role("button", name="Zoom avant").click()
    page.evaluate("""() => { window.e08Wheel = [];
      window.addEventListener('wheel', (e) => window.e08Wheel.push([e.ctrlKey, e.defaultPrevented])); }""")
    x, y = _image_point(page, 0.5, 0.3)
    _ctrl_wheel(page, x, y, -100)
    expect(page.locator("#zoom-factor")).to_have_text("200 %")
    top = page.evaluate("document.getElementById('viewer').scrollTop")
    page.mouse.move(x, y)
    page.mouse.wheel(0, 200)
    page.wait_for_function("(t) => document.getElementById('viewer').scrollTop > t", arg=top)
    expect(page.locator("#zoom-factor")).to_have_text("200 %")
    assert page.evaluate("window.e08Wheel") == [[True, True], [False, False]]
    # Ctrl + wheel out of the page: cancelled too, nothing zooms
    bar = page.get_by_role("button", name="Ouvrir", exact=True).bounding_box()
    _ctrl_wheel(page, bar["x"] + 5, bar["y"] + 5, -100)
    page.wait_for_function("window.e08Wheel.length === 3")
    assert page.evaluate("window.e08Wheel[2]") == [True, True]
    expect(page.locator("#zoom-factor")).to_have_text("200 %")
