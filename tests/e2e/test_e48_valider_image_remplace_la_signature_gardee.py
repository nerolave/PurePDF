"""Step 48, defect of the ergonomics pass (round 1): on the tab « Image » of the window
« Signature », the button « Valider » of the window opens the file dialog as « Choisir une image »
does, but it does not untick the box « Garder cette signature pour les prochaines fois » ticked
next to the kept signature. The image of someone else chosen that way silently replaces the kept
signature once its block is validated.

Expected (recipe points 1 and 2, decision of the step: the box is never ticked for a new
signature, unticked as soon as another image is chosen): another image chosen on the tab « Image »,
whatever the button that opens the file dialog, never replaces the kept signature unless the user
ticks the box again for it.

The kept signature is the PNG of the fixtures (e03_pdfs.png_alpha), the other image a PNG built here; the
store is the folder of the preferences of the test (fixture _preferences_file).
"""

from __future__ import annotations

import base64
import json

import pymupdf
from playwright.sync_api import expect

from fixtures import e03_pdfs

KEEP = "Garder cette signature pour les prochaines fois"
BLOCK = ".e03-image"


def _png(color) -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 80, 40), True)
    pix.clear_with(0)
    pix.set_rect(pymupdf.IRect(10, 10, 70, 30), (*color, 255))
    return pix.tobytes("png")


def test_valider_of_the_image_tab_never_replaces_the_kept_signature(page, ui, _preferences_file):
    folder = _preferences_file.parent
    kept = "data:image/png;base64," + base64.b64encode(e03_pdfs.png_alpha()).decode("ascii")
    answer = page.evaluate("(png) => Editor.api('/api/signature-gardee', {json: {kind: 'draw', width: 120,"
                           " height: 60, png}})", kept)
    assert answer["signature"]["kind"] == "draw"
    kept_png = (folder / "signature_gardee.png").read_bytes()
    page.reload()
    page.wait_for_function("window.Editor && Editor.ready")
    page.evaluate("Editor.ready")
    ui.open_bytes(page, "tiers.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "tiers.pdf", 3)

    # someone else signs with an image file: the tab « Image », then « Valider » of the window
    dialog = ui.signature_tab(page, "Image")
    expect(dialog.get_by_role("group", name="Signature gardée")).to_be_visible()
    box = dialog.get_by_label(KEEP)
    expect(box).to_be_checked()  # the decor: ticked next to the kept signature, not by the user
    with page.expect_file_chooser() as chooser:
        dialog.locator(".dlg-f").get_by_role("button", name="Valider").click()
    chooser.value.set_files(files=[{"name": "tiers.png", "mimeType": "image/png", "buffer": _png((200, 0, 0))}])
    expect(page.get_by_alt_text("Signature à poser")).to_be_visible()
    page.locator(BLOCK).get_by_role("button", name="Valider").click()
    expect(page.locator(BLOCK)).to_have_count(0)
    expect(page.locator(".message.success").last).to_have_text("Signature ajoutée.")

    stored = json.loads((folder / "signature_gardee.json").read_text(encoding="utf-8"))
    files = sorted(p.name for p in folder.iterdir())
    assert stored["kind"] == "draw" and (folder / "signature_gardee.png").read_bytes() == kept_png, (
        "the kept signature was replaced by the image of someone else", stored["kind"], files)
