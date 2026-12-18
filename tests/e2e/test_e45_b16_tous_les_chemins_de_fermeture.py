"""Step 45, B16 and its category: however the palette « Teintes du surlignage » closes, the focus is
never left on the body of the page nor on a hidden swatch.

The rule (richtext.js, closePop): a focus inside the palette when it closes goes back to the text being
edited (with its selection) as it was when the palette opened; only Escape puts it on the arrow
« Teinte du surlignage »; a click elsewhere leaves it where that click put it; the palette of another
bar opening closes the first one without taking the focus from the second.

One case per way of closing, each in a case of « Texte » with a first text already written in the PDF:
it reads where the focus is, then that a letter typed lands at the right place, and that Ctrl+Z never
undoes the text already written in the PDF.
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e45_barre_surligne import button, field
from test_e27_pinceau_texte import CASE, arm, bar, lay, objects, open_doc


def _written(page, ui):
    """Opens a document, writes a first text « Premier » in it, then lays a case « Second mot »."""
    open_doc(page, ui)
    arm(page, ui)
    lay(page, 0.2, 0.2, "Premier")
    button(page, "Valider").click()
    expect(page.locator(CASE)).to_have_count(0)
    # precondition, read on the document: the first text is written
    assert [o["settings"]["text"] for o in objects(page)] == ["Premier"]
    case = lay(page, 0.2, 0.5, "Second mot")
    page.keyboard.press("End")
    return case


def _pop(page):
    return bar(page).get_by_role("group", name="Teintes du surlignage")


def _open(page):
    button(page, "Teinte du surlignage").click()
    # precondition: the palette is open, a swatch holds the focus
    expect(_pop(page)).to_be_visible()
    assert page.evaluate("!!document.activeElement.closest('.e45-pop')"), page.evaluate(
        "document.activeElement.outerHTML.slice(0, 80)")


def _focus(page):
    return page.evaluate("""() => { const a = document.activeElement;
      return a === document.body ? 'BODY' : (a.getAttribute('aria-label') || a.tagName) + (a.getClientRects().length ? '' : ' (hidden)'); }""")


def _text(case):
    return field(case).inner_text().replace("​", "").replace("\xa0", " ").rstrip()


def _type_then_undo(page, case, expected_end):
    """A letter typed lands in the field of `case`, then Ctrl+Z leaves the PDF alone."""
    page.keyboard.type("X")
    typed = _text(case)
    page.keyboard.press("Control+z")
    page.wait_for_timeout(800)
    kept = [o["settings"]["text"] for o in objects(page)]
    return typed, kept, typed.endswith(expected_end) and kept == ["Premier"]


def test_second_click_on_the_arrow_gives_the_focus_back_to_the_text(page, ui):
    case = _written(page, ui)
    _open(page)
    button(page, "Teinte du surlignage").click()
    expect(_pop(page)).to_be_hidden()
    where = _focus(page)
    typed, kept, ok = _type_then_undo(page, case, "motX")
    assert where == "Texte à ajouter" and ok, (
        f"palette closed by its arrow: focus on {where!r} (expected the field « Texte à ajouter »), "
        f"field reads {typed!r} (expected ...motX), texts of the PDF after Ctrl+Z = {kept} (expected ['Premier'])")


def test_a_swatch_gives_the_focus_back_to_the_text(page, ui):
    case = _written(page, ui)
    _open(page)
    _pop(page).get_by_role("button", name="Vert").click()
    expect(_pop(page)).to_be_hidden()
    where = _focus(page)
    typed, kept, ok = _type_then_undo(page, case, "motX")
    assert where == "Texte à ajouter" and ok, (
        f"palette closed by a swatch: focus on {where!r} (expected the field « Texte à ajouter »), "
        f"field reads {typed!r} (expected ...motX), texts of the PDF after Ctrl+Z = {kept} (expected ['Premier'])")


def test_escape_puts_the_focus_on_the_arrow_and_a_letter_touches_nothing(page, ui):
    case = _written(page, ui)
    _open(page)
    page.keyboard.press("Escape")
    expect(_pop(page)).to_be_hidden()
    # Escape closes the palette only, never the case
    expect(page.locator(CASE)).to_have_count(1)
    where = _focus(page)
    page.keyboard.type("X")
    on_arrow = _text(case)
    # back in the text, by the mouse: the keys go there again
    field(case).click()
    page.keyboard.press("End")
    typed, kept, ok = _type_then_undo(page, case, "motX")
    assert where == "Teinte du surlignage" and on_arrow == "Second mot" and ok, (
        f"palette closed by Escape: focus on {where!r} (expected the arrow « Teinte du surlignage »), a "
        f"letter typed there left the field {on_arrow!r} (expected 'Second mot'), then back in the field "
        f"it reads {typed!r} (expected ...motX), texts of the PDF after Ctrl+Z = {kept} (expected ['Premier'])")


def test_a_click_elsewhere_leaves_the_focus_where_the_click_put_it(page, ui):
    case = _written(page, ui)
    # a click on Barré, which keeps the focus off itself on mousedown: the focus must not stay on the
    # hidden swatch, it goes back to the text, as after Barré clicked with the palette closed
    _open(page)
    button(page, "Barré").click()
    expect(_pop(page)).to_be_hidden()
    on_strike = _focus(page)
    typed_strike, kept_strike, ok_strike = _type_then_undo(page, case, "motX")
    # a click in the field itself: the focus is where the click put it
    _open(page)
    field(case).click()
    expect(_pop(page)).to_be_hidden()
    page.keyboard.press("End")
    in_field = _focus(page)
    typed, kept, ok = _type_then_undo(page, case, "X")
    assert on_strike == "Texte à ajouter" and ok_strike and in_field == "Texte à ajouter" and ok, (
        f"palette closed by a click on Barré: focus on {on_strike!r}, field {typed_strike!r}, PDF {kept_strike}; "
        f"closed by a click in the field: focus on {in_field!r}, field {typed!r}, PDF {kept} (expected the "
        f"field « Texte à ajouter » each time, the letter X in it, the PDF ['Premier'])")


def test_the_palette_of_another_bar_closes_the_first_without_taking_the_focus(page, ui):
    first = _written(page, ui)
    second = lay(page, 0.2, 0.8, "Autre")
    # precondition: two cases open at once, each with its bar
    expect(page.locator(CASE)).to_have_count(2)
    pops = page.locator(".e45-pop")
    field(first).click()
    page.keyboard.press("End")
    _open(page)
    field(second).click()
    page.keyboard.press("End")
    _open(page)
    shown = pops.evaluate_all("(ps) => ps.filter((p) => !p.hidden).length")
    holder = page.evaluate("document.activeElement.closest('.e45-pop') && "
                           "document.activeElement.closest('.e45-pop').getClientRects().length > 0")
    button(page, "Teinte du surlignage").click()
    where = _focus(page)
    typed, kept, ok = _type_then_undo(page, second, "AutreX")
    assert shown == 1 and holder and where == "Texte à ajouter" and ok, (
        f"palette of the second case opened: {shown} palettes open (expected 1), the focus on a shown "
        f"swatch = {holder}; closed by its arrow, focus on {where!r} (expected the field of the second "
        f"case), it reads {typed!r} (expected ...AutreX), texts of the PDF after Ctrl+Z = {kept} "
        f"(expected ['Premier'])")
