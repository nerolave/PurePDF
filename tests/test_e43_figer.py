"""Step 43, point 1 and the head of point 7: settling at the opening, the flag raised again by
``copy_of``. The frozen negative control of the step: it fails on the code of before the step.

« The flag » is ``/NeedAppearances true`` in /AcroForm; « settling » makes MuPDF write once, in
the document held in memory, the appearance it redraws, then lowers the flag there.
"""

from __future__ import annotations

import pymupdf

from app.engine import document
from fixtures import e08_formulaires_pdfs, e29_pdfs, e43_pdfs


def _normal_appearances(doc: pymupdf.Document) -> int:
    count = 0
    for page in doc:
        for widget in page.widgets():
            kind, _value = doc.xref_get_key(widget.xref, "AP/N")
            count += kind in ("xref", "dict")
    return count


def test_a_flagged_form_is_settled_in_memory_and_its_flag_lowered():
    data = e43_pdfs.flagged(e43_pdfs.no_appearance_form())
    with pymupdf.open(stream=data, filetype="pdf") as raw:
        assert e43_pdfs.flag_of(raw) is True
        widgets = sum(len(list(p.widgets())) for p in raw)
        assert widgets == 8 and _normal_appearances(raw) == 0  # precondition: nothing drawn
    document.open_bytes(data, name="sans_apparence.pdf")
    with document.locked() as doc:
        assert e43_pdfs.flag_of(doc) is False
        # each field now carries the appearance MuPDF drew for it
        assert _normal_appearances(doc) == widgets
    assert document.info()["modified"] is False
    assert document.info()["can_undo"] is False
    assert document.source() == data


def test_a_pdf_without_the_flag_is_left_untouched():
    for data in (e08_formulaires_pdfs.kinds_pdf(), e29_pdfs.no_field_pdf()):
        with pymupdf.open(stream=data, filetype="pdf") as raw:
            assert e43_pdfs.flag_of(raw) is not True
            objects = raw.xref_length()
            bytes_today = raw.tobytes(encryption=pymupdf.PDF_ENCRYPT_KEEP, no_new_id=True)
        document.open_bytes(data, name="sans_drapeau.pdf", discard=True)
        with document.locked() as doc:
            assert doc.xref_length() == objects
            assert document._snapshot(doc) == bytes_today
            copy = document.copy_of(doc)
            try:
                assert e43_pdfs.flag_of(copy) is e43_pdfs.flag_of(doc)
            finally:
                copy.close()


def test_copy_of_raises_the_flag_again_and_leaves_the_open_document_settled():
    document.open_bytes(e43_pdfs.flagged(e08_formulaires_pdfs.kinds_pdf()), name="tous.pdf")
    with document.locked() as doc:
        copy = document.copy_of(doc)
        try:
            assert e43_pdfs.flag_of(copy) is True
        finally:
            copy.close()
        assert e43_pdfs.flag_of(doc) is False
    # the next document, opened without the flag, has its copies without it
    document.open_bytes(e08_formulaires_pdfs.kinds_pdf(), name="sans_drapeau.pdf", discard=True)
    with document.locked() as doc:
        copy = document.copy_of(doc)
        try:
            assert e43_pdfs.flag_of(copy) is False
        finally:
            copy.close()


def test_the_same_number_of_widgets_and_pages_after_settling():
    data = e43_pdfs.flagged(e08_formulaires_pdfs.kinds_pdf())
    with pymupdf.open(stream=data, filetype="pdf") as raw:
        expected = [[w.xref for w in p.widgets()] for p in raw]
    document.open_bytes(data, name="tous.pdf")
    with document.locked() as doc:
        assert [[w.xref for w in p.widgets()] for p in doc] == expected
