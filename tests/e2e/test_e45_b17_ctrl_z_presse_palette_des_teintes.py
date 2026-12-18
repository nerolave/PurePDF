"""Defect B17 of step 45 (ergonomics pass t7): Ctrl+Z pressed while the palette « Teintes du surlignage »
is open undoes the last operation of the PDF (a text already validated leaves the document), not the
fill just given in the case.

Path of a mouse user: in a case of « Texte », select a word, click « Surligné » (yellow), then click the
arrow « Teinte du surlignage » to change the tint, then change one's mind and press Ctrl+Z. The palette
gave the focus to a swatch (a button, not a typing control), so the Ctrl+Z went to the history of the
document (core.js, overlay.js): « Opération annulée : ajout de texte. », the first text validated before
was gone, while the fill of the case stayed. Same harm with the focus on « Gras » reached by Tab, and
with Ctrl+Y (an operation undone before came back into the PDF under the case being typed).

Expected (guide docs/e45_guide.md, « Annuler (Ctrl+Z) défait l'écriture », and B14): while a case of
« Texte » is being typed, Ctrl+Z and Ctrl+Y pressed on a button of its panel « Mise en forme » travel
the history of the case, never the history of the PDF.
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e45_barre_surligne import YELLOW, button, select_last, styles
from test_e27_pinceau_texte import CASE, arm, bar, lay, objects, open_doc


def _texts(page):
    return [o["settings"]["text"] for o in objects(page)]


def _first_written(page, ui):
    open_doc(page, ui)
    arm(page, ui)
    lay(page, 0.2, 0.2, "Premier")
    button(page, "Valider").click()
    expect(page.locator(CASE)).to_have_count(0)
    # precondition, read on the document: the first text is written
    if _texts(page) != ["Premier"]:
        raise RuntimeError(f"precondition: the first text is not written: {_texts(page)}")


def _tab_to(page, name):
    """The focus walked by Tab from the field of the case to the button `name` of the panel."""
    for _ in range(60):
        page.keyboard.press("Tab")
        if page.evaluate(
                "(n) => { const a = document.activeElement; return a.tagName === 'BUTTON' && "
                "a.getAttribute('aria-label') === n && !!a.closest('#panel-slot'); }", name):
            return
    raise RuntimeError(f"precondition: Tab never reached the button {name!r} of the panel")


def _open_palette(page):
    button(page, "Teinte du surlignage").click()
    expect(bar(page).get_by_role("group", name="Teintes du surlignage")).to_be_visible()
    # precondition: the palette is open, a swatch holds the focus
    if not page.evaluate("!!document.activeElement.closest('.e45-pop')"):
        raise RuntimeError("precondition: no swatch of the palette holds the focus")


def _last_message(page):
    return page.locator(".message").all_inner_texts()[-1:]


def test_ctrl_z_with_the_palette_open_leaves_the_pdf_alone(page, ui):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    _first_written(page, ui)

    case = lay(page, 0.2, 0.5, "Un deux trois")
    page.keyboard.press("End")
    select_last(page, 5)
    button(page, "Surligné").click()
    # precondition: the fill reached the selection
    if styles(case) != [["Un deux ", False, None, False], ["trois", False, YELLOW, False]]:
        raise RuntimeError(f"precondition: the fill did not reach the selection: {styles(case)}")
    _open_palette(page)

    page.keyboard.press("Control+z")
    page.wait_for_timeout(800)
    kept = _texts(page)
    assert kept == ["Premier"] and not errors, (
        f"Ctrl+Z with the palette open: texts of the PDF = {kept} (expected ['Premier'], left alone), "
        f"last message {_last_message(page)}, page errors {errors}")
    shown = styles(case) if page.locator(CASE).count() else None
    assert shown == [["Un deux trois", False, None, False]], (
        f"Ctrl+Z with the palette open: the case shows {shown} (expected its text kept, the fill undone)")


def test_ctrl_z_on_gras_reached_by_tab_leaves_the_pdf_alone(page, ui):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    _first_written(page, ui)

    lay(page, 0.2, 0.5, "Un deux trois")
    _tab_to(page, "Gras")

    page.keyboard.press("Control+z")
    page.wait_for_timeout(800)
    kept = _texts(page)
    assert kept == ["Premier"] and not errors, (
        f"Ctrl+Z on « Gras » reached by Tab: texts of the PDF = {kept} (expected ['Premier'], left alone), "
        f"last message {_last_message(page)}, page errors {errors}")
    assert page.locator(CASE).count() == 1, "Ctrl+Z on « Gras » closed the case being typed"


def _first_undone(page, ui):
    """« Premier » written then undone: the PDF holds no text, « Rétablir » would bring it back."""
    _first_written(page, ui)
    # Precondition only: the key pressed while the page still settles after the validation is lost now
    # and then (the proof of step 52 fell on it once, main 2 runs of 3 on 2026-12-01). Pressed again,
    # three times at most, only while nothing was undone yet.
    for _ in range(3):
        page.keyboard.press("Control+z")
        try:
            expect(page.locator("#btn-redo")).to_be_enabled(timeout=2000)
            break
        except AssertionError:
            if _texts(page) == []:
                break
    expect(page.locator("#btn-redo")).to_be_enabled()
    if _texts(page) != []:
        raise RuntimeError(f"precondition: the first text is not undone: {_texts(page)}")


def test_ctrl_y_on_gras_reached_by_tab_leaves_the_pdf_alone(page, ui):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    _first_undone(page, ui)

    lay(page, 0.2, 0.5, "Un deux trois")
    _tab_to(page, "Gras")

    page.keyboard.press("Control+y")
    page.wait_for_timeout(800)
    kept = _texts(page)
    assert kept == [] and not errors, (
        f"Ctrl+Y on « Gras » reached by Tab: texts of the PDF = {kept} (expected [], left alone), "
        f"last message {_last_message(page)}, page errors {errors}")
    assert page.locator(CASE).count() == 1, "Ctrl+Y on « Gras » closed the case being typed"


def test_ctrl_y_with_the_palette_open_redoes_in_the_case_alone(page, ui):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    _first_undone(page, ui)

    case = lay(page, 0.2, 0.5, "Un deux trois")
    page.keyboard.press("End")
    select_last(page, 5)
    button(page, "Surligné").click()
    page.keyboard.press("Control+z")  # in the field: the fill is undone in the case
    if styles(case) != [["Un deux trois", False, None, False]]:
        raise RuntimeError(f"precondition: Ctrl+Z in the field did not undo the fill: {styles(case)}")
    _open_palette(page)

    page.keyboard.press("Control+y")
    page.wait_for_timeout(800)
    kept = _texts(page)
    assert kept == [] and not errors, (
        f"Ctrl+Y with the palette open: texts of the PDF = {kept} (expected [], left alone), "
        f"last message {_last_message(page)}, page errors {errors}")
    shown = styles(case) if page.locator(CASE).count() else None
    assert shown == [["Un deux ", False, None, False], ["trois", False, YELLOW, False]], (
        f"Ctrl+Y with the palette open: the case shows {shown} (expected the fill redone)")
