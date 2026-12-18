"""Step 02, B08 in the page: "Extraire" (since step 08 "Sauvegarder dans un nouveau PDF") asks before dropping restrictions of unknown owner.

A PDF encrypted with an owner password only opens without a password; its extract
would lose the restrictions. The page asks the question of "Enregistrer": refused,
nothing is written; accepted, the extract is written (without the restrictions).
"""

from __future__ import annotations

import pymupdf
import pytest

from fixtures import e02_pdfs as f


def _save_to_new_pdf(page):
    """Step 08: the extract is "Sauvegarder dans un nouveau PDF" of the menu of a selected thumbnail."""
    first = page.evaluate("Math.min(...Editor.state.selection)")
    f.thumb(page, first + 1).click(button="right")
    page.get_by_role("menuitem", name="Enregistrer dans un nouveau PDF", exact=True).click()


@pytest.mark.parametrize("accept", [False, True])
def test_extract_of_a_restricted_pdf_asks_first(page, tmp_path, accept):
    data = f.words_pdf(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="owner-secret", user_pw="",
                       permissions=pymupdf.PDF_PERM_PRINT)
    f.open_doc(page, data, "restricted.pdf")
    dialogs = []
    page.on("dialog", lambda d: (dialogs.append(d.message), d.accept() if accept else d.dismiss()))
    out = tmp_path / "extrait.pdf"
    _save_to_new_pdf(page)
    f.answer_path(page, out)
    if accept:
        f.wait_message(page, "success", "enregistrée dans")
        assert out.exists()
    else:
        f.wait_message(page, "info", "Opération annulée")
        assert not out.exists()
    assert len(dialogs) == 1 and "restrictions" in dialogs[0], dialogs
