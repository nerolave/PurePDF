"""Defect B03 of step 45: point 9 (the format painter copies Barré and Surligné, with the colour) was
not proved for the colour: the source was highlighted in yellow, which is also the colour a highlight
takes by default, so a painter that copied « highlighted » without its colour passed.

Expected: a source highlighted in pink while the colour kept for the session is blue gives its pink
(and its strike) to the target, in a case of « Texte » and towards a line of « Modifier la ligne »; the
PDF read again after « Valider » holds a pink fill under the target and no blue nor yellow one there.
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e07_parcours import analysis, at, open_case, tool, zone
from test_e27_pinceau_texte import CASE, arm, bar, brush, click_char, lay, objects, open_doc
from test_e45_barre_surligne import BLUE, PINK, YELLOW, button, field, fills, select_last, styles

LINE = "Résultats de l'exercice"


def _tint(page, name):
    """Highlight the selection in the colour ``name`` of the palette, which the session keeps."""
    button(page, "Teinte du surlignage").click()
    bar(page).get_by_role("group", name="Teintes du surlignage").get_by_role("button", name=name).click()


def _source(page, fy=0.15):
    """A case « Alpha fort », « fort » struck and highlighted in pink, then « Gamma » highlighted in blue
    in another case: the colour of the session is blue, the source pink."""
    first = lay(page, 0.2, fy, "Alpha fort")
    select_last(page, 4)
    button(page, "Barré").click()
    _tint(page, "Rose")
    other = lay(page, 0.2, fy + 0.1, "Gamma")
    page.keyboard.press("Control+a")
    _tint(page, "Bleu")
    assert styles(other) == [["Gamma", False, BLUE, False]], styles(other)
    assert styles(first) == [["Alpha ", False, None, False], ["fort", True, PINK, False]], styles(first)
    return first, other


def _validate(page, *cases):
    """« Valider » of the panel for each case in turn: it validates the active case alone."""
    for case in cases:
        field(case).click()
        button(page, "Valider").click()
        expect(case).to_have_count(0)


def test_the_painter_gives_the_pink_of_its_source_to_a_word_of_another_case(page, ui):
    open_doc(page, ui)
    arm(page, ui)
    first, other = _source(page)
    second = lay(page, 0.2, 0.5, "Beta mot final")
    click_char(page, field(first), "fort", 1)
    brush(page).click()
    expect(brush(page)).to_have_attribute("aria-pressed", "true")
    click_char(page, field(second), "mot", 1)
    got = styles(second)
    assert got == [["Beta ", False, None, False], ["mot", True, PINK, False], [" final", False, None, False]], got
    _validate(page, second, first, other)
    expect(page.locator(CASE)).to_have_count(0)
    # the PDF read again: « mot » keeps the pink in its key, two pink fills (« fort », « mot »)
    runs = next(o for o in objects(page) if o["settings"]["text"] == "Beta mot final")["settings"]["runs"]
    assert [(r["text"], r.get("strike", False), r.get("highlight")) for r in runs] == [
        ("Beta ", False, None), ("mot", True, PINK), (" final", False, None)], runs
    assert len(fills(PINK)) == 2 and len(fills(BLUE)) == 1 and fills(YELLOW) == [], (fills(PINK), fills(BLUE))


def test_the_painter_gives_the_pink_of_a_case_to_a_word_of_a_line_of_modifier_la_ligne(page, ui):
    open_case(page, ui, "rapport")
    arm(page, ui)
    first, other = _source(page, 0.65)  # below the text of the report, away from the line
    click_char(page, field(first), "fort", 1)
    page.keyboard.press("Control+Shift+C")
    _validate(page, first, other)
    expect(page.locator(CASE)).to_have_count(0)
    pinks = len(fills(PINK))
    tool(page, "Modifier la ligne", ui=ui)
    ln = next(l for b in analysis(page)["blocks"] for l in b["lines"] if l["text"] == LINE)
    page.locator("#page-image").click(position=at(page, ln["display_rect"]))
    expect(zone(page)).to_be_visible()
    click_char(page, zone(page), "exercice", 2)
    page.keyboard.press("Control+Shift+V")
    got = styles(zone(page))
    assert got == [["Résultats de ", False, None, False], ["l'exercice", True, PINK, False]], got
    button(page, "Valider").click()
    expect(page.locator(".message.success").filter(has_text="Ligne modifiée.")).to_have_count(1)
    # the PDF read again: one more pink fill, under « l'exercice » (the word painted), and the line
    # reads that word alone pink and struck (the font copied too splits the rest, not looked at here)
    assert len(fills(PINK)) == pinks + 1, fills(PINK)
    spans = next(l for b in analysis(page)["blocks"] for l in b["lines"] if l["text"] == LINE)["spans"]
    styled = [(s["text"], s.get("strike", False), s.get("highlight")) for s in spans
              if s.get("strike") or s.get("highlight")]
    assert styled == [("l'exercice", True, PINK)], spans
