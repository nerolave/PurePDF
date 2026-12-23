"""A wide signature image (200 x 2 px) opened at 400 % in a small window gets a rectangle under 1 point high.

pickSignature (round t5) narrows the block to 80 % of the visible width: at a strong zoom in a
small window the height (width / ratio) falls under 1 point, and Valider is refused as an empty
rectangle (recette 03, point 8). Before this round the width stayed min(200, page width / 3).
"""

from __future__ import annotations

import contextlib
import base64

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e03_pdfs


class Precondition(Exception):
    """A step before the assertion failed: not the expected failure of the reported defect."""


@contextlib.contextmanager
def _precondition():
    try:
        yield
    except AssertionError as exc:
        raise Precondition(str(exc)) from None


def _wide_png() -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 200, 2), False)
    pix.clear_with(0)
    return pix.tobytes("png")


def test_precondition_wide_image_accepted_two_points_high(page, ui):
    """The same image is accepted by the server at the size the block had before this round."""
    ui.open_bytes(page, "pages.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "pages.pdf", 3)
    data = base64.b64encode(_wide_png()).decode()
    held = page.evaluate("""async (b64) => {
        const bytes = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
        const form = new FormData();
        form.append('file', new Blob([bytes], {type: 'image/png'}), 'large.png');
        const held = await Editor.api('/api/overlay/image-file', { form });
        await Editor.api('/api/overlay/image', { json: { page: 0, image: held.id,
            rect: [100, 100, 298, 101.98] } });
        return held;
    }""", data)
    assert held["width"] == 200 and held["height"] == 2, held


def test_wide_signature_small_view_strong_zoom_validates(page, ui):
    page.set_viewport_size({"width": 640, "height": 600})
    ui.open_bytes(page, "pages.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "pages.pdf", 3)
    while page.evaluate("Editor.state.zoom") < 4 - 1e-6:
        page.locator("#btn-zoom-in").click()
    with _precondition():
        expect(page.locator("#zoom-factor")).to_have_text("400 %")
    page.wait_for_timeout(200)
    dialog = ui.signature_tab(page, "Image")
    with page.expect_file_chooser() as chooser:
        dialog.get_by_role("button", name="Poser la signature seule").click()
    chooser.value.set_files(files=[{"name": "large.png", "mimeType": "image/png",
                                    "buffer": _wide_png()}])
    image = page.get_by_alt_text("Signature à poser")
    with _precondition():
        expect(image).to_be_attached()
    page.wait_for_timeout(300)
    s = (page.locator("#page-image").bounding_box()["width"]
         / page.evaluate("Editor.state.doc.pages[Editor.state.page].width"))
    box = image.bounding_box()
    page.locator(".e03-image").get_by_role("button", name="Valider").click()
    message = page.locator(".message").last
    with _precondition():
        expect(message).to_be_visible()
    page.wait_for_timeout(300)
    said = message.inner_text()
    assert box["height"] / s >= 1, ("block under 1 point high", box, s, said)
    assert said == "Signature ajoutée.", said
