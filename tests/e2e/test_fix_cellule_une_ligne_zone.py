"""Fix « cellule une ligne », the page: the edit zone of a cell of one line shows the width
the engine writes in.

Defect (pilot, 2026-11-28): the engine writes a word added to a cell of one line on the
same line, up to the side of the cell, but the zone on the page kept the width of the old
text: the word typed went to a second line in the zone. Expected: the zone takes the room
of the cell (``room`` of the block, by alignment), the word typed stays on its line, and
the text written is on one line at its size.

(The file is not named as the engine test: two test modules of one basename cannot be
imported in this tree without packages.)
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e07_parcours import analysis, open_block, tool, zone
from test_fix_cellule_une_ligne import GAP, LEFT_TEXT, RIGHT_TEXT, SIZE, X, _written, table_pdf


def _open(page, ui):
    ui.open_bytes(page, "cellule.pdf", table_pdf())
    ui.wait_open(page, "cellule.pdf", 1)
    page.wait_for_function("document.getElementById('page-image').complete")
    tool(page, "Modifier le paragraphe", ui=ui)


def _scale(page) -> float:
    return page.locator("#page-image").bounding_box()["width"] / page.evaluate(
        "Editor.state.doc.pages[Editor.state.page].width")


def _box(page) -> dict:
    """Content box of the zone and the number of lines its text takes."""
    return zone(page).evaluate("""el => {
      const cs = getComputedStyle(el), r = el.getBoundingClientRect();
      const range = document.createRange(); range.selectNodeContents(el);
      const tops = new Set(Array.from(range.getClientRects()).filter(q => q.width > 0.5).map(q => Math.round(q.top)));
      const pad = parseFloat(cs.paddingLeft);
      return { left: r.left + pad, right: r.right - parseFloat(cs.paddingRight), lines: tops.size };
    }""")


def test_a_word_typed_in_a_cell_of_one_line_stays_on_its_line(page, ui):
    _open(page, ui)
    b = next(x for x in analysis(page)["blocks"] if x["text"] == LEFT_TEXT)
    open_block(page, b)
    expect(zone(page)).to_be_visible()
    s, img = _scale(page), page.locator("#page-image").bounding_box()
    box = _box(page)
    # the zone reaches the side of the cell, less the gap of the text on its left
    assert abs(box["left"] - (img["x"] + (X[0] + GAP) * s)) < 2.5, (box, img, s)
    assert abs(box["right"] - (img["x"] + (X[1] - GAP) * s)) < 7.5, (box, img, s)  # the zone keeps its 6 px of slack
    zone(page).click()
    page.keyboard.press("Control+End")
    page.keyboard.type(" connu depuis")
    assert _box(page)["lines"] == 1
    page.get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Paragraphe modifié")
    spans = _written(LEFT_TEXT + " connu depuis")
    assert spans and all(abs(q[4] - SIZE) < 0.01 for q in spans), spans
    assert len({round(q[3]) for q in spans}) == 1 and max(q[2] for q in spans) <= X[1] - GAP + 0.6, spans


def test_the_zone_of_a_cell_grows_to_the_left_when_aligned_right(page, ui):
    _open(page, ui)
    b = next(x for x in analysis(page)["blocks"] if x["text"] == RIGHT_TEXT)
    open_block(page, b)
    expect(zone(page)).to_be_visible()
    s, img = _scale(page), page.locator("#page-image").bounding_box()
    page.get_by_role("button", name="Aligner à droite").click()
    box = _box(page)
    assert abs(box["left"] - (img["x"] + (X[1] + GAP) * s)) < 2.5, (box, img, s)
    assert abs(box["right"] - (img["x"] + (X[2] - GAP) * s)) < 7.5, (box, img, s)  # the zone keeps its 6 px of slack
