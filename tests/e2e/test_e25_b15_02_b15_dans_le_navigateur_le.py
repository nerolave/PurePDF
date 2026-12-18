"""Step 25, B15 (02/B15): in the browser, the name proposed for an extract (doc_extrait.pdf) is
relative and is written in the working folder of the server.

Defect: ``suggested()`` of ``pages.js`` builds the name from the name of a document opened by
bytes (no path); « Valider » without changing it sent that relative name, which
``check_target`` made absolute in the folder of the server (``os.path.abspath``). The same for
PDF to Word and PDF to images.

Expected (point 7 of recipe 25, browser only, same cause as 01/B25): a path chosen by the
human. The path dialog of the page refuses a path that is not complete, stays open with a
French message, and nothing is written; a complete path is then written.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from playwright.sync_api import expect

from fixtures import e02_pdfs as e02
from fixtures import e25_m3_pdfs as f


def _open_dialog(page, ui, what):
    if what == "extract":
        e02.thumb(page, 1).click(button="right")
        page.get_by_role("menuitem", name="Enregistrer dans un nouveau PDF", exact=True).click()
    elif what == "word":
        ui.command(page, "PDF vers Word").click()
        page.locator("#pages-word-dialog button[value=ok]").click()  # step 53: confirm the scope window
    else:
        ui.command(page, "PDF vers images").click()
        page.get_by_role("dialog", name="PDF vers images").get_by_role(
            "button", name="Choisir le fichier").click()


@pytest.mark.parametrize("what,suggested,name,done", [
    ("extract", "doc_extrait.pdf", "extrait.pdf", "enregistrée dans"),
    ("word", "doc.docx", "doc.docx", "Document Word écrit"),
    ("images", "doc.png", "doc.png", "fichier PNG écrit"),
])
def test_the_relative_name_proposed_is_refused_and_nothing_written(page, tmp_path, ui, monkeypatch,
                                                                    what, suggested, name, done):
    cwd = tmp_path / "server-cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)  # the server runs in this process: a relative name would land here
    if Path(os.getcwd()) != cwd:
        raise RuntimeError("the folder of the server was not changed")
    e02.open_doc(page, f.words_pdf(), "doc.pdf")
    _open_dialog(page, ui, what)
    field = page.get_by_label("Chemin du fichier")
    expect(field).to_have_value(suggested)
    page.get_by_role("button", name="Valider").click()
    expect(page.locator("#save-dialog")).to_be_visible()
    expect(page.locator("#save-error")).to_contain_text("chemin complet")
    assert list(cwd.iterdir()) == [], "a file was written in the folder of the server"
    out = tmp_path / "out"
    out.mkdir()
    field.fill(str(out / name))
    page.get_by_role("button", name="Valider").click()
    e02.wait_message(page, "success", done)
    assert list(out.iterdir()) and list(cwd.iterdir()) == []
