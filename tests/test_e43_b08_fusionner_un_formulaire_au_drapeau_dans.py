"""Step 43, fidelity pass (recipe 43, points 6, 7 and 12): a form merged into a PDF opened without
the flag, then « annuler » and « rétablir », is settled, and the file written loses the flag.

Defect: « Fusionner » (``pages.merge``, same for « Insérer ») of a form that carries
/NeedAppearances true into a PDF without form brings its /AcroForm, flag included (PyMuPDF
``insert_pdf``). « Rétablir » reopens that state by ``document._reopen``, which settles it and
lowers the flag (point 6). But ``copy_of`` raises the flag again only when the file opened carried
it (``_s.flagged``, read at the opening alone): the file written then has no flag. The code of
before step 43 writes it with the flag. Same after an operation refused, which reopens the state
before it.

Expected (point 7): « Tout fichier PDF que l'éditeur écrit depuis un document figé porte de nouveau
le drapeau », as the file written by the code of before for the same gestures.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, pages
from fixtures import e08_formulaires_pdfs, e43_pdfs

FORM = e43_pdfs.flagged(e08_formulaires_pdfs.kinds_pdf())  # one page, every kind of field


def plain_pdf() -> bytes:
    doc = pymupdf.open()
    doc.new_page(width=595, height=842).insert_text((50, 60), "Page sans formulaire", fontsize=14)
    data = doc.tobytes()
    doc.close()
    return data


def test_a_form_merged_then_undone_and_redone_is_written_with_the_flag(tmp_path):
    plain = plain_pdf()
    # preconditions, read on the bytes: the PDF opened has no form, the form merged has the flag
    assert e43_pdfs.flag_of_bytes(plain) is None
    assert e43_pdfs.flag_of_bytes(FORM) is True

    document.open_bytes(plain, name="lettre.pdf")
    pages.merge([(FORM, "formulaire.pdf")], None)
    document.undo()
    document.redo()
    assert document.info()["page_count"] == 2
    target = tmp_path / "fusion.pdf"
    document.save(str(target))
    with pymupdf.open(target) as written:
        assert e43_pdfs.flag_of(written) is True, "the file written lost /NeedAppearances true"


def _written_flag(tmp_path, name: str):
    target = tmp_path / name
    document.save(str(target))
    with pymupdf.open(target) as written:
        return e43_pdfs.flag_of(written)


def _as_it_is_flag(data: bytes, gesture, tmp_path) -> bool | None:
    """The flag of the file the code of before step 43 writes for the same gestures: MuPDF on the
    same bytes, no settling (the world of reference of ``e43_pdfs``)."""
    with e43_pdfs.world(False):
        document.open_bytes(data, name="lettre.pdf")
        gesture()
        flag = _written_flag(tmp_path, "avant.pdf")
    document.close()
    return flag


def _unflagged_form() -> bytes:
    with pymupdf.open(stream=FORM, filetype="pdf") as doc:
        e43_pdfs._mu.pdf_dict_put_bool(e43_pdfs._form(doc), e43_pdfs._mu.pdf_new_name("NeedAppearances"), 0)
        return doc.tobytes()


GESTURES = {
    "inserer_annuler_retablir": (plain_pdf, lambda: (pages.insert([(FORM, "formulaire.pdf")], None, 0),
                                                     document.undo(), document.redo())),
    "fusionner_puis_annuler": (plain_pdf, lambda: (pages.merge([(FORM, "formulaire.pdf")], None),
                                                   document.undo())),
    "formulaire_sans_drapeau_fusionner_annuler": (
        _unflagged_form, lambda: (pages.merge([(FORM, "formulaire.pdf")], None), document.undo())),
    "formulaire_sans_drapeau_fusionner_annuler_retablir": (
        _unflagged_form, lambda: (pages.merge([(FORM, "formulaire.pdf")], None), document.undo(),
                                  document.redo())),
    # a state settled, undone, then another state never settled: its copies carry no flag
    "fusionner_annuler_puis_fusionner_un_formulaire_sans_drapeau": (
        plain_pdf, lambda: (pages.merge([(FORM, "formulaire.pdf")], None), document.undo(),
                            pages.merge([(_unflagged_form(), "sans_drapeau.pdf")], None))),
}


@pytest.mark.parametrize("name", list(GESTURES))
def test_the_file_written_carries_the_flag_of_the_state_as_the_code_of_before_writes_it(name, tmp_path):
    make, gesture = GESTURES[name]
    data = make()
    expected = _as_it_is_flag(data, gesture, tmp_path)
    document.open_bytes(data, name="lettre.pdf")
    gesture()
    assert _written_flag(tmp_path, "apres.pdf") == expected, f"{name}: the flag written is not the one of before"
