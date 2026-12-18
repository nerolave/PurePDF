"""Step 21: the question of the texts in progress (recette 21, points 8 to 10).

« Enregistrer », « Enregistrer sous » and Ctrl+S ask « Appliquer les textes en attente ? » without
« Annuler » (Échap does nothing); opening another document (« Ouvrir », Ctrl+O, a drop) asks it with
« Annuler », before any other question; « Oui » validates, « Non » drops the cases in progress; a
validation refused stops the gesture. The closing of the real window (WM_CLOSE, as its cross and
Alt+F4) is skipped unless EDITOR_TEST_REAL_WINDOW=1 (model: tests/e2e/test_e19_fermeture.py).
"""

from __future__ import annotations

import os
import time

import pymupdf
import pytest
from playwright.sync_api import expect

import test_e19_fermeture as W
import test_e19_texte_reeditable as T
import test_e21_cases_multiples as C
from fixtures import e03_pdfs

DIALOG = "#input-dialog"
real_window = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                 reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")


def asked(page, pages, count, cancel):
    """The question of the texts in progress, its count and its pages; « Annuler » when `cancel`."""
    dialog = page.locator(DIALOG)
    expect(dialog).to_be_visible()
    # one text: the title in the singular too (RT3 of step 23)
    expect(dialog.get_by_role("heading")).to_have_text(
        "Appliquer le texte en attente\u00a0?" if count == 1 else "Appliquer les textes en attente\u00a0?")
    words = ("1 texte est en attente" if count == 1 else f"{count} textes sont en attente") + ", " + pages
    expect(dialog).to_contain_text(words)
    expect(dialog.get_by_role("button", name="Oui", exact=True)).to_be_visible()
    expect(dialog.get_by_role("button", name="Non", exact=True)).to_be_visible()
    cancel_button = dialog.get_by_role("button", name="Annuler", exact=True)
    if cancel:
        expect(cancel_button).to_be_visible()
    else:
        expect(cancel_button).to_be_hidden()
    for old in ("Valider", "Abandonner", "Revenir"):
        expect(dialog.get_by_role("button", name=old, exact=True)).to_have_count(0)
    return dialog


def answer(page, name):
    page.locator(DIALOG).get_by_role("button", name=name, exact=True).click()
    expect(page.locator(DIALOG)).to_be_hidden()


def save_path(page, path):
    page.get_by_label("Chemin du fichier").fill(str(path))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")


def texts(page):
    return sorted(o["settings"]["text"] for o in C.editable(page))


def file_text(path):
    return "".join(p.get_text() for p in pymupdf.open(path))


def test_enregistrer_asks_without_annuler_escape_oui_and_non(page, ui, tmp_path):
    state = C.confirms(page)
    T._open(page, ui)
    C.arm(page, ui)
    C.lay(page, 0.2, 0.2, "Premier en attente")
    T._go(page, 2)
    area = C.lay(page, 0.3, 0.5, "Second en attente")
    # Enregistrer sous: asked without Annuler; Échap does nothing (no save, the cases kept)
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    asked(page, "pages 1 et 3", 2, cancel=False)
    page.keyboard.press("Escape")
    expect(page.locator(DIALOG)).to_be_hidden()
    expect(page.get_by_role("dialog", name="Enregistrer sous")).to_be_hidden()
    expect(page.locator(C.CASE)).to_have_count(2)
    expect(area).to_have_js_property("value", "Second en attente")
    assert texts(page) == [] and page.evaluate("Editor.state.doc.path") is None
    # Oui: both validated (blue), then saved
    out = tmp_path / "e21-oui.pdf"
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    answer(page, "Oui")
    save_path(page, out)
    expect(page.locator(C.CASE)).to_have_count(0)
    assert texts(page) == ["Premier en attente", "Second en attente"]
    assert "Premier en attente" in file_text(out) and "Second en attente" in file_text(out)
    # Ctrl+S with a new case: Non drops it, then saves the blue texts. A blue text validated
    # since the save tells a save from none (B01): the messages add up into one line with its
    # count (core.js notify), and the file read back must hold the new blue text.
    saved = page.locator(".message.success", has_text="Document enregistré")
    expect(saved).to_have_attribute("data-count", "1")
    C.arm(page, ui)
    C.lay(page, 0.2, 0.8, "Bleu avant Non").press("Control+Enter")
    expect(page.locator(".message.success").last).to_have_text("Texte ajouté.")
    assert "Bleu avant Non" not in file_text(out)
    area = C.lay(page, 0.6, 0.7, "Jeté par Non")
    area.press("Control+s")
    asked(page, "page 3", 1, cancel=False)
    answer(page, "Non")
    expect(saved).to_have_attribute("data-count", "2")
    expect(page.locator(C.CASE)).to_have_count(0)
    page.wait_for_function("Editor.state.doc && Editor.state.doc.modified === false")
    assert "Jeté par Non" not in file_text(out)
    assert "Premier en attente" in file_text(out) and "Bleu avant Non" in file_text(out)
    # Enregistrer with an empty case only: no question, the case closes
    C.lay(page, 0.6, 0.7, "")
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer", exact=True).click()
    page.wait_for_timeout(400)
    expect(page.locator(DIALOG)).to_be_hidden()
    expect(page.locator(C.CASE)).to_have_count(0)
    assert state["asked"] == []


