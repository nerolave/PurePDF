"""Step 13, defect of the ergonomics pass (hors périmètre): the fields of the watermark are not aligned at 1024 px.

Defect: at 1024 x 720, the label « Corps du texte (points) » wraps on two lines in its
column of the grid while « Teinte » holds on one: the size field sits lower than the colour
field beside it (same for a later row when a label wraps).

Expected (style Atelier, « cases et sélecteurs alignés »): the two fields of a row of the
grid share their top edge, at 1440 and at 1024 px.
"""

from __future__ import annotations

import pytest

from test_e13_protection import three_pages
from test_e13_protection_page import open_doc, task, watermark, write_file


class PreconditionError(Exception):
    pass


@pytest.mark.parametrize("width,height", [
    (1440, 900),
    (1024, 720),
])
def test_fields_of_a_row_of_the_watermark_grid_share_their_top(page, tmp_path, ui, width, height):
    page.set_viewport_size({"width": width, "height": height})
    open_doc(page, ui, write_file(tmp_path, three_pages()))
    watermark(page)
    if not task(page).locator("#protection-wm-size").is_visible():
        raise PreconditionError("the settings of the watermark are not shown")
    tops = page.evaluate("""() => ['protection-wm-size', 'protection-wm-color', 'protection-wm-opacity',
        'protection-wm-angle'].map(id => Math.round(document.getElementById(id).getBoundingClientRect().top))""")
    assert abs(tops[0] - tops[1]) <= 2 and abs(tops[2] - tops[3]) <= 2, \
        f"tops of size, colour, opacity, angle at {width} px: {tops}"
