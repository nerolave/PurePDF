"""Step 09, style pass of lot B2: the button « Retirer la marque » of a mark of Cocher is stretched.

Gap: the small cross at the top right corner of a mark placed by the tool Cocher is drawn as a
tall capsule, 16 px wide and 32 px high, twice as high as the mark it belongs to: the base rule
of the buttons (app.css, ``:where(button){...min-height:32px...}``) wins over the height its own
script gives it.

Expected: the round button its script declares (cocher.js, ``.e08c-remove``: ``width: 16px;
height: 16px; border-radius: 8px``), as high as it is wide.
"""

from __future__ import annotations

from fixtures import e02_pdfs as f2
from fixtures import e08_cocher_pdfs as f

SIZE = (1440, 900)


def test_remove_button_of_a_mark_is_as_high_as_it_is_wide(page, ui):
    page.set_viewport_size({"width": SIZE[0], "height": SIZE[1]})
    f2.open_doc(page, f.form_pdf(0), "nature.pdf")
    page.wait_for_function("document.getElementById('page-image').complete")
    ui.command(page, "Cocher").click()
    box = page.locator("#page-image").bounding_box()
    info = page.evaluate("Editor.state.doc.pages[Editor.state.page]")
    scale = box["width"] / info["width"]
    _kind, (cx, cy), side = f.BOXES[0][0]
    page.mouse.click(box["x"] + (cx + side / 2 + 3) * scale, box["y"] + (cy - 2) * scale)
    page.locator(".e08c-mark").first.wait_for(state="visible")
    page.mouse.move(1, 300)
    remove = page.get_by_role("button", name="Retirer la marque").first
    assert remove.is_visible(), "set up: the mark has no button « Retirer la marque »"
    got = remove.bounding_box()
    mark = page.locator(".e08c-mark").first.bounding_box()
    assert abs(got["width"] - got["height"]) <= 1, (
        f"button « Retirer la marque » of a mark of Cocher: {got['width']:.1f} px wide,"
        f" {got['height']:.1f} px high (the mark is {mark['height']:.1f} px high);"
        f" its script declares a round of 16 x 16 px")
