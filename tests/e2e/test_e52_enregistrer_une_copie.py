"""Step 52, point 6: the name proposed by « Enregistrer sous », in the page.

« Enregistrer une copie » left the bar on 2026-12-10 (one button « Enregistrer » and its menu,
decision of the human); the copy itself stays proven by tests/test_e52_moteur.py.

In a browser the save dialog is the text field of the page (#save-dialog): its value is the name
proposed, the path typed is the place of the copy.
"""

from __future__ import annotations

from datetime import date

from playwright.sync_api import expect

from conftest import open_bytes_in_page, wait_open
from fixtures import e52_pdfs


def _open_path(page, path) -> None:
    page.evaluate("(p) => Editor._openPath(p)", str(path))


def _proposed(page, button: str) -> str:
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name=button, exact=True).click()
    dialog = page.locator("#save-dialog")
    expect(dialog).to_be_visible()
    value = page.locator("#save-input").input_value()
    dialog.get_by_role("button", name="Fermer", exact=True).last.click()
    expect(dialog).to_be_hidden()
    return value


def _dated(page, button: str) -> tuple[str, set[str]]:
    """The name proposed and the dates of the day read before and after the gesture (B01): a
    midnight passed during it never fails the test."""
    before = date.today().isoformat()
    value = _proposed(page, button)
    return value, {before, date.today().isoformat()}


def test_point6_a_document_without_a_name_gets_the_date_and_its_title(page):
    page.get_by_role("button", name="Nouvelle page vierge", exact=True).first.click()
    expect(page.locator("#doc-name")).to_have_text("Sans titre.pdf")
    for button in ("Enregistrer sous…",):
        assert _proposed(page, button) == "Sans titre.pdf", button
    page.on("dialog", lambda d: d.accept())
    open_bytes_in_page(page, "document.pdf", e52_pdfs.healthy())
    wait_open(page, "document.pdf", 3)
    for button in ("Enregistrer sous…",):
        name, days = _dated(page, button)
        assert name in {f"{day} {e52_pdfs.TITLE}.pdf" for day in days}, (button, name, days)
    open_bytes_in_page(page, "document.pdf", e52_pdfs.untitled_long_line())
    wait_open(page, "document.pdf", 2)
    name, days = _dated(page, "Enregistrer sous…")
    assert any(name.startswith(f"{day} Devis client Durand urgent a b c d e f") for day in days), (name, days)
    assert name.endswith(".pdf")
    assert not any(c in name for c in '<>:"/\\|?*') and len(name) <= 11 + 60 + 4


def test_point6_a_document_with_a_name_keeps_it(page, tmp_path):
    open_bytes_in_page(page, "facture.pdf", e52_pdfs.healthy())
    wait_open(page, "facture.pdf", 3)
    for button in ("Enregistrer sous…",):
        assert _proposed(page, button) == "facture.pdf", button
    original = tmp_path / "rapport.pdf"
    original.write_bytes(e52_pdfs.healthy())
    _open_path(page, original)
    wait_open(page, "rapport.pdf", 3)
    for button in ("Enregistrer sous…",):
        assert _proposed(page, button) == str(original), button
