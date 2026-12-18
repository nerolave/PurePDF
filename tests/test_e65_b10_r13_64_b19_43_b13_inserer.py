"""Step 65, point 13 (64 B19, 43 B13): inserting a form whose field names exist already.

Before the fix, PyMuPDF ``insert_pdf`` renamed each field brought in double « <name> [<xref>] »,
after the number of an object of the open document, so the name changed with the settling of the
opening (``document._freeze``) and meant nothing to the reader. Rule chosen by the human on
2026-12-02: each field in double is renamed by the suffix « _2 », « _3 » after its name of origin,
the first number free; the file as it is and the settled one give the same names, in the list of
the editor and in the file saved. Played in both worlds of ``fixtures/e43_pdfs.py``.
"""

from __future__ import annotations

import pathlib

import pymupdf
import pytest

from app.engine import document, overlay, pages
from fixtures import e03_pdfs, e43_pdfs

FORM = e43_pdfs.flagged(e03_pdfs.form_pdf())


def _form_names() -> list[str]:
    with pymupdf.open("pdf", e03_pdfs.form_pdf()) as doc:
        return sorted({w.field_name for page in doc for w in page.widgets()})


def _names(settled: bool, tmp_path, times: int) -> tuple[list[str], list[str]]:
    document.close()
    target = tmp_path / f"insere_{settled}_{times}.pdf"
    with e43_pdfs.world(settled):
        document.open_bytes(FORM, name="formulaire.pdf")
        for _ in range(times):
            pages.insert([(FORM, "meme.pdf")], None, 0)
        with document.locked() as doc:
            listed = sorted(f["name"] for f in overlay.list_fields(doc)["fields"])
        document.save(str(target))
        e43_pdfs.check_world()
    document.close()
    with pymupdf.open(target) as written:
        names = sorted(w.field_name for page in written for w in page.widgets())
    return listed, names


@pytest.mark.parametrize("settled", [False, True], ids=["as_it_is", "settled"])
def test_each_field_in_double_takes_the_suffix_2_then_3(settled, tmp_path):
    base = _form_names()
    assert base
    once = sorted(base + [f"{n}_2" for n in base])
    twice = sorted(base + [f"{n}_2" for n in base] + [f"{n}_3" for n in base])
    listed, written = _names(settled, tmp_path, 1)
    assert sorted(set(listed)) == once, listed
    assert sorted(set(written)) == once, written
    listed, written = _names(settled, tmp_path, 2)
    assert sorted(set(listed)) == twice, listed
    assert sorted(set(written)) == twice, written


def test_the_guide_says_the_rule():
    guide = pathlib.Path(__file__).resolve().parents[1] / "docs" / "guide.md"
    text = guide.read_text(encoding="utf-8")
    assert "« _2 »" in text and "« _3 »" in text
