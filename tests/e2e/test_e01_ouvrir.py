"""Opening a PDF in the page: file chooser, drop, refusal, password, signature, unsaved changes."""

from __future__ import annotations

import base64

from playwright.sync_api import expect

from fixtures import e01_pdfs


def _drop(page, name: str, data: bytes) -> None:
    """Drop a file on the viewer, as a drag from the Explorer does in a browser."""
    page.evaluate(
        """([name, b64]) => {
            const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
            const dt = new DataTransfer();
            dt.items.add(new File([bytes], name, { type: "application/pdf" }));
            const target = document.getElementById("viewer");
            target.dispatchEvent(new DragEvent("dragover", { dataTransfer: dt, bubbles: true, cancelable: true }));
            target.dispatchEvent(new DragEvent("drop", { dataTransfer: dt, bubbles: true, cancelable: true }));
        }""",
        [name, base64.b64encode(data).decode()],
    )


def test_empty_state_invites_to_open(page):
    expect(page.locator("#empty-state")).to_be_visible()
    expect(page.locator("#empty-state")).to_contain_text("déposez-le ici")
    expect(page.get_by_role("button", name="Enregistrer", exact=True)).to_be_disabled()


def test_open_by_file_chooser_shows_name_and_pages(page, ui):
    ui.open_bytes(page, "trois pages.pdf", e01_pdfs.multi_page_pdf())
    ui.wait_open(page, "trois pages.pdf", 3)
    expect(page.locator("#empty-state")).to_be_hidden()
    expect(page.locator("#page-image")).to_be_visible()
    expect(page.locator(".thumb")).to_have_count(3)


def test_open_by_drop(page, ui):
    _drop(page, "depose.pdf", e01_pdfs.simple_pdf())
    ui.wait_open(page, "depose.pdf", 1)


def test_ctrl_o_opens_the_file_chooser(page, ui):
    with page.expect_file_chooser() as chooser:
        page.keyboard.press("Control+o")
    chooser.value.set_files(files=[{"name": "clavier.pdf", "mimeType": "application/pdf",
                                    "buffer": e01_pdfs.simple_pdf()}])
    ui.wait_open(page, "clavier.pdf", 1)


def test_not_pdf_is_refused_and_current_kept(page, ui):
    ui.open_bytes(page, "garde.pdf", e01_pdfs.multi_page_pdf())
    ui.wait_open(page, "garde.pdf", 3)
    ui.open_bytes(page, "notes.txt", e01_pdfs.not_pdf())
    expect(page.locator(".message.error")).to_have_text("Ce fichier n'est pas un PDF lisible.")
    ui.wait_open(page, "garde.pdf", 3)
    expect(page.locator(".thumb")).to_have_count(3)


def test_password_wrong_then_right(page, ui):
    ui.open_bytes(page, "chiffre.pdf", e01_pdfs.encrypted_pdf())
    dialog = page.get_by_role("dialog", name="Document protégé")
    expect(dialog).to_be_visible()
    expect(page.locator("#password-error")).to_be_hidden()
    page.get_by_label("Mot de passe", exact=True).fill("faux")
    page.get_by_role("button", name="Ouvrir le document").click()
    expect(dialog).to_be_visible()
    expect(page.locator("#password-error")).to_have_text("Mot de passe incorrect, réessayez.")
    page.get_by_label("Mot de passe", exact=True).fill(e01_pdfs.PASSWORD)
    page.get_by_role("button", name="Ouvrir le document").click()
    expect(dialog).to_be_hidden()
    ui.wait_open(page, "chiffre.pdf", 1)


def test_password_dialog_closed_keeps_nothing_open(page, ui):
    ui.open_bytes(page, "chiffre.pdf", e01_pdfs.encrypted_pdf())
    page.locator("#password-dialog .dlg-f").get_by_role("button", name="Fermer", exact=True).click()
    expect(page.locator("#empty-state")).to_be_visible()
    assert page.evaluate("Editor.state.doc") is None


def test_signed_pdf_warning_stays_visible(page, ui):
    ui.open_bytes(page, "signe.pdf", e01_pdfs.signed_pdf())
    ui.wait_open(page, "signe.pdf", 1)
    warning = page.get_by_role("alert")
    expect(warning).to_contain_text("signé numériquement")
    expect(warning).to_contain_text("invalidera la signature")
    page.get_by_role("button", name="Zoom avant").click()
    page.wait_for_timeout(500)
    expect(warning).to_be_visible()
    ui.open_bytes(page, "simple.pdf", e01_pdfs.simple_pdf())
    ui.wait_open(page, "simple.pdf", 1)
    expect(page.locator("#signature-warning")).to_be_hidden()


def test_open_another_with_unsaved_changes_asks(ext_page, ui):
    page = ext_page
    ui.open_bytes(page, "courant.pdf", e01_pdfs.simple_pdf())
    ui.wait_open(page, "courant.pdf", 1)
    page.get_by_role("button", name="Tamponner").click()
    expect(page.locator("#doc-modified")).to_be_visible()
    messages = []
    page.once("dialog", lambda d: (messages.append(d.message), d.dismiss()))
    ui.open_bytes(page, "autre.pdf", e01_pdfs.multi_page_pdf())
    for _ in range(50):
        if messages:
            break
        page.wait_for_timeout(100)
    page.wait_for_timeout(300)
    assert messages and "modifications non enregistrées" in messages[0]
    ui.wait_open(page, "courant.pdf", 1)
    expect(page.locator("#doc-modified")).to_be_visible()
    assert page.evaluate("Editor.state.doc.can_undo") is True
    page.once("dialog", lambda d: d.accept())
    ui.open_bytes(page, "autre.pdf", e01_pdfs.multi_page_pdf())
    ui.wait_open(page, "autre.pdf", 3)
