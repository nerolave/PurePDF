"""Step 16, « Enregistrer » in the page keeps the protection: points 8 to 10 and 12 of the recipe.

Chromium of Playwright on the real page served: the PDF is opened by its path, the password
typed in the request of the page (cases B and C), a page turned by its command, then the buttons
« Enregistrer » and « Enregistrer sous ». No dialog (no ``dialog`` event), the notification
« Document enregistré », and the file read back by PyMuPDF in a new process (``reread`` of the
engine test) has the same protection as the original. Named ``_page`` because
``tests/test_e16_sauvegarde_protection.py`` (the engine side) holds the same basename and pytest
cannot import two test modules of one name. Captures go to ``EDITEUR_PDF_CAPTURES`` (else a
folder ``captures`` of the temporary folder of the test).
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import document
from test_e06_panneau_structure import answer_dialogs, open_path
from test_e06_protection import choose_target
from test_e16_sauvegarde_protection import (CASES, METHODS, assert_same_protection, protected_pdf,
                                            reread, _plain_writer)

STATIC = Path(__file__).resolve().parents[2] / "app" / "static"
NOT_KEPT = ("La protection de ce PDF n'a pas pu être gardée telle quelle. "
            "Le fichier d'origine est intact.")


def captures(tmp_path) -> Path:
    folder = Path(os.environ.get("EDITEUR_PDF_CAPTURES") or tmp_path / "captures")
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def open_case(page, ui, tmp_path, method: str, case: str) -> Path:
    path = tmp_path / "contrat.pdf"
    path.write_bytes(protected_pdf(METHODS[method], case))
    (tmp_path / "ref").mkdir()
    (tmp_path / "ref" / "original.pdf").write_bytes(path.read_bytes())
    open_path(page, path, CASES[case][1], ui=ui)
    return path


def turn_page(page, ui) -> None:
    ui.click_command(page, "Tourner à droite")
    expect(page.locator("#doc-modified")).to_be_visible()


def saved(page, path) -> None:
    expect(page.locator(".message.success").last).to_have_text(f"Document enregistré\u00a0: {path}")
    expect(page.locator("#doc-modified")).to_be_hidden()


def leftovers(folder: Path) -> list[str]:
    return sorted(p.name for p in folder.iterdir() if p.name.startswith(".~"))


# ---- point 8: the three cases, « Enregistrer » then « Enregistrer sous » ---------------------

@pytest.mark.parametrize("method", ["aes-256", "rc4-40"])
@pytest.mark.parametrize("case", list(CASES))
def test_save_and_save_as_keep_the_protection_without_question(page, ui, tmp_path, case, method):
    seen = answer_dialogs(page, accept=True)  # any dialog is counted (and would let it go on)
    path = open_case(page, ui, tmp_path, method, case)
    turn_page(page, ui)
    page.locator("#btn-save-menu").click()
    page.locator("#btn-save").click()
    saved(page, path)
    page.screenshot(path=str(captures(tmp_path) / f"e16-{case}-{method}-enregistrer.png"))
    other = tmp_path / "copie.pdf"
    page.locator("#btn-save-menu").click()
    page.locator("#btn-save-as").click()
    choose_target(page, other)
    saved(page, other)
    page.screenshot(path=str(captures(tmp_path) / f"e16-{case}-{method}-enregistrer-sous.png"))
    assert seen == []
    original, written, written_as = reread(tmp_path / "ref" / "original.pdf", path, other)
    for item in (written, written_as):
        assert_same_protection(original, item, case)
        assert item["rotation"] == 90
    html = page.content()
    assert "Ouvre-16a" not in html and "Droits-16b" not in html


# ---- point 9: no text of the page says that « Enregistrer » removes a protection ------------

def test_no_text_says_that_saving_removes_a_protection(page):
    core = (STATIC / "core.js").read_text(encoding="utf-8")
    pages = (STATIC / "pages.js").read_text(encoding="utf-8")
    for gone in ("l'enregistrer les retirera", "Ce PDF a été ouvert avec son mot de passe propriétaire",
                 "ne l'ouvrira plus", "Enregistrer retirera"):
        assert gone not in core and gone not in pages, gone
    # the code still given by the extract (app/engine/pages.py) speaks of the extract
    message = re.search(r'would_remove_protection: "([^"]*)"', core).group(1)
    assert "extrait" in message and "nregistr" not in message
    # the default question of writeApart (the extract); since B69 of step 25 (rule 4 of its
    # recipe), PDF to Word and PDF to images pass their own question as unprotectText
    question = re.search(r'window\.confirm\(unprotectText \|\| "([^"]*)"\)\) \{\s*Editor\.notify\("info", '
                         r'"Opération annulée\."\);\s*return null;\s*\}\s*body\.confirm_unprotect',
                         pages).group(1)
    assert "extrait" in question and "nregistr" not in question
    # the questions of B69 passed as unprotectText say the same truth, never « Enregistrer »
    forbidden = re.search(r"const COPY_FORBIDDEN = \{(.*?)\};", pages, re.S).group(1)
    asked = dict(re.findall(r'(\w+):\s*"([^"]*)"', forbidden))
    assert set(asked) == {"word", "images"}, asked
    for kind, text in asked.items():
        assert "copie" in text and "restrictions" in text and "nregistr" not in text, (kind, text)
    assert pages.count("COPY_FORBIDDEN.images") >= 1 and pages.count("COPY_FORBIDDEN.word") >= 1
    assert "would_remove_protection" not in core.split("async function sendSave", 1)[1].split(
        "async function save()", 1)[0]
    # no message of the codes says it, and the page served holds none of the old questions
    table = core.split("const MESSAGES = {", 1)[1].split("};", 1)[0]
    messages = re.findall(r':\s*"([^"]*)"', table)
    assert len(messages) > 20
    assert not [m for m in messages if "nregistr" in m and "retir" in m]
    assert "protection_not_kept" in table
    html = page.content()
    assert "l'enregistrer les retirera" not in html and "ne l'ouvrira plus" not in html


# ---- point 10: the refusal protection_not_kept, its message and the file intact -------------

@pytest.mark.parametrize("case", list(CASES))
def test_protection_not_kept_says_nothing_was_written(page, ui, tmp_path, monkeypatch, case):
    seen = answer_dialogs(page, accept=True)
    path = open_case(page, ui, tmp_path, "aes-256", case)
    turn_page(page, ui)
    before = path.read_bytes()
    # the writer of the server process (same process as the test) loses the encryption
    monkeypatch.setattr(document, "_write", _plain_writer)
    page.locator("#btn-save-menu").click()
    page.locator("#btn-save").click()
    expect(page.locator(".message.error").last).to_have_text(NOT_KEPT)
    page.screenshot(path=str(captures(tmp_path) / f"e16-{case}-repli.png"))
    expect(page.locator("#doc-modified")).to_be_visible()
    assert path.read_bytes() == before and leftovers(tmp_path) == []
    other = tmp_path / "copie.pdf"
    page.locator("#btn-save-menu").click()
    page.locator("#btn-save-as").click()
    choose_target(page, other)
    # the same message a second time: the line carries the count (notify of core.js)
    expect(page.locator(".message.error").last).to_have_attribute("data-count", "2")
    expect(page.locator(".message.error").last).to_have_text(NOT_KEPT)
    assert not other.exists() and leftovers(tmp_path) == [] and path.read_bytes() == before
    assert seen == []
    monkeypatch.undo()  # the real writer: the same click now saves
    page.locator("#btn-save-menu").click()
    page.locator("#btn-save").click()
    saved(page, path)
    assert_same_protection(*reread(tmp_path / "ref" / "original.pdf", path), case)
    with pymupdf.open(str(path)) as doc:
        assert doc.needs_pass == (case != "A")
