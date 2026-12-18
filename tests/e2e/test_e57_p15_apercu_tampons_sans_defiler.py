"""Step 57, point 15 (defect B14 of step 53): in a window of 1280 x 800, the preview of the
window « Numéros et tampons » was under the fold: the settings scrolled (753 px for 638 seen),
and the preview was seen only by half without scrolling.

Expected: at 1280 x 800, the whole preview is seen without scrolling the window, so that it can
be watched while « Place » or « Taille » change.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e02_pdfs as f
from fixtures import e53_pdfs as g
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401

SEEN = """() => {
  const img = document.getElementById('tampons-preview');
  const box = img.closest('.dlg-c');
  const r = img.getBoundingClientRect(), b = box.getBoundingClientRect();
  return {top: r.top, bottom: r.bottom, height: r.height, boxTop: b.top, boxBottom: b.bottom,
    scrollTop: box.scrollTop, viewport: innerHeight,
    place: document.getElementById('tampons-place').getBoundingClientRect().bottom,
    size: document.getElementById('tampons-size').getBoundingClientRect().bottom};
}"""


def test_the_preview_of_the_stamps_is_seen_without_scrolling_at_1280_by_800(page, ui):
    page.set_viewport_size({"width": 1280, "height": 800})
    f.open_doc(page, g.long_pdf(3), name="trois.pdf")
    ui.open_task(page, "Ajouter")
    ui.command(page, "Numéros et tampons").click()
    dialog = page.locator("#tampons-dialog")
    expect(dialog).to_be_visible()
    page.wait_for_function("() => { const i = document.getElementById('tampons-preview');"
                           " return !!i.getAttribute('src') && i.complete && i.naturalHeight > 0; }")
    m = page.evaluate(SEEN)
    assert m["height"] > 100, m
    assert m["scrollTop"] == 0, m
    # the whole image inside the part of the window seen, without scrolling
    assert m["top"] >= m["boxTop"] - 0.5 and m["bottom"] <= m["boxBottom"] + 0.5, m
    assert m["bottom"] <= m["viewport"], m
    # and « Place » and « Taille », the settings the preview follows, are seen with it
    assert m["place"] <= m["boxBottom"] + 0.5 and m["size"] <= m["boxBottom"] + 0.5, m
