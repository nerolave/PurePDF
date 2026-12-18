"""Step 25, B43 (06/B24): field of two widgets (page 1 under the zone, page 2 out of it):
the value of the parent stays and shows on page 2.

Defect: field « nom », parent /V (Secret-4410), /Kids [widget of page 1 under the
zone, widget of page 2 out of it]. Applying the zone of page 1 removes and empties
the widget of page 1, but the parent keeps /V and page 2 shows ('nom',
'Secret-4410'); the secret is in the bytes of the saved file. ``_remove_touching``
of ``app/engine/structure.py`` only drops the widget from the /Kids of its parent.

Expected (rule 3 of the recette of step 25, decided by the human on 2026-11-19):
redacting a zone that covers a widget of a field erases the value of that field
everywhere, on all its widgets and all its pages; the saved file keeps the value
nowhere (every object and every stream read decompressed).
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, structure
from fixtures import e25_m2_pdfs as pdfs

SECRET = "Secret-4410"
ZONE = pymupdf.Rect(90, 110, 310, 150)  # page 1, over the widget at [100 700 300 720] of the file


def _with_zone(data: bytes) -> bytes:
    doc = pymupdf.open(stream=data)
    doc[0].add_redact_annot(ZONE)
    out = doc.tobytes()
    doc.close()
    return out


def _everything(doc: pymupdf.Document) -> str:
    parts = []
    for xref in range(1, doc.xref_length()):
        parts.append(doc.xref_object(xref, compressed=True))
        if doc.xref_is_stream(xref):
            parts.append((doc.xref_stream(xref) or b"").decode("latin-1"))
    return "\n".join(parts)


@pytest.mark.parametrize("own_values", [False, True], ids=["value_on_parent", "value_on_each_widget"])
def test_the_value_of_the_field_goes_from_every_page(tmp_path, own_values):
    document.open_bytes(_with_zone(pdfs.text_two_pages(SECRET, own_values)), name="nom.pdf", discard=True)
    with document.locked() as doc:
        # precondition: the zone covers the widget of page 1 only, page 2 shows the value
        assert [w.rect.intersects(ZONE) for w in doc[0].widgets()] == [True]
        assert [(w.field_name, w.field_value) for w in doc[1].widgets()] == [("nom", SECRET)]
        assert SECRET in _everything(doc)
    structure.apply_redactions(0, document.info()["revision"])
    out = pdfs.saved(tmp_path)
    assert [w.field_value for w in out[1].widgets()] in ([""], [None])
    assert SECRET not in out[1].get_text() and SECRET not in out[0].get_text()
    assert SECRET not in _everything(out)
