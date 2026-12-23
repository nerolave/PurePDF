"""Step 85, ergonomics: the wheel over a banner scrolls nothing (recipe point 3, comfort).

Defect: the mouse rests in the middle of the top of the page area while the user scrolls the
document; a message comes and its banner appears under the mouse. The wheel then does nothing (a
banner is not in #viewer, the scroller), and the banner, held by the mouse, never leaves: the
document stays blocked until the user finds that the mouse must be moved. The bubble of before
step 85 let the wheel through (pointer-events none).

Expected: the wheel over a banner scrolls the document as it does beside the banner.
"""

from __future__ import annotations

import test_e09_captures_aide as aide

TOP = "document.getElementById('viewer').scrollTop"
BANNER = "#toast-slot .toast:not(.toast-leaving)"


def _wheel(page) -> float:
    before = page.evaluate(TOP)
    page.mouse.wheel(0, 200)
    page.wait_for_timeout(400)
    return page.evaluate(TOP) - before


def test_the_wheel_over_a_banner_scrolls_the_document(page, ui):
    ui.open_bytes(page, "dossier.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier.pdf", 6)
    page.wait_for_function("document.getElementById('page-image').complete")
    page.evaluate("document.querySelectorAll('#toast-slot .toast').forEach((b) => b.remove())")
    stage = page.locator("#stage").bounding_box()
    page.mouse.move(stage["x"] + stage["width"] / 2, stage["y"] + 36)
    if _wheel(page) <= 0:
        raise RuntimeError("the wheel does not scroll the document before the message")
    page.evaluate("Editor.notify('success', 'Document enregistré')")
    page.wait_for_timeout(100)
    if not page.locator(BANNER).evaluate("b => b.matches(':hover')"):
        raise RuntimeError("the banner did not come under the mouse")
    assert _wheel(page) > 0, "the wheel over the banner scrolled nothing"


def test_ctrl_and_the_wheel_over_a_banner_zoom_the_page_not_the_window(page, ui):
    ui.open_bytes(page, "dossier.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier.pdf", 6)
    page.evaluate("document.querySelectorAll('#toast-slot .toast').forEach((b) => b.remove())")
    page.evaluate("Editor.notify('error', 'Une erreur')")
    page.locator(BANNER).hover()
    page.keyboard.down("Control")
    page.mouse.wheel(0, -100)
    page.keyboard.up("Control")
    page.wait_for_function("Editor.state.zoom > 1")
