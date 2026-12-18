"""Step 65, ergonomics validator t1: « Assembler avec PurePDF » of two files that carry the
same form still names the fields in double « <name> [<xref>] », not « <name>_2 ».

Close to B10 (64/B19, 43/B13), fixed by this step for « Insérer un PDF » (pages._add_sources calls
pages._rename_doubles): the rule chosen by the human on 2026-12-02 says that a field brought in
whose name exists is renamed after its name of origin with « _2 », « _3 ». « Assembler »
(assembler.assemble) gathers the same kind of files with its own ``pdf.insert_pdf(src)`` and never
calls that rule, so two copies of one form, assembled, give PyMuPDF's names, after the number of
an object. Expected: the fields of the second file take the suffix « _2 », as « Insérer un PDF »
gives them.
"""

from __future__ import annotations

import pymupdf

from app.engine import assembler, document, overlay
from fixtures import e03_pdfs


def _form_names() -> list[str]:
    with pymupdf.open("pdf", e03_pdfs.form_pdf()) as doc:
        return sorted({w.field_name for page in doc for w in page.widgets()})


def test_two_copies_of_a_form_assembled_take_the_suffix_2(tmp_path):
    base = _form_names()
    assert base, "precondition: the form carries fields"
    first, second = tmp_path / "a.pdf", tmp_path / "b.pdf"
    first.write_bytes(e03_pdfs.form_pdf())
    second.write_bytes(e03_pdfs.form_pdf())
    document.close()
    try:
        info = assembler.assemble([str(first), str(second)])
        assert info["assembled"] == ["a.pdf", "b.pdf"], info["assembled"]
        with document.locked() as doc:
            listed = sorted({f["name"] for f in overlay.list_fields(doc)["fields"]})
    finally:
        document.close()
    expected = sorted(base + [f"{n}_2" for n in base])
    assert listed == expected, f"the fields of two copies of one form, assembled, are named {listed}, not {expected}"
