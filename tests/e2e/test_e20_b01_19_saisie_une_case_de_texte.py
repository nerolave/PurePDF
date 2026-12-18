"""Step 20, B01 (recette 20, point 1): a case of « Texte » with an input in progress is never lost
without a question, by a gesture of the base.

Defect (step 19, and B04 of step 03): a case of the tool « Texte » open with a text typed, or a text
of the editor reopened and changed, closes and loses its input without a word when the page
changes (a thumbnail, a press on another page, the scroll), when another document is opened
(« Ouvrir », Ctrl+O, a drop), at « Annuler » or « Rétablir », and when the window is closed.

Rule of step 21 (recette 21, points 6 to 9 and 14), which replaces the three-choice question of
step 20 (Valider, Abandonner, Revenir): the input is still never lost, but by another way. Changing
page and « Annuler » or « Rétablir » outside the case ask nothing: the case stays open on its page,
its input kept. Opening another document (« Ouvrir », Ctrl+O, a drop) and closing the window ask
« Appliquer les textes en attente ? » with « Oui », « Non » and « Annuler » (Échap as « Annuler »):
« Oui » validates the case, then the gesture goes on; a refusal of the engine (a size out of bounds)
keeps the case open and stops the gesture. « Non » drops the input (a text reopened stays as it
was), then the gesture goes on. « Annuler » stops the gesture: the case and its input stay. A case
opened and left as it was closes without a question. At the closing of the window, after « Oui » or
« Non », the question of saving of step 19 follows as before, and only when a change is not saved.

The page has no arrows and no field of page number (#zoom-page shows the zoom only): the change of
page is made by a thumbnail, a press on another page and the scroll. The tests of the real window
(closing by WM_CLOSE, as its cross and Alt+F4 do) are skipped unless EDITOR_TEST_REAL_WINDOW=1.
"""

from __future__ import annotations

import os
import time

import pymupdf
import pytest
from playwright.sync_api import expect

import test_e19_fermeture as W
import test_e19_texte_reeditable as T
from fixtures import e03_pdfs

DIALOG = "#input-dialog"
real_window = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                 reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")


