"""Step 43, fidelity pass of tour 3 (recipe 43, head « mêmes champs », points 7 and 12): the names of the
fields brought by « Insérer » into a settled form.

Defect: when the pages inserted hold a field of the same name as a field of the open form, PyMuPDF
``insert_pdf`` renames the field brought « <name> [<xref>] », after the number its widget takes in
the open document. Settling (``document._freeze`` at the opening) wrote new appearance streams into
the document held in memory, so every object inserted after it takes another number: the field
inserted is named « accord [56] » where the file as it is names it « accord [43] ». The name shows in
the list of fields of the editor and is written in the file saved.

Expected: the list of fields after the insertion, and the names written in the file saved, are those
the same insertion gives on the file as it is (code of main, commit 91b7f71: same names as the world
of reference, shown by the probe sonde.py of the validator).
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, overlay, pages
from fixtures import e03_pdfs, e43_pdfs

FORM = e43_pdfs.flagged(e03_pdfs.form_pdf())


def _names(settled: bool, tmp_path) -> tuple[bool | None, list[str], list[str]]:
    document.close()
    target = tmp_path / f"insere_{settled}.pdf"
    with e43_pdfs.world(settled):
        document.open_bytes(FORM, name="formulaire.pdf")
        with document.locked() as doc:
            flag = e43_pdfs.flag_of(doc)
        pages.insert([(FORM, "meme.pdf")], None, 0)
        with document.locked() as doc:
            listed = sorted(f["name"] for f in overlay.list_fields(doc)["fields"])
        document.save(str(target))
        e43_pdfs.check_world()
    document.close()
    with pymupdf.open(target) as written:
        names = sorted(w.field_name for page in written for w in page.widgets())
    return flag, listed, names


# Not closed by the rule of tour 4 (widgets touched redrawn): the numbers come from the objects the
# settling of the opening adds, before any operation.
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="B13 reporté au durcissement, étape 43")
def test_the_fields_inserted_into_a_settled_form_keep_the_names_of_the_file_as_it_is(tmp_path):
    as_it_is_flag, as_it_is_listed, as_it_is_written = _names(False, tmp_path)
    settled_flag, settled_listed, settled_written = _names(True, tmp_path)
    # preconditions, read apart: the file as it is carries the flag, the settled one not; the
    # insertion renamed fields in the world of reference (a name with « [ »)
    assert as_it_is_flag is True and settled_flag is not True
    assert any("[" in n for n in as_it_is_listed)
    assert settled_listed == as_it_is_listed, "the list of fields differs from the file as it is"
    assert settled_written == as_it_is_written, "the names written differ from the file as it is"
