"""Step 25, B45 (07/B11): the line spacing of the editing zone was larger than the one of
the block at the default zoom.

The report at 100 %: the lines of the zone of « Modifier le paragraphe » were 17 px apart
for 13.2 pt in the PDF (11 pt at 1.2), so the zone went past the block at its bottom, more
so under 100 %. The line height without unit lies on the div, whose own font is 14 px:
the line box of the div (its strut, 14 px times the line height) set the step.

Expected: a zone that looks like the block: its lines step as the lines of the PDF, within
0.5 pt, at 100 % and below.
"""

from __future__ import annotations

import pytest

from fixtures import e07_pdfs
from test_e25_b46_07_b19_un_paragraphe_du_pdf import open_zone

TOLERANCE = 0.5  # pt

# the tops of the lines of text of the zone, in points of the page (client rects of its text)
ZONE_LINES = """() => {
  const zone = document.querySelector('.e07-zone');
  const img = document.getElementById('page-image');
  const s = img.getBoundingClientRect().width / Editor.state.doc.pages[Editor.state.page].width;
  const range = document.createRange();
  range.selectNodeContents(zone);
  const tops = [];
  for (const r of range.getClientRects()) {
    if (r.width < 1) continue;
    const t = Math.round(r.top / s * 10) / 10;
    if (!tops.some((x) => Math.abs(x - t) < 2)) tops.push(t);
  }
  return tops.sort((a, b) => a - b);
}"""


@pytest.mark.parametrize("zoom_out", [0, 1])
def test_zone_lines_step_as_the_lines_of_the_pdf(page, ui, zoom_out):
    data = e07_pdfs.CASES["rapport"]["build"]()
    for _ in range(zoom_out):
        ui.open_bytes(page, "rapport.pdf", data)
        ui.wait_open(page, "rapport.pdf", 1)
        page.get_by_role("button", name="Zoom arrière").click()
        page.wait_for_timeout(300)
    zone = open_zone(page, ui, data, name="rapport.pdf")
    zone.wait_for()
    tops = page.evaluate(ZONE_LINES)
    assert len(tops) == len(e07_pdfs.PARA1), tops
    steps = [b - a for a, b in zip(tops, tops[1:])]
    written = e07_pdfs.STEP * e07_pdfs.BODY
    assert all(abs(st - written) <= TOLERANCE for st in steps), (
        f"zone lines {['%.2f' % st for st in steps]} pt apart, the PDF {written:.2f} pt")
