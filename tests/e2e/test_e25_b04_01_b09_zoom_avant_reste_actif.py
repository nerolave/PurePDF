"""Step 25, B04 (01/B09): « Zoom avant » stays enabled at 800 % and does nothing.

Defect: the zoom buttons were disabled only without a document (core.js renderHeader): at 800 %,
the last step, « Zoom avant » stayed enabled and a click on it did nothing; « Zoom arrière » at
25 %, the first step, likewise.

Expected: a zoom button is disabled when it has no step left in its direction, and enabled
again as soon as it has one.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e01_pdfs


def test_each_zoom_button_is_disabled_at_its_bound(page, ui):
    ui.open_bytes(page, "simple.pdf", e01_pdfs.simple_pdf())
    ui.wait_open(page, "simple.pdf", 1)
    zoom_in = page.get_by_role("button", name="Zoom avant", exact=True)
    zoom_out = page.get_by_role("button", name="Zoom arrière", exact=True)
    factor = page.get_by_label("Facteur de zoom", exact=True)
    expect(zoom_in).to_be_enabled()
    expect(zoom_out).to_be_enabled()

    for _ in range(12):
        if factor.inner_text().strip() == "800 %":
            break
        zoom_in.click()
    if factor.inner_text().strip() != "800 %":
        raise RuntimeError(f"the zoom did not reach 800 %: {factor.inner_text()}")
    expect(zoom_in).to_be_disabled()
    expect(zoom_out).to_be_enabled()

    zoom_out.click()
    expect(factor).to_have_text("600 %")
    expect(zoom_in).to_be_enabled()

    for _ in range(12):
        if factor.inner_text().strip() == "25 %":
            break
        zoom_out.click()
    if factor.inner_text().strip() != "25 %":
        raise RuntimeError(f"the zoom did not reach 25 %: {factor.inner_text()}")
    expect(zoom_out).to_be_disabled()
    expect(zoom_in).to_be_enabled()
