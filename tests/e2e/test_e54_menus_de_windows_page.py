"""Step 54, the page: what the menu of Windows asks on a first launch (points 2, 3 and 4).

The window puts the action in the fragment of the address of the page (``e54assemble``: the list
of the paths in JSON; ``e54cherchable``: one path); ``app/static/assembler.js`` reads it once and
does what the user would do: one new unnamed document of every file chosen, or the file opened then
« Reconnaissance Textuelle du document (OCR) ». Here the page is Chromium on the real server, no window of pywebview: the
part of the tabs is not reached (``tests/test_e54_ligne_de_commande.py`` proves the pipe).
"""

from __future__ import annotations

import json
from urllib.parse import quote

import pytest
from playwright.sync_api import expect

from app.engine import document, ocr
from fixtures import e05_pdfs, e54_pdfs


def tess() -> str:
    found = e05_pdfs.tessdata_dir()
    assert found is not None, "no tessdata folder with fra and eng above tests/"
    return str(found)


def launched(make_page, server, **asked):
    """The page as a first launch of the window opens it, with the action of the menu."""
    page = make_page(server, wait_ready=False)
    extra = "".join(f"&{key}={quote(value, safe='')}" for key, value in asked.items())
    page.goto(server.page_url + extra)
    page.wait_for_function("window.Editor && Editor.ready && Editor.e54")
    return page


def texts() -> list[str]:
    with document.locked() as doc:
        return e54_pdfs.page_texts(doc)


@pytest.fixture
def chosen(tmp_path):
    return e54_pdfs.write_set(tmp_path / "choix", {
        "Page 10.pdf": e54_pdfs.labelled("dix"),
        "page 2.pdf": e54_pdfs.labelled("deux", 2),
        "protege.pdf": e54_pdfs.protected(),
        "notes.pdf": e54_pdfs.not_a_pdf(),
    })


def test_the_files_chosen_become_one_new_document(make_page, server, ui, chosen):
    paths = [str(p) for p in chosen.values()]
    page = launched(make_page, server, e54assemble=json.dumps(paths))
    ui.wait_open(page, "Sans titre.pdf", 3)
    expect(page.locator(".message.success").last).to_have_text(
        "Nouveau document de 3 pages assemblé à partir de 2 fichiers (non enregistré).")
    expect(page.locator(".message.warning").last).to_have_text(
        "Ces fichiers n'ont pas été assemblés\u00a0: « notes.pdf » (n'est pas un PDF), "
        "« protege.pdf » (protégé par un mot de passe).")
    expect(page.locator("#doc-modified")).to_be_visible()
    assert texts() == ["deux p1", "deux p2", "dix p1"]
    assert "e54assemble" not in page.evaluate("location.hash")  # read once: a reload does not do it again
    assert e54_pdfs.PASSWORD not in page.content()


def test_no_file_readable_says_which_and_opens_nothing(make_page, server, chosen):
    paths = [str(chosen["protege.pdf"]), str(chosen["notes.pdf"])]
    page = launched(make_page, server, e54assemble=json.dumps(paths))
    expect(page.locator(".message.error").last).to_have_text(
        "Aucun fichier n'a pu être assemblé\u00a0: « notes.pdf » (n'est pas un PDF), "
        "« protege.pdf » (protégé par un mot de passe).")
    assert not document.info()["open"]


def test_a_document_with_changes_not_saved_is_kept(make_page, server, ui, chosen):
    page = make_page(server)
    ui.open_bytes(page, "courant.pdf", e54_pdfs.labelled("courant"))
    ui.wait_open(page, "courant.pdf", 1)
    document.apply("touch", lambda doc: doc[0].insert_text((20, 120), "ajout"), label="Essai")
    page.evaluate("Editor.refresh()")
    expect(page.locator("#doc-modified")).to_be_visible()
    page.evaluate("(paths) => Editor.e54.assemble(paths)", [str(chosen["page 2.pdf"])])
    expect(page.locator(".message.warning").last).to_contain_text("modifications non enregistrées")
    ui.wait_open(page, "courant.pdf", 1)


def test_searchable_recognises_a_scan(monkeypatch, make_page, server, ui, tmp_path):
    monkeypatch.setenv(ocr.ENV, tess())
    scan = e54_pdfs.write_set(tmp_path / "choix", {"scan.pdf": e05_pdfs.mixed_pdf()})["scan.pdf"]
    before = scan.read_bytes()
    page = launched(make_page, server, e54cherchable=str(scan))
    ui.wait_open(page, "scan.pdf", 3)
    expect(page.locator(".message.success").last).to_have_text(
        "1 page reconnue (1). Pages laissées de côté\u00a0: 2 (aucun texte nouveau), 3 (rien à lire).", timeout=60000)
    expect(page.locator("#doc-modified")).to_be_visible()
    with document.locked() as doc:
        assert "Facture" in doc[0].get_text()
    assert scan.read_bytes() == before  # the file chosen is never saved by itself


def test_searchable_on_a_pdf_with_text_says_so(monkeypatch, make_page, server, ui, tmp_path):
    monkeypatch.setenv(ocr.ENV, tess())
    made = e54_pdfs.write_set(tmp_path / "choix", {"logiciel.pdf": e05_pdfs.software_pdf()})["logiciel.pdf"]
    page = launched(make_page, server, e54cherchable=str(made))
    ui.wait_open(page, "logiciel.pdf", 1)
    expect(page.locator(".message.info").last).to_have_text(
        "Aucun texte nouveau trouvé\u00a0: le texte de chaque page est déjà détecté, ou la page est vide.")
    expect(page.locator("#doc-modified")).to_be_hidden()