def test_a_reopened_text_changed_is_asked_unchanged_is_not(page, ui, tmp_path):
    C.confirms(page)
    T._open(page, ui)
    T._add(page, ui, "Rouvert", 0.2, 0.2)
    obj = T._one(page, "Rouvert")
    out = tmp_path / "e21-rouvert.pdf"
    T._save_as(page, out)
    # reopened, unchanged: Enregistrer asks nothing
    T._hover(page, obj)  # the page knows the text again: a click before its reading lays a new case
    page.mouse.click(*T._centre(page, obj))
    area = page.locator(f"{C.CASE}.e19-editing").get_by_label(T.AREA)
    expect(area).to_have_js_property("value", "Rouvert")
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer", exact=True).click()
    page.wait_for_timeout(400)
    expect(page.locator(DIALOG)).to_be_hidden()
    # still retouchable after Enregistrer (point 4): reopened and changed, then asked; Non keeps it as it was
    T._hover(page, obj)
    page.mouse.click(*T._centre(page, obj))
    area = page.locator(f"{C.CASE}.e19-editing").get_by_label(T.AREA)
    area.fill("Rouvert et changé")
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer", exact=True).click()
    asked(page, "page 1", 1, cancel=False)
    answer(page, "Non")
    expect(page.locator(C.CASE)).to_have_count(0)
    assert texts(page) == ["Rouvert"]
    # again, Oui: the change is written
    T._hover(page, obj)
    page.mouse.click(*T._centre(page, obj))
    page.locator(f"{C.CASE}.e19-editing").get_by_label(T.AREA).fill("Rouvert et changé")
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer", exact=True).click()
    answer(page, "Oui")
    expect(page.locator(".message.success", has_text="Texte modifié.")).to_have_count(1)
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    assert texts(page) == ["Rouvert et changé"]
    assert "Rouvert et changé" in file_text(out)


def test_ouvrir_asks_with_annuler_before_the_question_of_changes(page, ui):
    state = C.confirms(page)
    T._open(page, ui)
    C.arm(page, ui)
    area = C.lay(page, 0.2, 0.2, "Avant d'ouvrir")
    # Ouvrir: Annuler keeps the document and the case
    ui.open_bytes(page, "autre.pdf", e03_pdfs.pages_pdf())
    asked(page, "page 1", 1, cancel=True)
    answer(page, "Annuler")
    expect(page.locator("#doc-name")).to_have_text("e19.pdf")
    expect(area).to_have_js_property("value", "Avant d'ouvrir")
    expect(area).to_be_focused()
    # Ctrl+O, Échap: the same
    page.locator("#viewer").evaluate("() => document.activeElement.blur()")
    with page.expect_file_chooser() as chooser:
        page.keyboard.press("Control+o")
    chooser.value.set_files(files=[{"name": "autre.pdf", "mimeType": "application/pdf",
                                    "buffer": e03_pdfs.pages_pdf()}])
    asked(page, "page 1", 1, cancel=True)
    page.keyboard.press("Escape")
    expect(page.locator(DIALOG)).to_be_hidden()
    expect(page.locator("#doc-name")).to_have_text("e19.pdf")
    # a dropped file, Oui: validated, then the question of the changes not saved (accepted), then opened
    assert state["asked"] == []
    page.evaluate("""(bytes) => {
        const file = new File([new Uint8Array(bytes)], 'glisse.pdf', {type: 'application/pdf'});
        const data = new DataTransfer(); data.items.add(file);
        document.getElementById('viewer').dispatchEvent(new DragEvent('drop', {dataTransfer: data, bubbles: true, cancelable: true}));
    }""", list(e03_pdfs.pages_pdf()))
    asked(page, "page 1", 1, cancel=True)
    assert state["asked"] == []  # this question comes before any other
    answer(page, "Oui")
    ui.wait_open(page, "glisse.pdf", 3)
    assert len(state["asked"]) == 1 and "modifications non enregistrées" in state["asked"][0]
    expect(page.locator(C.CASE)).to_have_count(0)
    assert texts(page) == []
    # in the new document, Non: no question of changes (nothing validated), opened, no case left
    C.arm(page, ui)
    C.lay(page, 0.4, 0.4, "Jeté à l'ouverture")
    ui.open_bytes(page, "troisieme.pdf", e03_pdfs.pages_pdf())
    answer(page, "Non")
    ui.wait_open(page, "troisieme.pdf", 3)
    expect(page.locator(C.CASE)).to_have_count(0)
    assert len(state["asked"]) == 1 and texts(page) == []


