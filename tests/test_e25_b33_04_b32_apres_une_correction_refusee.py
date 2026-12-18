"""Defect B33 of step 25 (04/B32): after a refused correction, the bytes differ by the trailer.

A correction of « 150 » on a line printed twice (fake bold) is refused inside
``document.apply`` (the neighbour check). ``doc.tobytes()`` after the refusal differed from
the snapshot before it by the tail of the file only. Rejoué on 4b0af17: the difference is the
second part of the trailer ``/ID``. MuPDF renews it at every write; ``document._snapshot``
writes the undo snapshot by ``tobytes`` without ``no_new_id``, and ``_reopen`` of that
snapshot after the failure carries the new identifier into the open document. No object
nor stream changes.

Expected (property 3 of step 04): the document identical byte for byte to before, written
both times the same way (``no_new_id``, so that the write itself renews nothing).
"""

from __future__ import annotations

import pytest

from app.engine import document, textedit
from app.engine.document import DocumentError
from fixtures import e25_m1_pdfs


def _bytes() -> bytes:
    with document.locked() as doc:
        return doc.tobytes(no_new_id=True)


def test_two_writes_of_an_untouched_document_are_the_same():
    document.open_bytes(e25_m1_pdfs.fake_bold_pdf("Montant 150 euros"), name="gras.pdf")
    assert _bytes() == _bytes()


# Red until document._snapshot writes tobytes(no_new_id=True): app/engine/document.py is
# outside lot M1 of step 25, and no xfail mark may stay on a test of a defect.
def test_a_refused_correction_leaves_the_same_bytes():
    document.open_bytes(e25_m1_pdfs.fake_bold_pdf("Montant 150 euros"), name="gras.pdf")
    before = _bytes()
    with document.locked() as doc:
        w = next(w for w in doc[0].get_text("words") if w[4] == "150")
    with pytest.raises(DocumentError) as err:
        textedit.replace(0, [[(w[0] + w[2]) / 2, (w[1] + w[3]) / 2]], "250", document.info()["revision"])
    assert err.value.code == "operation_failed"
    assert _bytes() == before
