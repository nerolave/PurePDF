"""Saving from the page: save, save as (typed path), refusals, overwrite, encryption kept."""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures import e01_pdfs


def _save_as(page, path: str) -> None:
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    dialog = page.get_by_role("dialog", name="Enregistrer sous")
    expect(dialog).to_be_visible()
    page.get_by_label("Chemin du fichier").fill(path)
    page.get_by_role("button", name="Valider").click()
    expect(dialog).to_be_hidden()


def _stamped(page, ui, name="doc.pdf", data=None):
    ui.open_bytes(page, name, data or e01_pdfs.simple_pdf())
    ui.wait_open(page, name, 1)
    page.get_by_role("button", name="Tamponner").click()
    expect(page.locator("#doc-modified")).to_be_visible()


def test_bytes_document_goes_through_save_as(ext_page, ui, tmp_path):
    page = ext_page
    _stamped(page, ui)
    target = tmp_path / "copie.pdf"
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer", exact=True).click()
    dialog = page.get_by_role("dialog", name="Enregistrer sous")
    expect(dialog).to_be_visible()
    page.get_by_label("Chemin du fichier").fill(str(target))
    page.get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    expect(page.locator("#doc-modified")).to_be_hidden()
    expect(page.locator("#doc-name")).to_have_text("copie.pdf")
    assert "STAMP" in pymupdf.open(target)[0].get_text()


def test_save_writes_back_and_clears_mark(ext_page, ui, tmp_path):
    page = ext_page
    _stamped(page, ui)
    target = tmp_path / "doc.pdf"
    _save_as(page, str(target))
    expect(page.locator("#doc-modified")).to_be_hidden()
    page.get_by_role("button", name="Tamponner").click()
    expect(page.locator("#doc-modified")).to_be_visible()
    page.keyboard.press("Control+s")
    expect(page.locator("#doc-modified")).to_be_hidden()
    assert pymupdf.open(target)[0].get_text().count("STAMP") == 2
    assert sorted(p.name for p in tmp_path.iterdir()) == ["doc.pdf"]


def test_save_as_refuses_bad_paths(ext_page, ui, tmp_path):
    page = ext_page
    _stamped(page, ui)
    _save_as(page, str(tmp_path / "sans_extension"))
    expect(page.locator(".message.error").last).to_have_text("Le nom du fichier doit se terminer par .pdf.")
    _save_as(page, str(tmp_path))
    expect(page.locator(".message.error").last).to_contain_text("dossier")
    expect(page.locator("#doc-modified")).to_be_visible()
    assert list(tmp_path.iterdir()) == []


def test_save_as_confirms_overwrite(ext_page, ui, tmp_path):
    page = ext_page
    _stamped(page, ui)
    other = tmp_path / "existant.pdf"
    other.write_bytes(b"keep me")
    asked = []
    page.once("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    _save_as(page, str(other))
    for _ in range(50):
        if asked:
            break
        page.wait_for_timeout(100)
    page.wait_for_timeout(300)
    assert asked and "existe déjà" in asked[0]
    assert other.read_bytes() == b"keep me"
    expect(page.locator("#doc-modified")).to_be_visible()
    page.once("dialog", lambda d: d.accept())
    _save_as(page, str(other))
    expect(page.locator("#doc-modified")).to_be_hidden()
    assert "STAMP" in pymupdf.open(other)[0].get_text()


def test_encrypted_saved_stays_encrypted(ext_page, ui, tmp_path):
    page = ext_page
    ui.open_bytes(page, "chiffre.pdf", e01_pdfs.encrypted_pdf())
    page.get_by_label("Mot de passe", exact=True).fill(e01_pdfs.PASSWORD)
    page.get_by_role("button", name="Ouvrir le document").click()
    ui.wait_open(page, "chiffre.pdf", 1)
    page.get_by_role("button", name="Tamponner").click()
    target = tmp_path / "chiffre.pdf"
    _save_as(page, str(target))
    expect(page.locator("#doc-modified")).to_be_hidden()
    written = pymupdf.open(target)
    assert written.needs_pass and written.authenticate("faux") == 0
    assert written.authenticate(e01_pdfs.PASSWORD)
    assert "STAMP" in written[0].get_text()


def test_restrictions_only_saved_without_question_and_kept(ext_page, ui, tmp_path):
    """Step 16 (decision of the human, 2026-11-16): "Enregistrer" keeps the restrictions of a PDF whose
    owner password is unknown, as they are, instead of asking whether to remove them (step 01)."""
    page = ext_page
    original = e01_pdfs.restricted_pdf()
    _stamped(page, ui, "restreint.pdf", original)
    asked = []
    page.on("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    target = tmp_path / "restreint.pdf"
    _save_as(page, str(target))
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    assert asked == []
    with pymupdf.open(stream=original, filetype="pdf") as before, pymupdf.open(target) as written:
        assert not written.needs_pass and "STAMP" in written[0].get_text()
        assert written.permissions == before.permissions
        assert written.metadata["encryption"] == before.metadata["encryption"]
    with pymupdf.open(target) as written:
        assert written.authenticate(e01_pdfs.OWNER_PASSWORD) & 4


def test_save_unmodified_says_so(ext_page, ui, tmp_path):
    page = ext_page
    target = tmp_path / "intact.pdf"
    target.write_bytes(e01_pdfs.simple_pdf())
    before = target.read_bytes()
    page.evaluate("p => Editor._openPath(p)", str(target))
    ui.wait_open(page, "intact.pdf", 1)
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer", exact=True).click()
    expect(page.locator(".message.info").last).to_have_text("Aucune modification à enregistrer.")
    assert target.read_bytes() == before


def test_modified_signed_pdf_asks_before_invalidating(ext_page, ui, tmp_path):
    page = ext_page
    target = tmp_path / "signe.pdf"
    original = e01_pdfs.signed_pdf()
    target.write_bytes(original)
    answers = ["dismiss", "accept"]
    dialogs = []

    def on_dialog(d):
        dialogs.append(d.message)
        getattr(d, answers.pop(0))()

    page.on("dialog", on_dialog)
    page.evaluate("p => Editor._openPath(p)", str(target))
    ui.wait_open(page, "signe.pdf", 1)
    page.get_by_role("button", name="Tamponner").click()
    expect(page.locator("#doc-modified")).to_be_visible()
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer", exact=True).click()
    for _ in range(50):
        if dialogs:
            break
        page.wait_for_timeout(100)
    assert len(dialogs) == 1, "no confirmation before invalidating the signature"
    expect(page.locator("#doc-modified")).to_be_visible()
    assert target.read_bytes() == original
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer", exact=True).click()
    expect(page.locator("#doc-modified")).to_be_hidden()
    assert len(dialogs) == 2 and all("signature numérique" in m for m in dialogs), dialogs
    assert "STAMP" in pymupdf.open(target)[0].get_text()
