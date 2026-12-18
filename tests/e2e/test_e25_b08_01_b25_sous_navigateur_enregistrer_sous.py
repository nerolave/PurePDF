"""Step 25, B08 (01/B25): in a browser, « Enregistrer sous » proposes a relative name, written in
the current folder of the server.

Defect: a document opened by the file field (bytes, no path) has the name ``doc.pdf`` for only
suggestion; Ctrl+S then « Valider » without changing it sent that relative name, and the server
wrote the file in the folder it was started from.

Expected (point 7 of recipe 25, browser only): the path dialog of the page refuses a path that
is not complete (a drive letter, then a folder): it stays open with a French message, nothing
is written; a complete path is then saved. The window, which goes through the dialog of
Windows, does not change.
"""

from __future__ import annotations

import os
from pathlib import Path

from playwright.sync_api import expect

from fixtures import e02_pdfs as e02
from fixtures import e25_m3_pdfs as f


def test_a_relative_path_is_refused_by_the_dialog_and_nothing_written(page, tmp_path, monkeypatch):
    cwd = tmp_path / "server-cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)  # the server runs in this process: a relative name would land here
    if Path(os.getcwd()) != cwd:
        raise RuntimeError("the folder of the server was not changed")
    e02.open_doc(page, f.words_pdf(), "doc.pdf")
    page.keyboard.press("Control+s")
    dialog = page.locator("#save-dialog")
    expect(dialog).to_be_visible()
    field = page.get_by_label("Chemin du fichier")
    expect(field).to_have_value("doc.pdf")
    page.get_by_role("button", name="Valider").click()
    expect(dialog).to_be_visible()
    expect(page.locator("#save-error")).to_be_visible()
    expect(page.locator("#save-error")).to_contain_text("chemin complet")
    expect(field).to_have_value("doc.pdf")
    assert not (cwd / "doc.pdf").exists(), "the relative name was written in the folder of the server"
    target = tmp_path / "saved" / "doc.pdf"
    target.parent.mkdir()
    field.fill(str(target))
    page.get_by_role("button", name="Valider").click()
    e02.wait_message(page, "success", "Document enregistré")
    assert target.exists() and not (cwd / "doc.pdf").exists()


def test_every_incomplete_spelling_is_refused(page, tmp_path, monkeypatch):
    cwd = tmp_path / "server-cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    e02.open_doc(page, f.words_pdf(), "doc.pdf")
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    field = page.get_by_label("Chemin du fichier")
    for value in ["doc.pdf", ".\\doc.pdf", "..\\doc.pdf", "\\doc.pdf", "C:doc.pdf", "sous\\doc.pdf"]:
        field.fill(value)
        page.get_by_role("button", name="Valider").click()
        expect(page.locator("#save-dialog")).to_be_visible()
        expect(page.locator("#save-error")).to_be_visible()
    assert list(cwd.iterdir()) == [] and list(tmp_path.iterdir()) == [cwd]


def test_the_message_is_gone_at_the_next_opening(page, tmp_path):
    e02.open_doc(page, f.words_pdf(), "doc.pdf")
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill("sous-dossier\\doc.pdf")
    page.get_by_role("button", name="Valider").click()
    expect(page.locator("#save-error")).to_be_visible()
    page.locator("#save-dialog").get_by_role("button", name="Fermer", exact=True).last.click()
    expect(page.locator("#save-dialog")).to_be_hidden()
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    expect(page.locator("#save-dialog")).to_be_visible()
    expect(page.locator("#save-error")).to_be_hidden()
