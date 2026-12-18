"""B03 (step 06, minor, reported to the hardening), points 12 and 17 (validator, ergonomics pass t1): a PDF whose opening and
owner passwords are equal, opened in the browser through "Ouvrir" (the file is sent,
the document has no path). Fixed at step 23 (B29 of that step).

Defect: the engine decided whether the passwords differ by reopening the file on
disk; without a path it took them as different. The panel then says
"Mot de passe d'ouverture : inconnu de l'application." although the password typed
opens the file, and "Enregistrer sous" asks the B16 confirmation, whose text is false
here ("l'ancien mot de passe d'ouverture ne l'ouvrira plus": it is the same one).

Expected: point 12, the panel says the opening password is known; point 17, a PDF
whose two passwords are equal is saved without the B16 confirmation.

Reported: a PDF opened by sending it (browser mode, no path) leaves no file where
the passwords could be checked, and the window always opens by path. Step 23 checks
the bytes the document was opened from, sent or read from a path. The preconditions
raise RuntimeError, never AssertionError.

Step 16 removed the B16 confirmation itself ("Enregistrer" now keeps both passwords as
they are), so the save as test passes and is no longer marked.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures import e06_pdfs
from test_e06_panneau_structure import answer_dialogs, wait_loaded
from test_e06_protection import choose_target, section

NAME = "pareil.pdf"

def open_by_upload(page, ui):
    """Preconditions: any failure here is a RuntimeError, never the defect measured."""
    data = e06_pdfs.encrypted_same_pdf()
    # Precondition, read apart: the two passwords of this file are equal (6 = both).
    with pymupdf.open("pdf", data) as d:
        if not (d.needs_pass and d.authenticate(e06_pdfs.SAME_PASSWORD) == 6):
            raise RuntimeError("precondition: the two passwords of the file are not equal")
    try:
        ui.open_bytes(page, NAME, data)
        page.locator("#password-input").fill(e06_pdfs.SAME_PASSWORD)
        page.get_by_role("button", name="Ouvrir le document").click()
        ui.wait_open(page, NAME, 2)
        wait_loaded(page, ui=ui)
    except AssertionError as exc:
        raise RuntimeError(f"precondition: the document did not open: {exc}") from exc
    # Precondition: opened by sending the file, so the document has no path.
    if page.evaluate("Editor.state.doc.path") is not None:
        raise RuntimeError("precondition: the document has a path")


def test_panel_says_the_opening_password_is_known(page, ui):
    open_by_upload(page, ui)
    expect(section(page)).to_contain_text("Protégé par mot de passe")
    expect(section(page)).to_contain_text("Mot de passe d'ouverture\u00a0: connu de l'application.")


def test_save_as_without_the_b16_confirmation(page, ui, tmp_path):
    open_by_upload(page, ui)
    seen = answer_dialogs(page, accept=False)
    target = tmp_path / "copie.pdf"
    page.locator("#btn-save-menu").click()
    page.locator("#btn-save-as").click()
    choose_target(page, target)
    saved = page.locator(".message.success", has_text="Document enregistré")
    for _ in range(200):  # a confirmation, or the save done without one
        if seen or saved.count():
            break
        page.wait_for_timeout(25)
    assert seen == [], seen
    assert saved.count() == 1 and target.exists()
