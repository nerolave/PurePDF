"""Defect of the ergonomics pass t6, step 45: the palette « Teintes du surlignage » closed by a second
click on its arrow « Teinte du surlignage » leaves the focus nowhere (on the body of the page).

The fix of B14 gives the focus and the selection back to the text being edited when a tint is chosen;
only Escape is meant to put the focus on the arrow. A user who opens the palette with the mouse, then
changes their mind and clicks the arrow again to close it, loses the keyboard: the palette had moved the
focus onto a swatch, the swatch is hidden, and the arrow keeps the focus off itself on mousedown. A letter
typed then goes nowhere, and Ctrl+Z in a case of « Texte » undoes the last operation of the PDF
(« Opération annulée : ajout de texte. ») instead of anything in the case: the B14 symptom by another
path.

Expected: once the palette is closed by its arrow, the text being edited keeps the keys, as after a tint
chosen or a click on Barré: a letter typed lands in it, and Ctrl+Z never undoes an operation already
written in the PDF.
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e07_parcours import analysis, at, open_case, tool, zone
from test_e45_barre_surligne import button, field, select_last
from test_e27_pinceau_texte import CASE, arm, bar, lay, objects, open_doc


def _open_then_close_by_the_arrow(page):
    more = button(page, "Teinte du surlignage")
    pop = bar(page).get_by_role("group", name="Teintes du surlignage")
    more.click()
    # precondition: the palette is open
    expect(pop).to_be_visible()
    more.click()
    # precondition: the second click on the arrow closed it
    expect(pop).to_be_hidden()


def test_ctrl_z_after_the_palette_closed_by_its_arrow_leaves_the_pdf_alone_in_a_case(page, ui):
    open_doc(page, ui)
    arm(page, ui)
    lay(page, 0.2, 0.2, "Premier")
    button(page, "Valider").click()
    expect(page.locator(CASE)).to_have_count(0)
    # precondition, read on the document: the first text is written
    assert [o["settings"]["text"] for o in objects(page)] == ["Premier"]

    case = lay(page, 0.2, 0.5, "Second mot")
    page.keyboard.press("End")
    _open_then_close_by_the_arrow(page)

    page.keyboard.type("X")
    typed = field(case).inner_text().replace("​", "").replace("\xa0", " ")
    page.keyboard.press("Control+z")
    page.wait_for_timeout(800)
    kept = [o["settings"]["text"] for o in objects(page)]
    assert typed.rstrip().endswith("motX") and kept == ["Premier"], (
        f"after the palette closed by its arrow: the case reads {typed!r} (expected the letter X typed in "
        f"it), then Ctrl+Z leaves the texts of the PDF = {kept} (expected ['Premier'], left alone); the "
        f"focus is on {page.evaluate('document.activeElement.tagName')!r}")


def test_a_letter_typed_after_the_palette_closed_by_its_arrow_lands_in_the_line(page, ui):
    open_case(page, ui, "rapport")
    tool(page, "Modifier la ligne", ui=ui)
    ln = next(l for b in analysis(page)["blocks"] for l in b["lines"] if l["text"].startswith("Cette année"))
    page.locator("#page-image").click(position=at(page, ln["display_rect"]))
    expect(zone(page)).to_be_visible()
    zone(page).click()
    page.keyboard.press("End")
    select_last(page, 4)
    _open_then_close_by_the_arrow(page)

    page.keyboard.press("ArrowRight")
    page.keyboard.type("Z")
    text = zone(page).inner_text().replace("​", "").replace("\xa0", " ")
    assert text.rstrip().endswith("dansZ"), (
        f"the letter typed after the palette closed by its arrow did not reach the line: the line reads "
        f"{text!r}, the focus is on {page.evaluate('document.activeElement.tagName')!r}")
