"""Step 17, B02, accepted by the human on 2026-11-17 (recette 20, point 20): a page smaller than
the sheet prints enlarged to the sheet, and this test keeps that behaviour.

Reported at step 17 as a defect (out of scope, a strict xfail that expected the page printed at its
own size); the human chose on 2026-11-17 to keep the enlargement: a small page (a label, a ticket)
fills more of the sheet. The test now asserts what the print view does, as it did then.

The print view loads each page at zoom 2.8 and lets the image keep its natural size in CSS
pixels (app/static/app.css, .print-page width:auto), shrunk only when larger than the sheet:
a page smaller than the sheet prints at 2.8 x 72 / 96 = 2.1 times its size. A label of
2 inches (144 points) comes out about 303 points wide on A4 through page.pdf(), the print
engine of Chromium. Kept: the small page comes out enlarged (well over its 144 points) and
still within the sheet (A4, 595 x 842 points), on one sheet.
"""

from __future__ import annotations

import pymupdf

from fixtures import e02_pdfs as f


class PreconditionError(Exception):
    pass


def test_a_small_page_prints_enlarged_within_the_sheet(page):
    page.evaluate("""() => { window.__v = [];
      window.print = () => window.__v.push(document.getElementById('print-view').outerHTML); }""")
    doc = pymupdf.open()
    p = doc.new_page(width=144, height=144)
    p.draw_rect(pymupdf.Rect(0, 0, 144, 144), color=(0, 0, 0), width=2)
    f.open_doc(page, doc.tobytes())
    page.keyboard.press("Control+p")
    page.locator("#print-scope-dialog button[value=ok]").click()  # step 53: confirm the scope window
    page.wait_for_function("window.__v.length >= 1")
    page.evaluate("""async (html) => { document.body.insertAdjacentHTML('beforeend', html);
      const i = document.querySelector('#print-view img');
      if (!i.complete) await new Promise((ok) => { i.onload = ok; }); }""", page.evaluate("window.__v[0]"))
    out = pymupdf.open(stream=page.pdf(format="A4"), filetype="pdf")
    try:
        if out.page_count != 1 or len(out[0].get_image_info()) != 1:
            raise PreconditionError("one sheet with one image expected")
        x0, y0, x1, y1 = out[0].get_image_info()[0]["bbox"]
        sheet = out[0].rect
    finally:
        out.close()
    width, height = x1 - x0, y1 - y0
    assert width > 144 * 1.5 and height > 144 * 1.5, (
        f"a page 144 points wide printed {width:.1f} x {height:.1f} points: not enlarged")
    assert width <= sheet.width + 1 and height <= sheet.height + 1, (
        f"printed {width:.1f} x {height:.1f} points on a sheet of {sheet.width:.1f} x {sheet.height:.1f}")
