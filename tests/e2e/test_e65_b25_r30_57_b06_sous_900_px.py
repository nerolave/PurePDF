"""Step 65, B25 (recipe point 30, origin 57/B06): under 900 px of width, the preview of
« Numéros et tampons » stays in sight without scrolling.

tampons.js laid the window in two columns from 900 px only (57, point 15): at 899 x 800 the one
column put the preview under the settings, from y 597 to 917 for a part seen down to 708.
Expected: under 900 px too, the whole preview is seen without scrolling the window, and it stays
seen while « Place » and « Taille », the settings it follows, are brought into view.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e02_pdfs as f
from fixtures import e53_pdfs as g
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401

SEEN = """() => {
  const img = document.getElementById('tampons-preview');
  const box = img.closest('.dlg-c');
  const r = img.getBoundingClientRect(), b = box.getBoundingClientRect();
  return {top: r.top, bottom: r.bottom, height: r.height, boxTop: b.top, boxBottom: b.bottom,
    scrollTop: box.scrollTop, viewport: innerHeight};
}"""


def _whole(m):
    return m["top"] >= m["boxTop"] - 0.5 and m["bottom"] <= m["boxBottom"] + 0.5 and m["bottom"] <= m["viewport"]


@pytest.mark.parametrize("width,height", [(899, 800), (760, 700)])
def test_the_preview_of_the_stamps_is_seen_under_900_px(page, ui, width, height):
    page.set_viewport_size({"width": width, "height": height})
    f.open_doc(page, g.long_pdf(3), name="trois.pdf")
    ui.open_task(page, "Ajouter")
    ui.command(page, "Numéros et tampons").click()
    expect(page.locator("#tampons-dialog")).to_be_visible()
    page.wait_for_function("() => { const i = document.getElementById('tampons-preview');"
                           " return !!i.getAttribute('src') && i.complete && i.naturalHeight > 0; }")
    m = page.evaluate(SEEN)
    assert m["height"] > 100, m
    assert m["scrollTop"] == 0, m
    assert _whole(m), f"the preview is not wholly seen without scrolling at {width} x {height}: {m}"
    for field in ("tampons-place", "tampons-size"):
        page.locator("#" + field).scroll_into_view_if_needed()
        expect(page.locator("#" + field)).to_be_in_viewport()
        m = page.evaluate(SEEN)
        assert _whole(m), f"the preview leaves the view when « {field} » is brought in: {m}"
        under = page.evaluate("""(id) => {
          const r = document.getElementById(id).getBoundingClientRect();
          const s = document.querySelector('#tampons-dialog .tampons-side').getBoundingClientRect();
          return r.top >= s.bottom - 0.5 || r.bottom <= s.top + 0.5; }""", field)
        assert under, f"« {field} » brought into view lies under the preview"
