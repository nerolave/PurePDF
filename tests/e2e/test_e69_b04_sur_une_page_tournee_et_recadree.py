"""Step 69, defect: on a page both rotated and cropped, the highlight of a script misses its field.

Recette 69, point 7: a click on a script of « Détails » shows its page and highlights the place where
it acts, here the field « total » that carries the calculation. The page is turned by 90 degrees and
its /CropBox starts at (100, 100): the highlight is drawn 100 points (at zoom 100 %) away from the
field, half outside it. The same field on a page only rotated, or only cropped, is highlighted where
it is (measured at 90, 180 and 270 degrees, with and without the crop).

Expected: the highlight frames the field « total » as the form layer shows it (centres within 2 px).
Observed: the centre of the highlight lies about 100 px below the centre of the field.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect


def _doc() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((150, 160), "Page tournée et recadrée", fontsize=14)
    w = pymupdf.Widget()
    w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    w.field_name = "total"
    w.rect = pymupdf.Rect(300, 600, 500, 620)
    w.field_value = ""
    page.add_widget(w)
    doc.xref_set_key(w.xref, "AA", "<</C <</S/JavaScript/JS (event.value = 2;)>> >>")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm/CO", "[%d 0 R]" % w.xref)
    page.set_cropbox(pymupdf.Rect(100, 100, 595, 842))
    page.set_rotation(90)
    return doc.tobytes()


def _centre(box):
    return (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)


def test_the_highlight_frames_the_field_on_a_rotated_and_cropped_page(page, ui):
    ui.open_bytes(page, "tournee.pdf", _doc())
    ui.wait_open(page, "tournee.pdf", 1)
    page.wait_for_function("document.querySelectorAll('#form-layer .e08f-field').length === 1")
    field = page.locator("#form-layer").get_by_label("total", exact=True)
    expect(field).to_be_visible()
    page.locator("#js-banner").get_by_role("button", name="Détails").click()
    item = page.locator("#js-details-list .js-item")
    expect(item).to_have_count(1)
    item.click()
    mark = page.locator(".js-mark")
    expect(mark).to_have_count(1)
    m, fb = mark.bounding_box(), field.bounding_box()
    (mx, my), (fx, fy) = _centre(m), _centre(fb)
    assert abs(mx - fx) < 2 and abs(my - fy) < 2, ("highlight away from its field", m, fb)
