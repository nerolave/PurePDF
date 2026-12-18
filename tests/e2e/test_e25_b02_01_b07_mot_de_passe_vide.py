"""Step 25, B02 (01/B07): an empty password validated in « Document protégé » says nothing.

Defect: with chiffre.pdf, « Ouvrir le document » (or Entrée) with nothing typed sent the empty
password; the server answered password_required again, and the dialog closed and opened again
with its error hidden: the user is not told why nothing happened.

Expected: the dialog stays open and says that a password is required; the message goes once a
password is typed, and the right password still opens the document.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e01_pdfs

REQUIRED = "Saisissez le mot de passe du document."


def _count_closes(page) -> None:
    page.evaluate("""() => { window.__closes = 0;
        document.getElementById('password-dialog').addEventListener('close', () => { window.__closes++; }); }""")


def test_an_empty_password_is_refused_with_a_message(page, ui):
    ui.open_bytes(page, "chiffre.pdf", e01_pdfs.encrypted_pdf())
    dialog = page.get_by_role("dialog", name="Document protégé")
    expect(dialog).to_be_visible()
    _count_closes(page)
    field = page.get_by_label("Mot de passe", exact=True)

    page.get_by_role("button", name="Ouvrir le document").click()
    expect(dialog).to_contain_text(REQUIRED)
    expect(page.get_by_text(REQUIRED)).to_be_visible()
    assert page.evaluate("window.__closes") == 0, "the dialog closed on an empty password"
    expect(field).to_be_focused()

    # Entrée in the empty field: the same
    field.press("Enter")
    page.wait_for_timeout(200)
    expect(page.get_by_text(REQUIRED)).to_be_visible()
    assert page.evaluate("window.__closes") == 0, "the dialog closed on Entrée in an empty field"

    # a wrong password, then empty again: still refused with the message, not sent
    field.fill("faux")
    page.get_by_role("button", name="Ouvrir le document").click()
    expect(page.locator("#password-error")).to_have_text("Mot de passe incorrect, réessayez.")
    expect(page.get_by_text(REQUIRED)).to_be_hidden()
    page.get_by_role("button", name="Ouvrir le document").click()
    expect(page.get_by_text(REQUIRED)).to_be_visible()

    field.fill(e01_pdfs.PASSWORD)
    page.get_by_role("button", name="Ouvrir le document").click()
    expect(dialog).to_be_hidden()
    ui.wait_open(page, "chiffre.pdf", 1)


def test_fermer_still_closes_an_empty_dialog(page, ui):
    ui.open_bytes(page, "chiffre.pdf", e01_pdfs.encrypted_pdf())
    page.locator("#password-dialog .dlg-f").get_by_role("button", name="Fermer", exact=True).click()
    expect(page.locator("#empty-state")).to_be_visible()
    assert page.evaluate("Editor.state.doc") is None