def _confirms(page):
    """Native questions (window.confirm): none is expected, the question is the dialog of the page."""
    asked = []
    page.on("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    return asked


def _typed(page, ui, text="Saisie importante", fx=0.3, fy=0.3):
    """A new case of « Texte » on the current page, `text` typed and not validated."""
    ui.command(page, "Texte").click()
    T._click_at(page, fx, fy)
    serial = page.locator(T.BLOCK).last.get_attribute("data-case")
    area = page.locator(f'{T.BLOCK}[data-case="{serial}"]').get_by_label(T.AREA)
    expect(area).to_be_visible()
    area.fill(text)
    expect(area).to_have_js_property("value", text)  # precondition: typed
    return area


def _thumb(page, number):
    return page.locator(f'.thumb[data-page="{number}"]')


def _asked(page, cancel=True):
    """The question of step 21 with « Oui », « Non » and, but at saving, « Annuler »."""
    dialog = page.locator(DIALOG)
    expect(dialog).to_be_visible()
    # one text: the title in the singular too (RT3 of step 23)
    one = dialog.locator("#input-text").text_content().startswith("1 texte ")
    expect(dialog.get_by_role("heading")).to_have_text(
        "Appliquer le texte en attente\u00a0?" if one else "Appliquer les textes en attente\u00a0?")
    for name in ("Oui", "Non") + (("Annuler",) if cancel else ()):
        expect(dialog.get_by_role("button", name=name, exact=True)).to_be_visible()
    for old in ("Valider", "Abandonner", "Revenir"):
        expect(dialog.get_by_role("button", name=old, exact=True)).to_have_count(0)
    return dialog


def _answer(page, name):
    _asked(page).get_by_role("button", name=name, exact=True).click()
    expect(page.locator(DIALOG)).to_be_hidden()


def _kept(page, area, text):
    """The case and its input stay on the page shown."""
    expect(area).to_be_visible()
    expect(area).to_have_js_property("value", text)


def _no_question(page):
    page.wait_for_timeout(300)
    expect(page.locator(DIALOG)).to_be_hidden()


def _current(page):
    return page.evaluate("Editor.state.page")


def _texts(page):
    return [o["settings"]["text"] for o in T._objects(page) if o["editable"]]


# ---- a thumbnail: no question, the case stays on its page ----------------------------------------

def test_thumbnail_asks_nothing_and_the_case_waits_on_its_page(page, ui, tmp_path):
    asked = _confirms(page)
    T._open(page, ui)
    area = _typed(page, ui)
    _thumb(page, 1).click()
    expect(page.locator("#page-image")).to_have_attribute("data-page", "1")
    _no_question(page)
    expect(area).to_be_hidden()  # its page is not shown
    expect(area).to_have_js_property("value", "Saisie importante")
    page.screenshot(path=str(T._captures(tmp_path) / "e20-question-saisie.png"))
    _thumb(page, 0).click()
    expect(page.locator("#page-image")).to_have_attribute("data-page", "0")
    _kept(page, area, "Saisie importante")
    assert asked == [] and _texts(page) == []
    assert page.evaluate("Editor.state.doc.modified") is False


def test_thumbnail_then_annuler_of_the_case_drops_the_input(page, ui):
    asked = _confirms(page)
    T._open(page, ui)
    area = _typed(page, ui)
    _thumb(page, 1).click()
    expect(page.locator("#page-image")).to_have_attribute("data-page", "1")
    _thumb(page, 0).click()
    _kept(page, area, "Saisie importante")
    area.focus()
    page.keyboard.press("Escape")
    expect(page.locator(T.BLOCK)).to_have_count(0)
    assert _texts(page) == [] and asked == []
    assert page.evaluate("Editor.state.doc.modified") is False


def test_thumbnail_then_valider_writes_the_text_on_its_own_page(page, ui):
    asked = _confirms(page)
    T._open(page, ui)
    area = _typed(page, ui, "Écrit après le changement")
    _thumb(page, 2).click()
    expect(page.locator("#page-image")).to_have_attribute("data-page", "2")
    _thumb(page, 0).click()
    _kept(page, area, "Écrit après le changement")
    area.focus()
    page.keyboard.press("Control+Enter")
    expect(page.locator(".message.success").last).to_have_text("Texte ajouté.")
    expect(page.locator(T.BLOCK)).to_have_count(0)
    objs = [o for o in T._objects(page) if o["editable"]]
    assert [(o["page"], o["settings"]["text"]) for o in objs] == [(0, "Écrit après le changement")]
    assert asked == []


def test_oui_refused_by_the_engine_keeps_the_case_and_stops_the_gesture(page, ui):
    T._open(page, ui)
    area = _typed(page, ui, "Trop grand")
    page.get_by_label("Taille").fill("500")
    ui.open_bytes(page, "autre.pdf", e03_pdfs.pages_pdf())
    _answer(page, "Oui")
    expect(page.locator(".message.error").last).to_contain_text("La taille doit être comprise entre 2 et 144 points.")
    _kept(page, area, "Trop grand")
    expect(area).to_be_focused()
    page.wait_for_timeout(300)
    expect(page.locator("#doc-name")).to_have_text("e19.pdf")
    assert _current(page) == 0 and _texts(page) == []


# ---- a press on another page, the scroll --------------------------------------------------------

def test_a_press_on_another_page_and_the_scroll_keep_the_case(page, ui):
    asked = _confirms(page)
    T._open(page, ui)
    area = _typed(page, ui)
    # the scroll to the last page: the case keeps its page
    page.locator("#viewer").evaluate("(v) => { v.scrollTop = v.scrollHeight; }")
    page.wait_for_timeout(900)
    expect(area).to_have_js_property("value", "Saisie importante")
    # a press on page 3, shown by the scroll: no question, the case waits on page 1
    read = page.locator('.page-slot[data-page="2"] .page-read')
    expect(read).to_be_visible()
    read.click()
    page.wait_for_function("Editor.state.page === 2")
    _no_question(page)
    expect(area).to_have_js_property("value", "Saisie importante")
    T._go(page, 0)
    _kept(page, area, "Saisie importante")
    assert asked == [] and _texts(page) == []


# ---- another document: Ouvrir, Ctrl+O, a drop ---------------------------------------------------

def test_ouvrir_and_ctrl_o_ask_before_another_document(page, ui):
    asked = _confirms(page)
    T._open(page, ui)
    area = _typed(page, ui)
    ui.open_bytes(page, "autre.pdf", e03_pdfs.pages_pdf())
    _answer(page, "Annuler")
    _kept(page, area, "Saisie importante")
    expect(page.locator("#doc-name")).to_have_text("e19.pdf")
    # Ctrl+O outside the field, then the file chooser
    page.locator("#viewer").evaluate("() => document.activeElement.blur()")
    with page.expect_file_chooser() as chooser:
        page.keyboard.press("Control+o")
    chooser.value.set_files(files=[{"name": "autre.pdf", "mimeType": "application/pdf",
                                    "buffer": e03_pdfs.pages_pdf()}])
    _answer(page, "Non")
    ui.wait_open(page, "autre.pdf", 3)
    expect(page.locator(T.BLOCK)).to_have_count(0)
    assert asked == []


def test_a_dropped_file_asks_before_another_document(page, ui):
    T._open(page, ui)
    area = _typed(page, ui)
    page.evaluate("""(bytes) => {
        const file = new File([new Uint8Array(bytes)], 'glisse.pdf', {type: 'application/pdf'});
        const data = new DataTransfer(); data.items.add(file);
        document.getElementById('viewer').dispatchEvent(new DragEvent('drop', {dataTransfer: data, bubbles: true, cancelable: true}));
    }""", list(e03_pdfs.pages_pdf()))
    _asked(page)
    page.keyboard.press("Escape")
    expect(page.locator(DIALOG)).to_be_hidden()
    _kept(page, area, "Saisie importante")
    expect(page.locator("#doc-name")).to_have_text("e19.pdf")


# ---- Annuler and Rétablir of the bar ------------------------------------------------------------

def test_annuler_and_retablir_of_the_bar_ask_nothing_and_keep_the_case(page, ui):
    asked = _confirms(page)
    T._open(page, ui)
    T._add(page, ui, "Premier")
    area = _typed(page, ui, "Second en cours", 0.5, 0.6)
    page.locator("#btn-undo").click()
    page.wait_for_function("Editor.state.doc.can_redo === true")
    _no_question(page)
    _kept(page, area, "Second en cours")
    assert _texts(page) == []
    page.locator("#viewer").evaluate("() => document.activeElement.blur()")
    page.keyboard.press("Control+y")
    page.wait_for_function("Editor.state.doc.can_redo === false")
    _no_question(page)
    _kept(page, area, "Second en cours")
    assert _texts(page) == ["Premier"]
    assert asked == []


# ---- a text of the editor reopened ----------------------------------------------------------------

def test_a_reopened_text_unchanged_goes_without_question_changed_is_asked_and_non_keeps_it(page, ui):
    asked = _confirms(page)
    T._open(page, ui)
    T._add(page, ui, "Rouvert")
    obj = T._one(page, "Rouvert")
    # opened and left as it was: the gate of « Ouvrir » and of the closing passes without a question
    T._hover(page, obj)
    page.mouse.click(*T._centre(page, obj))
    expect(page.get_by_label(T.AREA)).to_have_js_property("value", "Rouvert")
    assert page.evaluate("Editor.mayApplyTexts(true)") is True
    expect(page.locator(DIALOG)).to_be_hidden()
    expect(page.locator(T.BLOCK)).to_have_count(0)
    # changed: asked; Non gives the text back as it was
    T._hover(page, obj)
    page.mouse.click(*T._centre(page, obj))
    area = page.get_by_label(T.AREA)
    expect(area).to_have_js_property("value", "Rouvert")
    area.fill("Rouvert puis changé")
    page.locator("#viewer").evaluate("() => document.activeElement.blur()")
    page.evaluate("() => { Editor.mayApplyTexts(true); }")  # the gate of « Ouvrir », not awaited
    _answer(page, "Non")
    assert [o for o in T._objects(page) if o["editable"]] == [obj]
    assert asked == []


# ---- the closing of the real window ---------------------------------------------------------------

def _real_typed(page, text):
    """In the real window: a case of « Texte » typed on page 1, the tool armed through its command."""
    page.get_by_role("navigation", name="Tâches").get_by_role("button", name="Ajouter", exact=True).click()
    page.locator("#side").get_by_role("button", name="Texte", exact=True).click()
    T._click_at(page, 0.3, 0.3)
    area = page.get_by_label(T.AREA)
    expect(area).to_be_visible()
    area.fill(text)
    expect(area).to_have_js_property("value", text)
    return area


@real_window
def test_real_window_annuler_keeps_the_window_and_non_closes_without_saving(browser, tmp_path):
    pdf = W._pdf(tmp_path, "saisie-fermer.pdf")
    original = pdf.read_bytes()
    with W._window(browser, tmp_path, pdf) as (proc, page):
        area = _real_typed(page, "Jamais perdu sans question")
        assert W._close_windows_of(proc.pid) >= 1
        _answer(page, "Annuler")
        time.sleep(1)  # a close that was not cancelled would end the process within this second
        assert proc.poll() is None
        _kept(page, area, "Jamais perdu sans question")
        assert W._close_windows_of(proc.pid) >= 1
        _asked(page)
        page.keyboard.press("Escape")
        time.sleep(1)
        assert proc.poll() is None
        expect(area).to_have_js_property("value", "Jamais perdu sans question")
        # Non, the document has no other change: the window closes, nothing asked
        assert W._close_windows_of(proc.pid) >= 1
        _asked(page).get_by_role("button", name="Non", exact=True).click()
        assert proc.wait(timeout=30) == 0
    assert pdf.read_bytes() == original


@real_window
def test_real_window_oui_then_the_question_of_saving_follows(browser, tmp_path):
    pdf = W._pdf(tmp_path, "saisie-valider.pdf")
    with W._window(browser, tmp_path, pdf) as (proc, page):
        _real_typed(page, "Validé à la fermeture")
        assert W._close_windows_of(proc.pid) >= 1
        _answer(page, "Oui")
        expect(page.locator(W.DIALOG)).to_be_visible(timeout=15000)  # the question of step 19
        page.locator(W.DIALOG).get_by_role("button", name="Enregistrer", exact=True).click()
        assert proc.wait(timeout=30) == 0
    assert "Validé à la fermeture" in pymupdf.open(pdf)[0].get_text()
