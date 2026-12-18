"""Step 33, defect of the ergonomics pass (recette, points 8 and 9): an image of the page in a
colour space other than grey, RGB, CMYK (a spot colour /Separation, a /DeviceN, or /Lab) is
copied with other colours than the page shows.

`selection._rgb` converts only the colour spaces of n not in (1, 3): a Separation or a DeviceN
of one ink (n = 1) is written as a grey image of its tint values, a Lab image (n = 3) as its
raw samples read as RGB. A full red ink is copied white; a cyan Lab image is copied red.

Expected: « Copier l'image » gives the image as the page draws it (point 8 converts CMYK to
RGB for that reason): the pixel in the middle of the copied PNG has the colour of the page
at the middle of the image, within a tolerance of 40 per channel.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, selection

INK = "<</FunctionType 2 /Domain [0 1] /C0 [0 0 0 0] /C1 [0 1 1 0] /N 1>>"
CASES = {
    "separation": (f"[/Separation /Rouge /DeviceCMYK {INK}]", bytes([255]) * 200),
    "devicen": (f"[/DeviceN [/Rouge] /DeviceCMYK {INK}]", bytes([255]) * 200),
    "lab": ("[/Lab <</WhitePoint [0.9505 1 1.089]>>]", bytes([200, 0, 0]) * 200),
}


def _pdf(colour_space: str, samples: bytes) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 20, 10), False)
    pix.set_rect(pix.irect, (10, 10, 10))
    page.insert_image(pymupdf.Rect(100, 100, 300, 200), pixmap=pix)
    xref = page.get_images(full=True)[0][0]
    doc.xref_set_key(xref, "ColorSpace", colour_space)
    doc.xref_set_key(xref, "SMask", "null")
    doc.update_stream(xref, samples)
    data = doc.tobytes()
    doc.close()
    return data


@pytest.mark.parametrize("kind", list(CASES))
def test_the_copied_image_has_the_colours_of_the_page(kind):
    data = _pdf(*CASES[kind])
    with pymupdf.open("pdf", data) as doc:
        shown = doc[0].get_pixmap(dpi=72).pixel(200, 150)
    # precondition: the page draws the image in colour, not the grey or black it had
    assert max(shown) - min(shown) > 100, shown
    document.close()
    document.open_bytes(data, name=kind + ".pdf")
    images = selection.layer(0)["images"]
    assert len(images) == 1
    png, ext = selection.image(0, 1)
    copied = pymupdf.Pixmap(png)
    if copied.n < 3:
        copied = pymupdf.Pixmap(pymupdf.csRGB, copied)
    got = copied.pixel(copied.width // 2, copied.height // 2)[:3]
    assert all(abs(a - b) <= 40 for a, b in zip(got, shown)), f"{kind}: copied {got}, page shows {shown}"
