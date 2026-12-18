"""Step 25, B20 (03/B06): the line spacing of the preview of « Texte » against the writing.

A block of three lines in Calibri 18: the preview gave 18 pt per line, the PDF read back
21.6 pt (PyMuPDF steps by 1.2 times the size when the ascender less the descender of the
font does not exceed the size); the third line came 7 pt lower than in the preview.
Helvetica, Times, Arial agreed. The writer of step 07, taken for a formatted block (an
« Interligne » other than 1), steps by the line height times the size.

Expected: the step between the lines of the preview equals that of the PDF written, for
any font, within 0.2 pt, and the first line stays where it is written, within the 2 pt of
the corner of step 03 (test_e03_texte): Helvetica and Times are shown by the browser with
Arial and Times New Roman, other files than the ones PyMuPDF writes with, and the browser
places Calibri by the Windows ascent of its file, PyMuPDF by its typographic ascent
(about 1 to 1.5 pt apart, as before this step). Without the half leading taken back, the
first line of Calibri would move 1.8 pt more.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from app.engine import document
from fixtures import e03_pdfs
from test_e03_texte import FORMAT, _open, _start_text, _validate_block

STEP_TOLERANCE = 0.2  # pt
FIRST_TOLERANCE = 2.0  # pt

# preview, in points of the page: top of the text area, line height, and the ascent and
# descent the browser gives the font of the area (canvas), all divided by the scale
PREVIEW = """() => {
  const area = document.querySelector('.e27-input[aria-label="Texte à ajouter"]');
  const img = document.getElementById('page-image');
  const s = img.getBoundingClientRect().width / Editor.state.doc.pages[Editor.state.page].width;
  const cs = getComputedStyle(area);
  const ctx = document.createElement('canvas').getContext('2d');
  ctx.font = cs.fontStyle + ' ' + cs.fontWeight + ' ' + cs.fontSize + ' ' + cs.fontFamily;
  const m = ctx.measureText('Abc');
  const top = area.getBoundingClientRect().top - img.getBoundingClientRect().top + parseFloat(cs.paddingTop);
  return { top: top / s, line: parseFloat(cs.lineHeight) / s,
           ascent: m.fontBoundingBoxAscent / s, descent: m.fontBoundingBoxDescent / s };
}"""


def _written_baselines(number):
    with document.locked() as doc:
        page = doc[number]
        out = []
        for b in page.get_text("dict")["blocks"]:
            for line in b.get("lines", []):
                for s in line["spans"]:
                    if s["text"].strip() in ("Abc", "Def", "Ghi"):
                        out.append((s["text"].strip(), s["origin"][1]))
        return [y for _t, y in sorted(out, key=lambda t: t[1])]


@pytest.mark.parametrize("font,line_height", [
    ("Calibri Regular", None), ("Helvetica", None), ("Arial Regular", None), ("Times", None),
    ("Calibri Regular", "1.5"), ("Helvetica", "1.5"),
])
def test_preview_lines_are_where_they_are_written(page, ui, font, line_height):
    _open(page, ui, e03_pdfs.pages_pdf())
    area = _start_text(page, ui=ui)
    area.fill("Abc\nDef\nGhi")
    page.get_by_label("Police").select_option(label=font)
    page.get_by_label("Taille").fill("18")
    if line_height:
        page.locator(FORMAT).locator("..").get_by_label("Interligne").fill(line_height)
    page.wait_for_timeout(200)
    shown = page.evaluate(PREVIEW)
    _validate_block(page)
    bases = _written_baselines(page.evaluate("Editor.state.page"))
    assert len(bases) == 3, bases
    steps = [bases[1] - bases[0], bases[2] - bases[1]]
    assert all(abs(st - shown["line"]) <= STEP_TOLERANCE for st in steps), (
        f"{font}: preview steps {shown['line']:.2f} pt, the PDF {steps[0]:.2f} and {steps[1]:.2f} pt")
    first = shown["top"] + (shown["line"] - shown["ascent"] - shown["descent"]) / 2 + shown["ascent"]
    assert abs(first - bases[0]) <= FIRST_TOLERANCE, (
        f"{font}: first baseline of the preview at {first:.2f} pt, written at {bases[0]:.2f} pt")
