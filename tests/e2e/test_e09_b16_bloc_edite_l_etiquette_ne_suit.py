"""Step 09, style pass of lot B1: the tag of the edited block does not follow the zoom of the
page.

Mock-up (state #edition at its zoom of 125 %, the zoom of the target captures B-edition.png and
B-clair-edition.png): the tag "Paragraphe" over the edited block is drawn with the page, 17.5 px
high at 125 % (14 px at 100 %, 28 px at 200 %).
The application: the tag ``.e07-tag`` stays 14 px high in 8.5 px at 100, 125, 150 and 200 %, so
at the zoom of the target captures it is a fifth smaller than in the mock-up.

Expected: at 125 % the tag of the edited block has the height of the mock-up at 125 % (0.75 px
of tolerance).
"""

from __future__ import annotations

import test_e09_captures_aide as aide

_HEIGHT = """(sel) => {
  const el = document.querySelector(sel);
  return el ? Math.round(el.getBoundingClientRect().height * 10) / 10 : null;
}"""


def _on_page(page, x, y):
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * x / 595, box["y"] + box["height"] * y / 842)


def test_tag_of_the_edited_block_follows_the_zoom(page, ui, browser, server):
    page.set_viewport_size({"width": 1440, "height": 900})
    ui.open_bytes(page, "dossier-inscription-2026.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier-inscription-2026.pdf", 6)
    for _ in range(4):
        if page.locator("#zoom-factor").inner_text().strip().startswith("125"):
            break
        page.locator("#btn-zoom-in").click()
        page.wait_for_timeout(500)
    assert page.locator("#zoom-factor").inner_text().strip().startswith("125"), "precondition: zoom of 125 %"
    page.locator('.thumb[data-page="0"] .sheet').click()
    ui.command(page, "Modifier le paragraphe").click()
    page.wait_for_function("document.getElementById('page-image').complete")
    page.wait_for_timeout(300)
    _on_page(page, 200, 150)
    page.wait_for_selector("#panel-slot[role=toolbar]")
    page.mouse.move(1, 300)
    page.wait_for_timeout(300)
    got = page.evaluate(_HEIGHT, ".e07-tag")
    assert got is not None, "precondition: the edited block shows its tag"
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    refused = aide.guard_mockup(context)
    try:
        mock = context.new_page()
        aide.open_mockup(mock, "edition", "clair")
        label = mock.locator("[data-zoom-label]").first.inner_text()
        want = mock.evaluate(_HEIGHT, ".blk.is-edit .blk-tag")
    finally:
        context.close()
    assert not refused, f"the mock-up made requests: {refused}"
    assert label.strip().startswith("125") and want == 17.5, (label, want)
    assert abs(got - want) <= 0.75, (
        f"tag of the edited block at 125 %: {got} px high in the application, {want} px in the mock-up")
