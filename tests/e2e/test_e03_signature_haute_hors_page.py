"""A very tall signature image (2 x 300 px) opens taller than the page and cannot be validated.

pickSignature (round t5) floors the height at 8 / ratio: for a ratio under 8 / page height the
block is taller than the page, the rectangle sent is out of the page and the server refuses it
(recette 03, points 8 and 9). Before this round the height was capped at half the page.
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


def _tall_png() -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 2, 300), False)
    pix.clear_with(0)
    return pix.tobytes("png")


def test_precondition_tall_image_accepted_inside_page(page, ui):
    """The same image is accepted by the server, and a rectangle inside the page is written."""
    ui.open_bytes(page, "pages.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "pages.pdf", 3)
    data = base64.b64encode(_tall_png()).decode()
    held = page.evaluate("""async (b64) => {
        const bytes = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
        const form = new FormData();
        form.append('file', new Blob([bytes], {type: 'image/png'}), 'haute.png');
        const held = await Editor.api('/api/overlay/image-file', { form });
        await Editor.api('/api/overlay/image', { json: { page: 0, image: held.id,
            rect: [100, 100, 108, 500] } });
        return held;
    }""", data)
    assert held["width"] == 2 and held["height"] == 300, held


def run_tall_signature(page, ui):
    page.set_viewport_size({"width": 1024, "height": 700})
    ui.open_bytes(page, "pages.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "pages.pdf", 3)
    dialog = ui.signature_tab(page, "Image")
    with page.expect_file_chooser() as chooser:
        dialog.get_by_role("button", name="Poser la signature seule").click()
    chooser.value.set_files(files=[{"name": "haute.png", "mimeType": "image/png",
                                    "buffer": _tall_png()}])
    image = page.get_by_alt_text("Signature à poser")
    with _precondition():
        expect(image).to_be_attached()
    page.wait_for_timeout(300)
    box = image.bounding_box()
    img = page.locator("#page-image").bounding_box()
    page.locator(".e03-image").get_by_role("button", name="Valider").click()
    message = page.locator(".message").last
    with _precondition():
        expect(message).to_be_visible()
    page.wait_for_timeout(300)
    said = message.inner_text()
    assert box["y"] + box["height"] <= img["y"] + img["height"] + 1, (
        "signature block taller than the page", box, img, said)
    assert said == "Signature ajoutée.", said


def test_tall_signature_opens_inside_page_and_validates(page, ui):
    run_tall_signature(page, ui)


def test_image_too_stretched_for_the_page_says_what_to_do(page, ui):
    """An image that cannot fit in the page with both sides of 1 point (1 x 1000 px on an A4
    page of 842 points: 0.84 x 842 at most) opens no block and says in French what to do,
    instead of a block that « Valider » would refuse (recette 03 point 8, step 23)."""
    page.set_viewport_size({"width": 1024, "height": 700})
    ui.open_bytes(page, "pages.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "pages.pdf", 3)
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 1, 1000), False)
    pix.clear_with(0)
    dialog = ui.signature_tab(page, "Image")
    with page.expect_file_chooser() as chooser:
        dialog.get_by_role("button", name="Poser la signature seule").click()
    chooser.value.set_files(files=[{"name": "fil.png", "mimeType": "image/png",
                                    "buffer": pix.tobytes("png")}])
    message = page.locator(".message.error").last
    expect(message).to_have_text(
        "Cette image est trop étirée pour tenir dans la page\u00a0: choisissez une image moins étroite ou moins haute.")
    expect(page.get_by_alt_text("Signature à poser")).to_have_count(0)
