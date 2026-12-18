"""Step 20, second closing security pass: « PDF vers Word » of a PDF with an opening password
blocks every later save of the session.

Defect: a PDF protected by an opening password and a distinct owner password, opened by either
of them, with a change made in the session. « PDF vers Word » (``convert.pdf_to_word``) succeeds,
but it copies the open document by ``doc.tobytes()`` (``app/engine/convert.py``), whose default
(``PDF_ENCRYPT_NONE``) strips the encryption of the open document itself in memory (the cause
that ``document.copy_of`` closed for the extract, B31). From then on « Enregistrer sous » is
refused (``protection_not_kept``) and so is the extract: the change of the session can no longer
be written anywhere. Close to B36 (the same refusal after « PDF vers Word » of a PDF with
restrictions only), distinct by the protection: here an opening password, the common case.
Expected (recipe 20, point 13 and step 16: the protection is kept by every write): after the
conversion, « Enregistrer sous » still writes the change, with both passwords of the original.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import convert, document

USER, OWNER = "ouvre123", "droits456"


def _protected_pdf() -> bytes:
    d = pymupdf.open()
    d.new_page().insert_text((72, 100), "Secret", fontsize=20)
    data = d.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=USER, owner_pw=OWNER,
                     permissions=pymupdf.PDF_PERM_PRINT | pymupdf.PDF_PERM_ACCESSIBILITY)
    d.close()
    return data


@pytest.mark.parametrize("opener", [USER, OWNER])
def test_save_as_still_works_after_pdf_to_word_of_a_pdf_with_a_password(tmp_path, opener):
    src = tmp_path / "mdp.pdf"
    src.write_bytes(_protected_pdf())
    document.open_path(str(src), password=opener, discard=True)
    try:
        document.apply("rotate", lambda doc: doc[0].set_rotation(90), label="Rotation")
        first = tmp_path / "avant.pdf"
        try:
            document.save(str(first))
        except Exception as exc:
            raise RuntimeError(f"precondition: save as fails before the conversion: {exc!r}") from None
        document.apply("rotate", lambda doc: doc[0].set_rotation(180), label="Rotation")
        # step 25 (rule 4, 02/B18): the copy of this PDF is forbidden, the conversion is asked
        # first; the answer is given here, the subject is the save as that follows
        convert.pdf_to_word(str(tmp_path / "copie.docx"), confirm_unprotect=True)
        if not (tmp_path / "copie.docx").is_file():
            raise RuntimeError("precondition: the conversion wrote no .docx")
        target = tmp_path / "apres.pdf"
        try:
            document.save(str(target))
            refused = None
        except document.DocumentError as exc:
            refused = exc.code
    finally:
        document.close()
    assert refused is None, f"save as refused after « PDF vers Word »: {refused}"
    with pymupdf.open(target) as out:
        assert out.needs_pass and out.authenticate(USER) and out.authenticate(OWNER) & 4
