"""B07: « Taille » changes the whole block, not the selected word.

Recette 07, point 9: police, taille, gras, italique, souligné et couleur
s'appliquent à la sélection de la zone, ou à tout le bloc sans sélection.
A user selects a word in the editing zone (double click), clicks the « Taille »
field of the bar and types 20: the click moves the focus into the number field,
which empties the selection of the zone, so the new size was applied to every
passage of the paragraph.
Expected: every control of the bar acts on the selection the zone had when it was
left (Taille, Police, Couleur); the rule « whole block » holds only when the zone
had no selection at all.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e07_pdfs

STYLE_OF = """([word, prop]) => {
  const z = document.querySelector('[role=textbox][aria-label="Paragraphe à modifier"]');
  const w = document.createTreeWalker(z, NodeFilter.SHOW_TEXT);
  for (let n = w.nextNode(); n; n = w.nextNode()) {
    if (n.data.includes(word)) return getComputedStyle(n.parentElement)[prop];
  }
  return null;
}"""


def _at(page, rect):
    box = page.locator("#page-image").bounding_box()
    s = box["width"] / page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    return {"x": (rect[0] + rect[2]) / 2 * s, "y": (rect[1] + rect[3]) / 2 * s}


def _open(page, ui):
    ui.open_bytes(page, "rapport.pdf", e07_pdfs.CASES["rapport"]["build"]())
    ui.wait_open(page, "rapport.pdf", 1)
    page.wait_for_function("document.getElementById('page-image').complete")
    blocks = page.evaluate("Editor.api('/api/richtext/analyze', {json: {page: Editor.state.page}})")["blocks"]
    mixed = next(b for b in blocks if "passage rouge" in b["text"])
    tool = ui.command(page, "Modifier le paragraphe")
    tool.click()
    expect(tool).to_have_attribute("aria-pressed", "true")
    page.locator("#page-image").click(position=_at(page, mixed["display_rect"]))
    zone = page.get_by_role("textbox", name="Paragraphe à modifier")
    expect(zone).to_be_visible()
    scale = page.evaluate("document.getElementById('page-image').getBoundingClientRect().width / "
                          "Editor.state.doc.pages[0].width")
    return zone, scale, page.get_by_role("toolbar", name="Mise en forme du texte")


def _size(page, word):
    return float(page.evaluate(STYLE_OF, [word, "fontSize"])[:-2])


def _select_ce(page, zone):
    zone.get_by_text("Ce paragraphe mêle", exact=False).dblclick(position={"x": 4, "y": 4})
    assert page.evaluate("getSelection().toString()").strip() == "Ce"


def test_size_applies_to_the_selected_word_only(page, ui):
    zone, scale, bar = _open(page, ui)
    _select_ce(page, zone)
    assert abs(_size(page, "passage rouge") - 11 * scale) < 0.2

    size = bar.get_by_label("Taille")
    size.click()
    size.fill("20")
    page.wait_for_timeout(200)

    rest = _size(page, "passage rouge")
    assert abs(rest - 11 * scale) < 0.2, (
        f"« passage rouge » (not selected) went from {11 * scale:.1f} px to {rest:.1f} px: "
        "the size typed in « Taille » was applied to the whole paragraph, not to the selected word")
    assert abs(_size(page, "Ce") - 20 * scale) < 0.2
    # a second value typed in the field still reaches the same word only
    size.fill("16")
    page.wait_for_timeout(200)
    assert abs(_size(page, "Ce") - 16 * scale) < 0.2
    assert abs(_size(page, "passage rouge") - 11 * scale) < 0.2


@pytest.mark.parametrize("control", ["Police", "Couleur"])
def test_font_and_colour_apply_to_the_selected_word_only(page, ui, control):
    zone, _scale, bar = _open(page, ui)
    _select_ce(page, zone)
    field = bar.get_by_label(control)
    if control == "Police":
        field.click()
        field.select_option(label="Courier")
        prop, other = "fontFamily", "Times"
    else:
        field.focus()
        field.fill("#00aa00")
        prop, other = "color", "rgb(0, 0, 0)"
    page.wait_for_timeout(200)
    ce = page.evaluate(STYLE_OF, ["Ce", prop])
    rest = page.evaluate(STYLE_OF, [", un ", prop])
    assert other in rest, f"{control} reached the rest of the paragraph: {rest}"
    assert other not in ce, f"{control} did not reach the selected word: {ce}"


def test_without_selection_the_size_applies_to_the_whole_block(page, ui):
    zone, scale, bar = _open(page, ui)
    zone.get_by_text("Ce paragraphe mêle", exact=False).click(position={"x": 4, "y": 4})
    assert page.evaluate("getSelection().toString()") == ""
    size = bar.get_by_label("Taille")
    size.click()
    size.fill("14")
    page.wait_for_timeout(200)
    for word in ("Ce", "passage rouge", "ordinaire"):
        assert abs(_size(page, word) - 14 * scale) < 0.2, word


def test_line_height_applies_to_the_block_and_keeps_the_selection(page, ui):
    zone, scale, bar = _open(page, ui)
    _select_ce(page, zone)
    lh = bar.get_by_label("Interligne")
    lh.click()
    lh.fill("2")
    page.wait_for_timeout(200)
    assert zone.evaluate("e => e.style.lineHeight") == "2"
    size = bar.get_by_label("Taille")
    size.click()
    size.fill("20")
    page.wait_for_timeout(200)
    assert abs(_size(page, "Ce") - 20 * scale) < 0.2
    assert abs(_size(page, "passage rouge") - 11 * scale) < 0.2
