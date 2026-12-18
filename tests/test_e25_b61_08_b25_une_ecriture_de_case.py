"""Step 25, B61 (08/B25): a write of a check box or a radio walks every widget of the
document: 1.47 s against 0.006 s on 150 pages and 3 450 widgets.

Defect: on a PDF of 150 pages, 20 text fields and one radio field of 3 buttons
per page, set_field on a radio of page 1 took 1.47 s on 391583d (0.006 s on
775c95c): ``_group`` of ``app/engine/overlay.py`` loaded every widget of every
page to find the buttons of the field.

Expected: the cost of a click close to that of 775c95c. Rule (family of B59 to
B62): the buttons of a field are found from its field dictionary, the other
pages are not read. The bound below (0.25 s for the check and the write of the
engine, ``list_fields`` aside) is 33 times the cost measured after the fix
(0.0075 s, 2026-11-19) and a third of the cost before (0.72 s on this PC); the
write is checked too.
"""

from __future__ import annotations

import time

import pymupdf

from app.engine import overlay
from fixtures import e25_m2_pdfs as pdfs

BOUND = 0.25


def test_a_radio_write_does_not_read_every_page():
    doc = pymupdf.open(stream=pdfs.large_form())
    page = doc[0]
    radios = [w.xref for w in page.widgets() if w.field_type == pymupdf.PDF_WIDGET_TYPE_RADIOBUTTON]
    if len(radios) != 3 or doc.page_count != 150:
        raise RuntimeError("the large form was not built as described")
    best = None
    for target in (radios[1], radios[2], radios[1]):
        start = time.perf_counter()
        args = overlay.check_field(doc, 0, target, True)
        overlay.set_field(doc, **args)
        spent = time.perf_counter() - start
        best = spent if best is None else min(best, spent)
    assert best < BOUND, f"a radio write took {best:.3f} s"
    assert [doc.xref_get_key(x, "AS")[1] for x in radios] == ["/Off", "/r1", "/Off"]
