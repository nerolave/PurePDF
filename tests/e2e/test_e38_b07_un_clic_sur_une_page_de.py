"""Step 38, B07: a click on a reading page whose slot holds the layer of the links reaches the page.

Defect: liens.js appended its .e38-layer last in the .page-slot. A press on a reading page makes it
current, and core.js keeps the reading image pressed as the last child of its slot until the page
image has loaded (coverUntilLoaded): with the layer after it, the image moved under the press, and
Chromium dropped the click. Editor.onPageClick then got nothing, on a PDF with links as on one
without (step 12, point 7). Expected: the page becomes current where it is and the click reaches it,
at the point of page 2.
"""

from __future__ import annotations

from pathlib import Path

from fixtures import e38_pdfs


def test_a_click_on_a_reading_page_with_links_reaches_the_page(page, ui, tmp_path: Path):
    path = e38_pdfs.liens_pdf(tmp_path)
    page.evaluate("p => Editor._openPath(p)", str(path))
    ui.wait_open(page, "liens.pdf", e38_pdfs.PAGES)
    page.evaluate("window.__clicks = []; Editor.onPageClick((p) => window.__clicks.push(p))")
    # the top of page 2 in view under page 1, which stays the most visible
    page.locator("#viewer").evaluate("""v => { const s = v.querySelector('.page-slot[data-page="1"]');
      v.scrollTop = s.offsetTop - v.clientHeight * 0.75; }""")
    page.wait_for_timeout(400)
    assert page.evaluate("Editor.state.page") == 0
    # precondition: the slot of page 2 holds the layer of the links, and page 2 is a reading page
    page.wait_for_function("""() => !!document.querySelector('.page-slot[data-page="1"] > .e38-layer')
      && !!document.querySelector('.page-slot[data-page="1"] > .page-read[src]')""")
    box = page.locator('.page-slot[data-page="1"]').bounding_box()
    # a place of page 2 without any link: the click is the page's own
    page.mouse.click(box["x"] + box["width"] * 0.5, box["y"] + 30)
    page.wait_for_function("Editor.state.page === 1")
    page.wait_for_timeout(200)
    clicks = page.evaluate("window.__clicks")
    assert len(clicks) == 1 and clicks[0]["page"] == 1, clicks
