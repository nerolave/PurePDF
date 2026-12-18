"""Defect (t4 ergonomics, step 53): after a refusal of the pose, the focus leaves the window
« Numéros et tampons » for the body of the page.

Keyboard alone: « Texte libre » chosen with no text, Tab to « Valider », Entrée. The engine
refuses (« Écrivez le texte du tampon, sur une seule ligne, en 200 caractères au plus. »), but
« Valider », which had the focus, is disabled during the request (working(true) of tampons.js),
so the focus falls on <body>, outside the open dialog: a screen reader user hears nothing of
where he is, and the next Tab starts again from the close button.

Expected (prompt of the pass, ergonomics: « le focus ne se perd pas ... après un refus »): the
focus stays in the window, on the field to correct or on « Valider ».
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e02_pdfs as f
from fixtures import e53_pdfs as g



class Precondition(Exception):
    """A precondition of the test failed: never the AssertionError the xfail of B13 expects."""


def _require(check, why: str) -> None:
    try:
        ok = check()
    except AssertionError as e:
        raise Precondition(f"{why}: {e}") from e
    if ok is False:
        raise Precondition(why)


IN_DIALOG = "() => !!(document.activeElement && document.activeElement.closest('#tampons-dialog'))"


def test_the_focus_stays_in_the_window_after_a_refused_pose(page, ui):
    f.open_doc(page, g.long_pdf(3), name="trois.pdf")
    ui.open_task(page, "Ajouter")
    ui.command(page, "Numéros et tampons").click()
    dialog = page.locator("#tampons-dialog")
    _require(lambda: expect(dialog).to_be_visible(), "the window is open")
    dialog.get_by_label("Contenu").select_option(label="Texte libre")
    ok = dialog.get_by_role("button", name="Valider", exact=True)
    ok.focus()
    # precondition: the focus is on « Valider », inside the window, before the gesture
    _require(lambda: page.evaluate("() => document.activeElement.textContent") == "Valider", "focus on Valider")
    _require(lambda: page.evaluate(IN_DIALOG), "focus inside the window")
    with page.expect_response(lambda r: r.url.endswith("/api/tampons/stamp")):
        page.keyboard.press("Enter")
    error = dialog.locator("#tampons-error")
    _require(lambda: expect(error).to_have_text(
        "Écrivez le texte du tampon, sur une seule ligne, en 200 caractères au plus."), "the refusal is shown")
    _require(lambda: expect(dialog).to_be_visible(), "the window stays open")
    active = page.evaluate("() => document.activeElement.tagName")
    assert page.evaluate(IN_DIALOG), f"focus on {active}, outside the window"
