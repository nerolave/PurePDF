"""Step 25, B67 (12/B02): after « Ajuster à la largeur » on a portrait page, a horizontal bar stays
when another page of the document is wider.

Report: with the mixed PDF of test_e12_defilement (A4, landscape, A4 turned, A5, Letter) at
1440 x 900, page 1 (A4) current, « Ajuster à la largeur » leaves scrollWidth 1238 for a
clientWidth of 908: page 2, landscape, runs past the right edge, hence a horizontal bar.
The entry says it itself: point 9 of recipe 12 (no horizontal bar for the current page) holds.
Marked « non vérifié » by the sort of step 23: replayed here.

What this test holds, on the code of departure: the current page fits the width of the viewer,
centred, nothing of it out of view; and the bar left is the only way to the right part of the
wider page 2, which is never cut (its whole width can be scrolled into view).
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e12_defilement import MIXED, mixed_pdf

_READ = """() => {
  const v = document.getElementById('viewer');
  const r = v.getBoundingClientRect();
  const left = r.left + v.clientLeft, right = left + v.clientWidth;
  const slot = (i) => document.querySelector('.page-slot[data-page="' + i + '"]').getBoundingClientRect();
  const one = slot(0), two = slot(1);
  return {left, right, scroll: v.scrollLeft, max: v.scrollWidth - v.clientWidth,
          one: [one.left, one.right], two: [two.left, two.right]};
}"""


def test_fit_width_fits_the_current_page_and_keeps_the_wider_page_reachable(page, ui):
    page.set_viewport_size({"width": 1440, "height": 900})
    ui.open_bytes(page, "melange.pdf", mixed_pdf())
    ui.wait_open(page, "melange.pdf", len(MIXED))
    page.wait_for_function("document.getElementById('page-image').complete")
    if page.evaluate("Editor.state.page") != 0:
        raise RuntimeError("page 1 is not the current page")
    page.get_by_role("button", name="Ajuster à la largeur").click()
    expect(page.get_by_label("Facteur de zoom", exact=True)).not_to_have_text("100 %")
    page.wait_for_timeout(300)
    got = page.evaluate(_READ)
    # the current page: within the viewer, centred, with the scroll at its start
    assert got["scroll"] == 0, got
    assert got["one"][0] >= got["left"] - 0.5 and got["one"][1] <= got["right"] + 0.5, got
    assert abs((got["one"][0] - got["left"]) - (got["right"] - got["one"][1])) <= 2, got
    # page 2 is wider than the viewer: the bar is what brings its right part into view
    if got["two"][1] - got["two"][0] <= got["right"] - got["left"]:
        raise RuntimeError(f"page 2 is not wider than the viewer: {got}")
    page.evaluate("document.getElementById('viewer').scrollLeft = 1e6")
    end = page.evaluate(_READ)
    assert end["two"][1] <= end["right"] + 0.5, f"the right edge of page 2 cannot be reached: {end}"
