"""Step 70, B06 (reported by step 69): ``calculations()``, served by every ``GET /api/javascript``,
read the text of each calculation script at every reading, out of the cache of the analysis.
Expected: kept for the revision of the document, as ``_analysed`` (key ``_content_key``, nothing
kept when it is None): a second reading without change reads no script again, a reading after a
change of the document gives the list up to date.
"""
from __future__ import annotations

import pymupdf

from app.engine import document
from app.engine import javascript as js
from fixtures import e68_pdfs as f


def _counted(monkeypatch) -> list[int]:
    calls = [0]
    real = js._script

    def counting(*args, **kwargs):
        calls[0] += 1
        return real(*args, **kwargs)

    monkeypatch.setattr(js, "_script", counting)
    return calls


def _results(found: list[dict]) -> set[str]:
    return {c["result"] for c in found}


def test_a_second_reading_without_change_reads_no_script_again(monkeypatch):
    document.open_bytes(f.human_scripts_pdf(), name="recueil.pdf")
    calls = _counted(monkeypatch)
    with document.locked() as doc:
        first = js.calculations(doc)
        read = calls[0]
        assert read > 0 and _results(first) == set(f.OUTPUTS)
        second = js.calculations(doc)
    assert calls[0] == read, "the scripts were read again without any change of the document"
    assert second == first


def test_a_reading_after_a_change_gives_the_list_up_to_date(monkeypatch):
    document.open_bytes(f.human_scripts_pdf(), name="recueil.pdf")
    with document.locked() as doc:
        assert _results(js.calculations(doc)) == set(f.OUTPUTS)

    def drop_one(doc: pymupdf.Document) -> None:  # /CO without the ratio
        keep = [w.xref for w in doc[0].widgets()
                if w.field_name in ("produit_b4_l4", "ecart_b5_l3_inv1")]
        doc.xref_set_key(doc.pdf_catalog(), "AcroForm/CO", "[" + " ".join(f"{x} 0 R" for x in keep) + "]")

    document.apply("e70_drop_one", drop_one)
    with document.locked() as doc:
        assert _results(js.calculations(doc)) == {"produit_b4_l4", "ecart_b5_l3_inv1"}


def test_a_document_object_out_of_the_open_one_is_never_kept(monkeypatch):
    doc = pymupdf.open("pdf", f.human_scripts_pdf())
    calls = _counted(monkeypatch)
    js.calculations(doc)
    read = calls[0]
    js.calculations(doc)
    assert calls[0] == 2 * read  # key None: read in full at each call
