"""Step 51, validator t1 (ergonomics): « Supprimer la zone » cannot be read in the dark theme.

Defect: a mark chosen shows the button « Supprimer la zone » over the page (caviarder.js,
.cav-delete). The button takes the colours of the theme with no background of its own: in
the theme « sombre » its text is almost white (rgb(236, 238, 242)) on the white page of the
PDF: only a grey outline shows, the words cannot be read (contrast near 1.16 to 1).

Expected: the marks, their handles and the controls of the mark chosen can be seen in the
light and in the dark theme (recette point 1, a mark « supprimable »; the look follows the
panel Structure): the text of the button stands out from what is behind it, at least 3 to 1.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures import e51_pdfs
from test_e51_zone_a_masquer import draw_over, open_doc, start_tool, wait_marks, word_rect


def luminance(rgb) -> float:
    def lin(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_of_capture(png: bytes) -> float:
    """Contrast between the most frequent colour inside the button (what is behind the text)
    and the pixel the farthest from it (the text); the outer 4 pixels, the border of the
    button and its round corners, are left out."""
    pix = pymupdf.Pixmap(png)
    n, data, w, h = pix.n, pix.samples, pix.width, pix.height
    pixels = [tuple(data[(y * w + x) * n:(y * w + x) * n + 3])
              for y in range(4, h - 4) for x in range(4, w - 4)]
    counts: dict = {}
    for p in pixels:
        counts[p] = counts.get(p, 0) + 1
    back = luminance(max(counts, key=counts.get))
    text = max((luminance(p) for p in pixels), key=lambda lum: abs(lum - back))
    hi, lo = max(back, text), min(back, text)
    return (hi + 0.05) / (lo + 0.05)


def test_the_delete_button_of_a_mark_reads_in_the_dark_theme(page, ui):
    open_doc(page, ui, "texte.pdf", e51_pdfs.text_page())
    start_tool(page)
    draw_over(page, 0, word_rect(0, e51_pdfs.SECRET))
    wait_marks(page, 1)
    page.keyboard.press("Escape")
    expect(page.locator("#tool-pill")).to_be_hidden()
    page.evaluate("document.documentElement.dataset.theme = 'sombre'")
    expect(page.locator("html")).to_have_attribute("data-theme", "sombre")
    page.locator(".cav-mark").click()
    button = page.get_by_role("button", name="Supprimer la zone")
    expect(button).to_be_visible()
    page.wait_for_timeout(200)

    # precondition, read apart: the same capture reads well in the light theme
    page.evaluate("document.documentElement.dataset.theme = 'clair'")
    expect(page.locator("html")).to_have_attribute("data-theme", "clair")
    assert contrast_of_capture(button.screenshot()) >= 3

    page.evaluate("document.documentElement.dataset.theme = 'sombre'")
    expect(page.locator("html")).to_have_attribute("data-theme", "sombre")
    page.wait_for_timeout(100)
    dark = contrast_of_capture(button.screenshot())
    assert dark >= 3, f"« Supprimer la zone » in the dark theme: contrast {dark:.2f} to 1"
