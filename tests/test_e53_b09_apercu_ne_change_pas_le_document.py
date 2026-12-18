"""Step 53, B09: the preview of a stamp changes nothing of the open document, not even in memory.

Defect: ``tampons.preview`` built its working copy by ``work.insert_pdf(d, ...)`` on the open
document itself; MuPDF then removed the key ``/P`` of the widgets of that page in the open
document (a save wrote it again, but the preview must leave the open document as it is: recipe,
point 6, and the head of the function). Read: every object of the page shown and of its
annotations (widgets, links), by ``xref_object`` under ``document.locked()``, before and after.
"""

from __future__ import annotations

import pymupdf

from app.engine import document, tampons
from fixtures import e53_pdfs as f


def _objects_of(d: pymupdf.Document, n: int) -> dict[int, str]:
    page = d[n]
    xrefs = [page.xref, *(a[0] for a in page.annot_xrefs())]
    return {x: d.xref_object(x, compressed=True) for x in xrefs}


def test_a_preview_leaves_the_page_and_its_widgets_as_they_were():
    document.open_bytes(f.mixed_pdf(), name="m.pdf")
    n = f.index_of("formulaire")
    with document.locked() as d:
        before = _objects_of(d, n)
        whole = [d.xref_object(x, compressed=True) for x in range(1, d.xref_length())]
        # precondition: the page carries its widget and its link, and the widget names its page
        assert len(before) == 3
        assert any("/P " in obj for x, obj in before.items() if x != d[n].xref)
    shown = tampons.preview({"kind": "copy", "color": "#ff0000"}, n)
    assert shown["fits"]
    with document.locked() as d:
        after = _objects_of(d, n)
        changed = [x for x in before if after.get(x) != before[x]]
        assert changed == [], {x: (before[x], after.get(x)) for x in changed}
        assert [d.xref_object(x, compressed=True) for x in range(1, d.xref_length())] == whole
