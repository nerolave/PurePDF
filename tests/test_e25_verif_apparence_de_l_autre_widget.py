"""Step 25, check 7 of the closing passes: ``structure._forget_value`` and the appearance of the
other widget of a redacted text field.

A text field « nom » has one widget on page 1, under the zone, and one on page 2, out of it;
each widget carries the appearance (/AP) that draws the value. Rule 3 of recipe 25: once the
zone is applied, the value is neither visible nor readable anywhere. The bytes of an
appearance may not hold the value as letters (a font of two byte codes writes hexadecimal
glyph numbers), so what page 2 shows is compared too: drawn with its annotations, it is the
page drawn without them.
"""

from __future__ import annotations

import pymupdf

from app.engine import document, structure
from fixtures import e25_m2_pdfs as pdfs

SECRET = "Valeur-autre-page-4410"
ZONE = pymupdf.Rect(90, 110, 310, 150)  # page 1, over the widget at [100 700 300 720] of the file


class PreconditionError(Exception):
    """The decor of the test is not the one it needs."""


def _drawn(page: pymupdf.Page, annots: bool) -> bytes:
    return page.get_pixmap(dpi=72, annots=annots).samples


def test_the_other_widget_shows_the_value_no_more(tmp_path):
    data = pdfs.text_two_pages(SECRET, own_values=False)
    doc = pymupdf.open(stream=data)
    doc[0].add_redact_annot(ZONE)
    data = doc.tobytes()
    doc.close()
    document.open_bytes(data, name="deux-pages.pdf", discard=True)
    with document.locked() as doc:
        other = list(doc[1].widgets())
        if not other or doc.xref_get_key(other[0].xref, "AP")[0] == "null" \
                or _drawn(doc[1], True) == _drawn(doc[1], False):
            raise PreconditionError("the widget of page 2 does not show the value before the zone")
    structure.apply_redactions(0, document.info()["revision"])
    out = pdfs.saved(tmp_path)
    widgets = list(out[1].widgets())
    if len(widgets) != 1:
        raise PreconditionError(f"the widget of page 2 is gone: {widgets}")
    assert out.xref_get_key(widgets[0].xref, "AP")[0] == "null", "the other widget keeps an appearance"
    assert _drawn(out[1], True) == _drawn(out[1], False), "page 2 still draws something in the field"
    assert widgets[0].field_value in ("", None)
