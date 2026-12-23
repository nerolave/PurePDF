"""Step 76, points 5 and 8: the logo on the home screen and in « À propos », in a page.

It shows sharp (an image of at least twice its size on screen) and hides no button, down to the
smallest window of the editor (640 x 480), where it leaves its place to the recent files."""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from bandeaux import close_banners

SIZES = [(1280, 860), (640, 480)]
# the logo drawn whole inside the window, and the pixels it has for each one on the screen
READ = """(img) => { const r = img.getBoundingClientRect();
  const side = Math.min(r.width, r.height);
  return { side, inside: r.left >= 0 && r.top >= 0 && r.right <= innerWidth && r.bottom <= innerHeight,
           ratio: img.naturalWidth / Math.max(1, side), loaded: img.complete && img.naturalWidth > 0 }; }"""
OVERFLOW = "document.documentElement.scrollWidth > innerWidth || document.documentElement.scrollHeight > innerHeight"


@pytest.fixture
def home(make_server, make_page, tmp_path):
    import pymupdf

    server = make_server()

    def show(size, files=0):
        page = make_page(server)
        for n in range(files):
            path = tmp_path / f"facture {n:02d}.pdf"
            with pymupdf.open() as doc:
                doc.new_page()
                doc.save(path)
            page.evaluate("p => Editor._openPath(p)", str(path))
            page.wait_for_function("Editor.state.doc && Editor.state.doc.name === %r" % path.name)
            page.evaluate("Editor.closeDocument()")
            page.wait_for_function("!document.getElementById('empty-state').hidden")
        page.set_viewport_size({"width": size[0], "height": size[1]})
        return page

    return show


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("files", [0, 6])
def test_the_home_screen_carries_the_logo_and_hides_nothing(home, size, files):
    page = home(size, files)
    logo = page.locator("#empty-state").get_by_role("img", name="PurePDF")
    if files:
        expect(page.locator("#rc-title-recents")).to_be_visible()
    if files and size[1] <= 640:
        expect(logo).to_have_count(0)
    else:
        expect(logo).to_have_count(1)
        page.wait_for_function("document.querySelector('.empty-logo').naturalWidth > 0")
        seen = logo.evaluate(READ)
        assert seen["inside"] and seen["side"] >= 56 and seen["ratio"] >= 2, seen
    assert not page.evaluate(OVERFLOW)
    close_banners(page)  # step 85: the messages of the openings lie over the home screen for some seconds
    for button in ("#btn-open-empty", "#btn-new-empty"):
        box = page.locator(button).bounding_box()
        assert box["y"] >= 0 and box["y"] + box["height"] <= size[1], (button, box)
        assert page.locator(button).evaluate(
            "b => { const r = b.getBoundingClientRect();"
            " return b.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)); }"), button


@pytest.mark.parametrize("size", SIZES)
def test_about_opens_on_the_logo(home, size):
    page = home(size)
    page.evaluate("document.getElementById('btn-about').click()")
    logo = page.locator("#panel-slot .about-logo")
    expect(logo).to_be_visible()
    expect(logo).to_have_attribute("alt", "PurePDF")
    page.wait_for_function("document.querySelector('.about-logo').naturalWidth > 0")
    seen = logo.evaluate(READ)
    assert seen["loaded"] and seen["side"] >= 64 and seen["ratio"] >= 2, seen
    expect(page.locator("#about-current-version")).to_have_count(1)
    assert logo.evaluate("i => i === i.parentElement.firstElementChild")
    assert not page.evaluate(OVERFLOW)
