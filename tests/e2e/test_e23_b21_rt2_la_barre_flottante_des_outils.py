"""Step 23, B21 (RT2 of the hardening notebook): the floating bar of the tools covers the top
of the page at 100 %.

showToolPill (core.js) floats the pill of the tool over the top of the viewer. At 100 %, a
box drawn in the first 60 points of the page lies under the pill of « Cocher » as soon as the
tool is on: a click on the box lands on the pill, and the box can only be ticked after a zoom.

Expected (recipe 23, point 12): with the page opened at 100 % and nothing else done, the box at
the top of the page is not under the pill, and a click on it with « Cocher » finds it.
"""

from __future__ import annotations

from playwright.sync_api import expect

from bandeaux import close_banners
from fixtures import e23_f1_pdfs as f


def test_a_box_at_the_top_of_the_page_is_ticked_with_cocher_at_100(page, ui):
    page.set_viewport_size({"width": 1024, "height": 700})
    ui.open_bytes(page, "haut.pdf", f.top_box_pdf())
    ui.wait_open(page, "haut.pdf", 1)
    page.wait_for_function("document.getElementById('page-image').complete")
    if page.evaluate("Editor.state.zoom") != 1:
        raise RuntimeError("precondition: the page is not shown at 100 %")
    ui.command(page, "Cocher").click()
    expect(page.get_by_role("group", name="Outil Cocher")).to_be_visible()
    close_banners(page)  # « Document ouvert » lies on the box for five seconds (step 85)
    page.wait_for_timeout(200)

    box = page.locator("#page-image").bounding_box()
    (cx, cy), _side = f.TOP_BOX
    s = box["width"] / 595
    x, y = box["x"] + cx * s, box["y"] + cy * s
    covered = page.evaluate("([x, y]) => !!document.elementFromPoint(x, y).closest('#tool-pill')", [x, y])
    assert not covered, f"the box 30 pt from the top of the page ({x:.0f}, {y:.0f}) lies under the pill"
    page.mouse.click(x, y)
    expect(page.locator("#messages")).to_contain_text("Carré trouvé")
    expect(page.locator(".e08c-mark")).to_have_count(1)


def test_a_pill_on_one_row_leaves_the_whole_top_of_the_page_free(page, ui):
    """The pill of a tool on one row (« Corriger le texte ») ends above the first page at 100 %,
    with nothing scrolled: the very top of the page is not under it, and the page does not move
    when the pill shows (B40 of step 09)."""
    ui.open_bytes(page, "haut.pdf", f.top_box_pdf())
    ui.wait_open(page, "haut.pdf", 1)
    page.wait_for_function("document.getElementById('page-image').complete")
    if page.evaluate("Editor.state.zoom") != 1:
        raise RuntimeError("precondition: the page is not shown at 100 %")
    before = page.locator("#page-image").bounding_box()["y"]
    ui.click_command(page, "Corriger le texte")
    pill = page.locator("#tool-pill")
    expect(pill).to_be_visible()
    page.wait_for_timeout(200)
    top = page.locator("#page-image").bounding_box()["y"]
    bottom = pill.bounding_box()
    assert top >= bottom["y"] + bottom["height"], (
        f"the top of the page ({top:.0f}) lies under the pill (bottom {bottom['y'] + bottom['height']:.0f})")
    assert abs(top - before) < 1, f"the page moved from {before:.0f} to {top:.0f} when the pill showed"