def test_a_validation_refused_stops_the_gesture(page, ui):
    C.confirms(page)
    T._open(page, ui)
    C.arm(page, ui)
    C.lay(page, 0.2, 0.2, "Valable")
    T._go(page, 1)
    area = C.lay(page, 0.3, 0.3, "Trop grand")
    C.fmt(page).get_by_label("Taille").fill("500")
    T._go(page, 0)
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    asked(page, "pages 1 et 2", 2, cancel=False)
    answer(page, "Oui")
    expect(page.locator(".message.error").last).to_contain_text("La taille doit être comprise entre 2 et 144 points.")
    # the refused case stays orange, its page shown, the focus in its field; the valid one is blue
    expect(page.locator("#page-image")).to_have_attribute("data-page", "1")
    expect(area).to_be_visible()
    expect(area).to_have_js_property("value", "Trop grand")
    expect(area).to_be_focused()
    expect(page.get_by_role("dialog", name="Enregistrer sous")).to_be_hidden()
    assert texts(page) == ["Valable"]
    assert page.evaluate("Editor.state.doc.path") is None


# ---- the closing of the real window ---------------------------------------------------------------

def real_typed(page, text):
    page.get_by_role("navigation", name="Tâches").get_by_role("button", name="Ajouter", exact=True).click()
    page.locator("#side").get_by_role("button", name="Texte", exact=True).click()
    T._click_at(page, 0.3, 0.3)
    area = page.get_by_label(T.AREA)
    expect(area).to_be_visible()
    area.fill(text)
    expect(area).to_have_js_property("value", text)
    return area


@real_window
def test_real_window_annuler_keeps_it_non_closes_without_saving(browser, tmp_path):
    pdf = W._pdf(tmp_path, "attente-fermer.pdf")
    original = pdf.read_bytes()
    with W._window(browser, tmp_path, pdf) as (proc, page):
        area = real_typed(page, "Jamais perdu sans question")
        assert W._close_windows_of(proc.pid) >= 1
        asked(page, "page 1", 1, cancel=True)
        answer(page, "Annuler")
        time.sleep(1)  # a close that was not cancelled would end the process within this second
        assert proc.poll() is None
        expect(area).to_have_js_property("value", "Jamais perdu sans question")
        assert W._close_windows_of(proc.pid) >= 1
        asked(page, "page 1", 1, cancel=True)
        page.keyboard.press("Escape")
        time.sleep(1)
        assert proc.poll() is None
        expect(area).to_have_js_property("value", "Jamais perdu sans question")
        # Non, the document has no other change: the window closes, nothing asked
        assert W._close_windows_of(proc.pid) >= 1
        answer(page, "Non")
        assert proc.wait(timeout=30) == 0
    assert pdf.read_bytes() == original


@real_window
def test_real_window_oui_then_the_question_of_saving_follows(browser, tmp_path):
    pdf = W._pdf(tmp_path, "attente-oui.pdf")
    with W._window(browser, tmp_path, pdf) as (proc, page):
        real_typed(page, "Validé à la fermeture")
        assert W._close_windows_of(proc.pid) >= 1
        asked(page, "page 1", 1, cancel=True)
        answer(page, "Oui")
        expect(page.locator(W.DIALOG)).to_be_visible(timeout=15000)  # the question of step 19
        page.locator(W.DIALOG).get_by_role("button", name="Enregistrer", exact=True).click()
        assert proc.wait(timeout=30) == 0
    assert "Validé à la fermeture" in pymupdf.open(pdf)[0].get_text()
