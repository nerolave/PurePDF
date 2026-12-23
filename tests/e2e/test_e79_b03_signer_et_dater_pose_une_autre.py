"""Step 79, defect found by the ergonomics pass: « Signer et dater » places another signature than the one
the window « Signature » shows as chosen (recipe point 3: it uses the chosen signature).

The choice of a thumbnail stays in force for the button as long as the editor lives, while the window, at each
opening, shows the last used as chosen again. Two ways to it: a thumbnail looked at then « Annuler », and a
signature kept since. The user reads one name under the mark of the chosen one, closes the window, and the
button lays the signature of somebody else with the date of the day.

Expected: the signature laid is the one the window showed chosen at its last opening. The tests compare the two
and nothing else: whether the window follows the button or the button the window is left to the fix.
"""

from __future__ import annotations

import base64

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e03_pdfs

BLOCK = ".e03-image"
KEEP = "Garder cette signature pour les prochaines fois"


def _url(shade: int) -> str:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 80, 40), True)
    pix.set_rect(pix.irect, (255, 255, 255, 0))
    pix.set_rect(pymupdf.IRect(10, 10, 70, 30), (shade, 30, 90, 255))
    return "data:image/png;base64," + base64.b64encode(pix.tobytes("png")).decode("ascii")


def _window(page, ui):
    ui.command(page, "Signature").click()
    dialog = page.get_by_role("dialog", name="Signature")
    expect(dialog).to_have_attribute("data-ready", "true")
    return dialog


def _look_at_moi_and_cancel(page, ui):
    dialog = _window(page, ui)
    dialog.get_by_role("radio", name="Moi").click()
    expect(dialog.get_by_role("radio", name="Moi")).to_be_checked()
    dialog.get_by_role("button", name="Annuler").click()
    expect(dialog).to_have_count(0)


def _use_moi_then_keep_a_new_one(page, ui):
    dialog = _window(page, ui)
    dialog.get_by_role("radio", name="Moi").click()
    dialog.get_by_role("button", name="Poser la signature seule").click()
    page.locator(BLOCK).get_by_role("button", name="Valider").click()
    expect(page.locator(BLOCK)).to_have_count(0)
    dialog = _window(page, ui)
    dialog.get_by_role("button", name="Nouvelle").click()
    box = dialog.get_by_label("Cadre de dessin").bounding_box()
    page.mouse.move(box["x"] + 60, box["y"] + 60)
    page.mouse.down()
    page.mouse.move(box["x"] + 300, box["y"] + 120, steps=5)
    page.mouse.up()
    dialog.get_by_label(KEEP).check()
    dialog.locator(".dlg-f").get_by_role("button", name="Poser la signature seule").click()
    page.locator(BLOCK).get_by_role("button", name="Valider").click()
    expect(page.locator(BLOCK)).to_have_count(0)
    kept = page.evaluate("Editor.api('/api/signature-gardee/liste')")["signatures"]
    assert len(kept) == 3  # the new one is kept


@pytest.mark.parametrize("before", [_look_at_moi_and_cancel, _use_moi_then_keep_a_new_one],
                         ids=["looked_at_then_cancelled", "new_one_kept_since"])
def test_sign_and_date_lays_the_signature_the_window_shows_chosen(page, ui, before):
    for shade, name in ((10, "Moi"), (20, "Pro")):
        page.evaluate("(json) => Editor.api('/api/signature-gardee', {json})",
                      {"kind": "draw", "width": 100, "height": 50, "png": _url(shade), "name": name})
    ui.keep_date(page)
    ui.open_bytes(page, "contrat.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "contrat.pdf", 3)
    before(page, ui)

    dialog = _window(page, ui)
    marked = dialog.get_by_role("radio", checked=True)
    expect(marked).to_have_count(1)
    shown = marked.get_attribute("aria-label")
    dialog.get_by_role("button", name="Annuler").click()
    expect(dialog).to_have_count(0)

    page.locator("#sg-sign-and-date").click()
    laid = page.get_by_alt_text("Signature à poser")
    expect(laid).to_have_count(1)
    expect(page.get_by_alt_text("Date à poser")).to_have_count(1)
    names = {s["image"]: s["name"] for s in page.evaluate("Editor.api('/api/signature-gardee/liste')")["signatures"]}
    assert names[laid.get_attribute("src")] == shown
