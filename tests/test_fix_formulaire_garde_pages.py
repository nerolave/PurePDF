"""A page deleted, moved or extracted keeps the form and what the file says of itself.

``Document.select`` writes the catalogue again without /AcroForm: up to version 1.44 the
fields of the pages kept were no longer fields for another reader, the calculations were lost,
and so were the attached files, the language and the display preferences. A field of a page
removed goes with it: its value must not stay hidden in the file.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, javascript, pages
from fixtures import e68_pdfs

SECRET = "SECRET-PAGE-2"


@pytest.fixture(autouse=True)
def _closed():
    yield
    document.close()


def _bytes(doc) -> bytes:
    return pymupdf.open("pdf", doc.tobytes()).tobytes(garbage=3)


def calculations_pdf() -> bytes:
    """The calculations of step 68 on page 1, a blank page 2, the entries of a catalogue."""
    doc = pymupdf.open("pdf", e68_pdfs.simple_calculate_pdf())
    doc.new_page()
    doc.embfile_add("joint.txt", b"joint")
    doc.set_language("fr")
    doc.set_pagelayout("TwoPageLeft")
    root = doc.pdf_catalog()
    doc.xref_set_key(root, "ViewerPreferences", "<</DisplayDocTitle true>>")
    doc.xref_set_key(root, "AcroForm/XFA", "[(template) (x)]")
    return _bytes(doc)


def two_pages_pdf() -> bytes:
    """« a » on page 1; « b » (a value) on page 2; « g » (a parent) with a kid on each page."""
    doc = pymupdf.open()
    for n, name in ((0, "a"), (1, "b"), (0, "k1"), (1, "k2")):
        while doc.page_count <= n:
            doc.new_page()
        w = pymupdf.Widget()
        w.field_type, w.field_name = pymupdf.PDF_WIDGET_TYPE_TEXT, name
        w.field_value = SECRET if n else "un"
        w.rect = pymupdf.Rect(50, 50 if len(name) == 1 else 100, 200, 70 if len(name) == 1 else 120)
        doc[n].add_widget(w)
    xref = {w.field_name: w.xref for p in doc for w in p.widgets()}
    parent = doc.get_new_xref()
    doc.update_object(parent, "<</T(g)/FT/Tx/Kids[%d 0 R %d 0 R]>>" % (xref["k1"], xref["k2"]))
    for kid in ("k1", "k2"):
        doc.xref_set_key(xref[kid], "Parent", f"{parent} 0 R")
    root = doc.pdf_catalog()
    doc.xref_set_key(root, "AcroForm/Fields", "[%d 0 R %d 0 R %d 0 R]" % (xref["a"], xref["b"], parent))
    doc.xref_set_key(root, "AcroForm/CO", "[%d 0 R %d 0 R]" % (xref["b"], xref["a"]))
    return _bytes(doc)


def _saved(tmp_path) -> pymupdf.Document:
    target = tmp_path / "ecrit.pdf"
    document.save(str(target))
    return pymupdf.open(target)


def _array(doc, key) -> int:
    kind, value = doc.xref_get_key(doc.pdf_catalog(), key)
    return value.count(" R") if kind == "array" else -1


@pytest.mark.parametrize("act", [lambda: pages.delete([1]), lambda: pages.move([1], 0)],
                         ids=["supprimer", "deplacer"])
def test_the_calculations_and_the_catalogue_outlive_the_gesture(tmp_path, act):
    document.open_bytes(calculations_pdf(), name="calculs.pdf")
    with document.locked() as doc:
        before = javascript.calculations(doc)
        assert len(before) == 8
    act()
    with document.locked() as doc:
        assert javascript.calculations(doc) == before
    with _saved(tmp_path) as doc:
        assert javascript.calculations(doc) == before
        assert doc.is_form_pdf == 11
        assert doc.embfile_get("joint.txt") == b"joint"
        root = doc.pdf_catalog()
        assert doc.language == "fr" and doc.pagelayout == "TwoPageLeft"
        assert "DisplayDocTitle" in doc.xref_get_key(root, "ViewerPreferences")[1]
        # the copy of the form an XFA holds would still show the pages as they were
        assert doc.xref_get_key(root, "AcroForm/XFA")[0] == "null"


def test_the_fields_of_a_page_removed_go_with_it(tmp_path):
    document.open_bytes(two_pages_pdf(), name="deux.pdf")
    with document.locked() as doc:
        assert (_array(doc, "AcroForm/Fields"), _array(doc, "AcroForm/CO")) == (3, 2)
    pages.delete([1])
    with _saved(tmp_path) as doc:
        assert sorted(w.field_name for w in doc[0].widgets()) == ["a", "g"]  # a kid reads as its parent
        assert (_array(doc, "AcroForm/Fields"), _array(doc, "AcroForm/CO")) == (2, 1)
        for xref in range(1, doc.xref_length()):  # nothing of page 2 stays in the file
            assert SECRET not in doc.xref_object(xref)
            assert not doc.xref_is_stream(xref) or SECRET.encode() not in doc.xref_stream(xref)


def test_an_undo_gives_the_whole_form_back():
    document.open_bytes(two_pages_pdf(), name="deux.pdf")
    pages.delete([1])
    document.undo()
    with document.locked() as doc:
        assert (_array(doc, "AcroForm/Fields"), _array(doc, "AcroForm/CO")) == (3, 2)
        assert sorted(w.field_name for p in doc for w in p.widgets()) == ["a", "b", "g", "g"]


def test_an_extract_keeps_its_form_not_the_files_attached(tmp_path):
    document.open_bytes(calculations_pdf(), name="calculs.pdf")
    target = tmp_path / "extrait.pdf"
    pages.extract([0], str(target))
    with pymupdf.open(target) as doc:
        assert doc.is_form_pdf == 11 and len(javascript.calculations(doc)) == 8
        assert doc.embfile_count() == 0


def test_an_extract_holds_nothing_of_the_other_pages(tmp_path):
    document.open_bytes(two_pages_pdf(), name="deux.pdf")
    target = tmp_path / "extrait.pdf"
    pages.extract([0], str(target))
    with pymupdf.open(target) as doc:
        assert _array(doc, "AcroForm/Fields") == 2
        assert not any(SECRET in doc.xref_object(x) for x in range(1, doc.xref_length()))
