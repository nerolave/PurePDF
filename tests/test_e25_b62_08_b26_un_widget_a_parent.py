"""Step 25, B62 (08/B26): a widget whose /Parent is itself, on another page, makes the
write of a radio of page 1 fail.

Defect: radio /T(R) on page 1; on page 2 a radio widget without /T whose /Parent
points to itself. set_field on the radio of page 1 raised FzErrorFormat (« Cycle
in field parents ») in ``_group`` of ``app/engine/overlay.py``, which read the
name of every widget of every page: the route answered operation_failed.

The list of the fields failed the same way (``_widgets`` built each widget from
the one before, and the widget of page 2 cannot be built): the page saw no field.

Expected: the write is done, and the list keeps every other field. Rule (family
of B59 to B62): only the tree of the field written is read, each object once; a
widget PyMuPDF cannot read is left out of the list alone.
"""

from __future__ import annotations

import pymupdf

from app.engine import document, overlay
from fixtures import e25_m2_pdfs as pdfs


def test_the_write_alone_goes_through():
    """The request of the defect, sent with the xref of the radio, list aside."""
    doc = pymupdf.open(stream=pdfs.cyclic_parent())
    xref = int(doc.xref_get_key(doc.pdf_catalog(), "AcroForm/Fields")[1].strip("[]").split()[0])
    overlay.set_field(doc, **overlay.check_field(doc, 0, xref, True))
    assert doc.xref_get_key(xref, "AS")[1] == "/A"


def test_a_loop_on_another_page_does_not_stop_the_write(tmp_path):
    document.open_bytes(pdfs.cyclic_parent(), name="cycle.pdf", discard=True)
    radio = pdfs.fields()[0]
    assert (radio["name"], radio["value"]) == ("R", False)  # precondition
    pdfs.write_field(0, radio["xref"], True)
    assert pdfs.fields()[0]["value"] is True
    out = pdfs.saved(tmp_path)
    assert pdfs.marks(out, [radio["xref"]]) == ["/A"]


def test_the_widget_left_out_is_logged_on_one_line(caplog):
    """A widget left out is a planned gap, not a failure: one warning, with the class and
    the message of the exception, and no traceback (exc_info printed one in every test
    output, read as a failure)."""
    doc = pymupdf.open(stream=pdfs.cyclic_parent())
    with caplog.at_level("WARNING", logger=overlay.__name__):
        overlay.list_fields(doc)
    records = [r for r in caplog.records if r.name == overlay.__name__]
    assert len(records) == 1, [r.getMessage() for r in records]
    assert records[0].exc_info is None
    assert "left out" in records[0].getMessage() and "Error" in records[0].getMessage()
