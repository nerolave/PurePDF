"""Defect of the ergonomics pass t5, step 45: after a tint of the highlight chosen with the mouse, the
focus stays on the arrow « Teinte du surlignage », out of the text being edited.

Recette 45, point 1 (the buttons « se commandent au clavier comme leurs voisins ») and the guide
docs/e45_guide.md (« Un clic sur l'une d'elles surligne la sélection de cette couleur » ; « Annuler
(Ctrl+Z) défait l'écriture »). Gras, Italique, Souligné, Barré and Surligné clicked with the mouse leave
the focus in the text: the next key goes there, and Ctrl+Z undoes the style just given. A swatch of the
palette clicked with the mouse puts the focus on the arrow instead. Then the letters typed are lost, and
Ctrl+Z, meant to undo the colour, undoes instead the last operation of the PDF (« Opération annulée :
ajout de texte. »): a text already validated leaves the document while the colour stays.

Expected: after a tint chosen with the mouse, the text being edited keeps the keys: a letter typed lands
in it, and Ctrl+Z undoes the colour, never an operation already written in the PDF.
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e07_parcours import analysis, at, open_case, tool, zone
from test_e45_barre_surligne import GREEN, PINK, button, select_last, styles
from test_e27_pinceau_texte import AREA, CASE, arm, bar, lay, objects, open_doc


def _pick(page, name):
    button(page, "Teinte du surlignage").click()
    bar(page).get_by_role("group", name="Teintes du surlignage").get_by_role("button", name=name).click()


def test_ctrl_z_after_a_tint_chosen_with_the_mouse_undoes_the_tint_in_a_case(page, ui):
    open_doc(page, ui)
    arm(page, ui)
    lay(page, 0.2, 0.2, "Premier")
    button(page, "Valider").click()
    expect(page.locator(CASE)).to_have_count(0)
    # precondition, read on the document: the first text is written
    assert [o["settings"]["text"] for o in objects(page)] == ["Premier"]

    case = lay(page, 0.2, 0.5, "Second mot")
    page.keyboard.press("End")
    select_last(page, 3)
    _pick(page, "Vert")
    # precondition: the tint reached the selection
    assert styles(case) == [["Second ", False, None, False], ["mot", False, GREEN, False]], styles(case)

    page.keyboard.press("Control+z")
    page.wait_for_timeout(800)
    kept = [o["settings"]["text"] for o in objects(page)]
    shown = styles(case) if page.locator(CASE).count() else None
    undone = shown is not None and "".join(s[0] for s in shown) == "Second mot" and all(s[2] is None for s in shown)
    assert kept == ["Premier"] and undone, (
        f"Ctrl+Z right after a tint chosen with the mouse: texts in the PDF = {kept} (expected "
        f"['Premier'], left alone), case shows {shown} (expected the tint undone)")


def test_a_letter_typed_after_a_tint_chosen_with_the_mouse_lands_in_the_line(page, ui):
    open_case(page, ui, "rapport")
    tool(page, "Modifier la ligne", ui=ui)
    ln = next(l for b in analysis(page)["blocks"] for l in b["lines"] if l["text"].startswith("Cette année"))
    page.locator("#page-image").click(position=at(page, ln["display_rect"]))
    expect(zone(page)).to_be_visible()
    zone(page).click()
    page.keyboard.press("End")
    select_last(page, 4)
    _pick(page, "Rose")
    # precondition: the tint reached the selection
    assert styles(zone(page))[-1] == ["dans", False, PINK, False], styles(zone(page))

    page.keyboard.press("ArrowRight")
    page.keyboard.type("Z")
    text = zone(page).inner_text().replace("​", "").replace("\xa0", " ")
    assert text.rstrip().endswith("dansZ"), (
        f"the letter typed after the tint did not reach the line: the line reads {text!r}, the focus is "
        f"on {page.evaluate('document.activeElement.getAttribute(`aria-label`)')!r}")
