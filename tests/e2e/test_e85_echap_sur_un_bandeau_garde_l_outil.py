"""Step 85, ergonomics: Échap on a banner also quits « Zone à masquer », or releases the painter and
leaves the banner (guide, « Pastilles et messages »: « touche Tab, puis Échap ou Entrée pour le fermer »).

Defect: these two tools read Échap on the document in the capture phase, before the banner that
has the focus. « Zone à masquer » in use: Échap closes the banner and quits the tool too. Painter
loaded: Échap releases the painter and the banner stays. With « Texte », « Cocher » or
« Corriger le texte », the same key closes the banner alone.

Expected: Échap, the focus on a banner, closes that banner and nothing else.
"""

from __future__ import annotations

import test_e24_pinceau_page as h
import test_e51_zone_a_masquer as e51
from playwright.sync_api import expect

BANNER = "#toast-slot .toast:not(.toast-leaving)"


def _escape_on_a_banner(page):
    page.evaluate("document.querySelectorAll('#toast-slot .toast').forEach((b) => b.remove())")
    page.evaluate("Editor.notify('error', 'Une erreur')")
    cross = page.locator(BANNER).locator(".toast-x")
    for _ in range(80):
        page.keyboard.press("Tab")
        if cross.evaluate("x => x === document.activeElement"):
            break
    else:
        raise RuntimeError("Tab never reached the cross of the banner")


def test_escape_on_a_banner_keeps_the_redaction_tool(page, ui):
    h.open_doc(page, ui)
    ui.open_task(page, "Structure")
    e51.start_tool(page)
    _escape_on_a_banner(page)
    if not page.locator("#viewer.cav-drawing").count():
        raise RuntimeError("the tool left before Échap")
    page.keyboard.press("Escape")
    expect(page.locator(BANNER)).to_have_count(0)
    assert page.locator("#viewer.cav-drawing").count() == 1, "Échap on the banner quit the tool"


def test_escape_on_a_banner_keeps_the_painter_loaded(page, ui):
    h.open_doc(page, ui)
    h.tool(page, ui, "Modifier le paragraphe")
    h.open_block(page, 0, "Une phrase")
    h.click_char(page, "bleu", 1)
    h.brush(page).click()
    _escape_on_a_banner(page)
    if h.brush(page).get_attribute("aria-pressed") != "true":
        raise RuntimeError("the painter is not loaded before Échap")
    page.keyboard.press("Escape")
    page.wait_for_timeout(200)
    got = {"painter": h.brush(page).get_attribute("aria-pressed"), "banners": page.locator(BANNER).count()}
    assert got == {"painter": "true", "banners": 0}, got
