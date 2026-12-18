"""Fix convert-copie, B36 of step 20: « PDF vers Word » of a PDF with restrictions only blocks
every later save of the session.

Defect: a PDF protected by an owner password only (no opening password), opened without any
password, with a change made in the session. « PDF vers Word » (``convert.pdf_to_word``) copied
the open document by ``doc.tobytes()``, whose default (``PDF_ENCRYPT_NONE``) strips the
encryption of the open document itself in memory. From then on « Enregistrer sous » was refused
(``protection_not_kept``). Same cause as B38 (opening password) and B31 (extract), closed by
``document.copy_of``.
Expected (step 16: the protection is kept by every write): after the conversion, « Enregistrer
sous » still writes the change, with the restrictions of the original.
"""

from __future__ import annotations

import pymupdf

from app.engine import convert, document

OWNER = "droits456"
PERMS = pymupdf.PDF_PERM_PRINT | pymupdf.PDF_PERM_ACCESSIBILITY


def _restricted_pdf() -> bytes:
    d = pymupdf.open()
    d.new_page().insert_text((72, 100), "Restreint", fontsize=20)
    data = d.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw=OWNER, user_pw="",
                     permissions=PERMS)
    d.close()
    return data


def test_save_as_still_works_after_pdf_to_word_of_a_pdf_with_restrictions_only(tmp_path):
    src = tmp_path / "restreint.pdf"
    src.write_bytes(_restricted_pdf())
    document.open_path(str(src), discard=True)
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
        # is_encrypted stays False for a PDF without opening password: read the trailer.
        assert out.xref_get_key(-1, "Encrypt")[0] != "null", "the restrictions of the original are lost"
        assert not out.permissions & pymupdf.PDF_PERM_MODIFY, "the restrictions of the original are lost"
        assert out[0].rotation == 180, "the change made before the conversion is not written"
        assert out.authenticate(OWNER) & 4, "the owner password of the original no longer opens the rights"
