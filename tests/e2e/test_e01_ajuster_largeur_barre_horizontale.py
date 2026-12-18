"""Defect (t3 ergonomics): "Ajuster à la largeur" leaves a horizontal scroll bar when the
vertical scroll bar appears with the new zoom.

Recipe 12: zoom to the width of the viewer. fitWidth() measures viewer.clientWidth before the
zoom; when the page did not overflow vertically before (zoom 25 %) the vertical scroll bar
appears after, takes its width, and the page is then wider than the viewer: a horizontal
scroll bar appears and the right edge of the page is cut.

Expected: after "Ajuster à la largeur", the viewer does not scroll horizontally.

Playwright's headless Chromium hides scroll bars (--hide-scrollbars): this test launches its
own Chromium without that switch, where scroll bars take room as in a Windows window. Not
confirmed in WebView2, which may draw overlay scroll bars.
"""

from __future__ import annotations

import pytest

from playwright.sync_api import expect

from fixtures import e01_pdfs


# B19 no longer shows since step 12 (the pages are blocks of a column): the test is kept, not marked.
def test_fit_width_leaves_no_horizontal_scroll(browser, server, ui, chromium_launcher):
    # the fallback of tests/conftest.py (full Chromium when chrome-headless-shell is blocked)
    real = chromium_launcher(browser.browser_type, ignore_default_args=["--hide-scrollbars"])
    try:
        context = real.new_context(viewport={"width": 1280, "height": 900})
        page = context.new_page()
        page.set_default_timeout(10000)
        page.goto(server.page_url)
        page.wait_for_function("window.Editor && Editor.ready")
        page.evaluate("Editor.ready")

        # Precondition on the decor: scroll bars take room in this browser.
        bar = page.evaluate("""() => { const d = document.createElement('div');
            d.style.cssText = 'width:100px;height:100px;overflow:scroll;position:absolute';
            document.body.appendChild(d); const w = d.offsetWidth - d.clientWidth; d.remove(); return w; }""")
        assert bar > 0, "this Chromium draws overlay scroll bars, the test proves nothing"

        ui.open_bytes(page, "trois pages.pdf", e01_pdfs.multi_page_pdf())
        ui.wait_open(page, "trois pages.pdf", 3)
        for _ in range(3):
            page.get_by_role("button", name="Zoom arrière").click()
        expect(page.locator("#zoom-factor")).to_have_text("25 %")
        # Precondition: at 25 % the page does not overflow the viewer vertically.
        assert page.evaluate("(() => { const v = document.getElementById('viewer');"
                             " return v.scrollHeight <= v.clientHeight; })()")

        page.get_by_role("button", name="Ajuster à la largeur").click()
        expect(page.locator("#zoom-factor")).not_to_have_text("25 %")
        page.wait_for_function("document.getElementById('page-image').complete")

        sizes = page.evaluate("""() => { const v = document.getElementById('viewer');
            return {scrollWidth: v.scrollWidth, clientWidth: v.clientWidth}; }""")
        assert sizes["scrollWidth"] <= sizes["clientWidth"], (
            f"the viewer scrolls horizontally after fit width: {sizes}")
    finally:
        real.close()
