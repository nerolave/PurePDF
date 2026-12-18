"""Step 51, point 9: metadata typed in « Structure » and not applied are applied before
« Enregistrer » and « Enregistrer sous », as one step of the history, and are no longer lost
by the message « Le document a changé entre-temps »."""

from __future__ import annotations

from urllib.parse import urlparse

import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import document
from fixtures import e06_pdfs
from volet_droit import toggle_panel

CHANGED = "Le document a changé entre-temps\u00a0: saisissez de nouveau les métadonnées."
TITLE = "Rapport corrigé"
AUTHOR = "Zoé Lefèvre"
METADATA = "/api/structure/metadata"


def panel(page):
    return page.locator("#panel-structure")


def open_full(page, ui, tmp_path) -> str:
    path = tmp_path / "rapport.pdf"
    path.write_bytes(e06_pdfs.CASES["full"]())
    page.evaluate("p => { window.__opened = Editor._openPath(p); }", str(path))
    page.wait_for_function("window.__opened && Editor.state.doc && Editor.state.doc.path")
    ui.open_task(page, "Structure")
    expect(panel(page).get_by_role("heading", name="Objets")).to_be_visible()
    return str(path)


def type_two(page) -> None:
    page.locator("#structure-title").fill(TITLE)
    page.locator("#structure-author").fill(AUTHOR)


def count_calls(page) -> list:
    calls = []
    page.on("request", lambda r: calls.append(r) if urlparse(r.url).path == METADATA else None)
    return calls


def saved_ok(page) -> None:
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    expect(page.locator("#doc-modified")).to_be_hidden()


def metadata_of(path) -> dict:
    return pymupdf.open(path).metadata


@pytest.mark.parametrize("away", ["none", "task", "closed"])
def test_ctrl_s_applies_what_was_typed_shown_or_not(page, ui, tmp_path, away):
    path = open_full(page, ui, tmp_path)
    calls = count_calls(page)
    type_two(page)
    if away == "task":
        ui.open_task(page, "Pages")
        expect(page.locator("#structure-title")).to_be_hidden()
    elif away == "closed":
        toggle_panel(page)
        expect(page.locator("#app-frame")).to_have_attribute("data-volet", "ferme")
    page.evaluate("document.activeElement && document.activeElement.blur()")
    page.keyboard.press("Control+s")
    saved_ok(page)
    meta = metadata_of(path)
    assert meta["title"] == TITLE and meta["author"] == AUTHOR
    assert meta["subject"] == e06_pdfs.METADATA["subject"]  # untouched, kept
    assert len(calls) == 1
    expect(page.get_by_text(CHANGED)).to_have_count(0)
    # one step of the history, the one of « Appliquer les métadonnées »
    assert page.evaluate("Editor.state.doc.undo_label") == "Modification des métadonnées"
    with document.locked() as doc:
        assert doc.metadata["title"] == TITLE
    page.evaluate("document.activeElement && document.activeElement.blur()")
    page.keyboard.press("Control+z")
    page.wait_for_function("!Editor.state.doc.can_undo")
    with document.locked() as doc:
        assert doc.metadata["title"] == e06_pdfs.METADATA["title"]


def test_save_as_applies_them_once_even_when_the_body_is_sent_again(page, ui, tmp_path):
    open_full(page, ui, tmp_path)
    calls = count_calls(page)
    type_two(page)
    target = tmp_path / "existe.pdf"
    target.write_bytes(b"%PDF-1.4 placeholder")
    page.on("dialog", lambda d: d.accept())  # « existe déjà. Le remplacer ? »
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(target))
    page.get_by_role("button", name="Valider").click()
    saved_ok(page)
    assert metadata_of(target)["title"] == TITLE
    assert len(calls) == 1
    expect(page.get_by_text(CHANGED)).to_have_count(0)


def test_nothing_typed_nothing_applied(page, ui, tmp_path):
    path = open_full(page, ui, tmp_path)
    calls = count_calls(page)
    ui.click_command(page, "Tourner à gauche")
    expect(page.locator("#doc-modified")).to_be_visible()
    page.evaluate("document.activeElement && document.activeElement.blur()")
    page.keyboard.press("Control+s")
    saved_ok(page)
    assert calls == []
    assert page.evaluate("Editor.state.doc.undo_label") != "Modification des métadonnées"
    assert metadata_of(path)["title"] == e06_pdfs.METADATA["title"]


def test_a_save_stopped_by_another_watcher_loses_nothing(page, ui, tmp_path):
    """A watcher after this one stops the first save (as the reminder of the required fields may):
    what was typed is applied already, and the second save writes it."""
    path = open_full(page, ui, tmp_path)
    page.evaluate("""() => { let first = true;
      Editor.watchCalls({ before: (p) => { if (p !== '/api/document/save' || !first) return true;
        first = false; return false; } }); }""")
    type_two(page)
    page.evaluate("document.activeElement && document.activeElement.blur()")
    page.keyboard.press("Control+s")
    page.wait_for_function("Editor.state.doc.undo_label === 'Modification des métadonnées'")
    expect(page.locator("#structure-title")).to_have_value(TITLE)
    expect(page.get_by_text(CHANGED)).to_have_count(0)
    assert metadata_of(path)["title"] == e06_pdfs.METADATA["title"]  # not saved yet
    page.keyboard.press("Control+s")
    saved_ok(page)
    assert metadata_of(path)["title"] == TITLE


def test_the_message_stays_for_another_change(page, ui, tmp_path):
    open_full(page, ui, tmp_path)
    type_two(page)
    ui.click_command(page, "Tourner à gauche")
    expect(page.locator(".message.error").last).to_have_text(CHANGED)
