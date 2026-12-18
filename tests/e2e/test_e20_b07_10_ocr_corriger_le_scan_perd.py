"""Step 20, B07 (the OCR of step 10, recette 20 point 7): « Corriger le scan » asks before it drops a
typed text.

Defect: a word of a scan chosen with « Corriger le scan », a new text typed in « Texte corrigé »:
another word chosen, a task of the rail, the back button « Retour à Corriger », the thumbnail of
another page, another document opened, Échap outside the field and the button of the tool drop
the word and the typed text, no question (only another tool asked, B42 of step 09).

Expected: each asks « Abandonner le texte en cours de modification ? »; refused, the word, its
frame and the typed text stay, the focus back in the field, the caret at the end; accepted, the
gesture is done. Without a typed text, nothing is asked.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from app.engine import document, ocr
from fixtures import e03_pdfs, e05_pdfs
from test_e05_corriger import activate, click_word, open_pdf, tess

QUESTION = "Abandonner le texte en cours de modification\u00a0?"
TYPED = "Corrigé"


@pytest.fixture(scope="module")
def two_pages():
    """The scan of two pages after the OCR, run once."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv(ocr.ENV, tess())
        document.close()
        document.open_bytes(e05_pdfs.two_pages_pdf(), name="deux.pdf")
        ocr.recognise()
        with document.locked() as doc:
            data = doc.tobytes()
        document.close()
    return data


@pytest.fixture
def scan_page(monkeypatch, make_page, server):
    monkeypatch.setenv(ocr.ENV, tess())
    return make_page(server)


def _typed(page, ui, data, questions, accept, typed=True):
    def answer(dialog):
        questions.append(dialog.message)
        dialog.accept() if accept else dialog.dismiss()

    page.on("dialog", answer)
    open_pdf(page, ui, "deux.pdf", data, pages=2)
    activate(page, ui=ui)
    click_word(page, data, "Contrat")
    field = page.get_by_label("Texte corrigé")
    expect(page.locator("#ocr-frame")).to_be_visible()
    if typed:
        page.keyboard.type(TYPED)
        expect(field).to_have_value(TYPED)  # precondition: a new text typed
    assert questions == [], questions
    return field


def _other_word(page, data):
    from test_e05_corriger import click_at, displayed

    r, width = displayed(data, "signé")
    click_at(page, (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2, width)


def _rail(page, name):
    return page.get_by_role("navigation", name="Tâches").get_by_role("button", name=name, exact=True)


GESTURES = {
    "autre_mot": lambda page, ui, data: _other_word(page, data),
    "rail": lambda page, ui, data: _rail(page, "Pages").click(),
    "retour": lambda page, ui, data: page.locator("#panel-slot .ph .back").click(),
    "vignette": lambda page, ui, data: page.locator('.thumb[data-page="1"]').click(),
    "echap": lambda page, ui, data: (page.locator("#btn-zoom-in").focus(), page.keyboard.press("Escape")),
    "bouton_outil": lambda page, ui, data: page.evaluate("document.getElementById('tool-ocr-fix').click()"),
}


@pytest.mark.parametrize("gesture", list(GESTURES))
def test_a_gesture_refused_keeps_the_word_its_text_and_the_focus(scan_page, ui, two_pages, gesture):
    page = scan_page
    questions = []
    field = _typed(page, ui, two_pages, questions, accept=False)
    GESTURES[gesture](page, ui, two_pages)
    page.wait_for_timeout(800)
    assert questions == [QUESTION], questions
    expect(field).to_be_visible()
    expect(field).to_have_value(TYPED)
    expect(page.locator("#ocr-frame")).to_be_visible()
    assert page.evaluate("Editor.state.page") == 0
    expect(field).to_be_focused()
    caret = field.evaluate("(f) => [f.selectionStart, f.selectionEnd]")
    assert caret == [len(TYPED), len(TYPED)], caret


def test_ouvrir_another_document_refused_keeps_the_word(scan_page, ui, two_pages):
    page = scan_page
    questions = []
    field = _typed(page, ui, two_pages, questions, accept=False)
    ui.open_bytes(page, "autre.pdf", e03_pdfs.pages_pdf())
    page.wait_for_timeout(800)
    assert questions == [QUESTION], questions
    expect(page.locator("#doc-name")).to_have_text("deux.pdf")
    expect(field).to_have_value(TYPED)


@pytest.mark.parametrize("gesture", ["vignette", "rail", "autre_mot"])
def test_a_gesture_accepted_is_done(scan_page, ui, two_pages, gesture):
    page = scan_page
    questions = []
    _typed(page, ui, two_pages, questions, accept=True)
    GESTURES[gesture](page, ui, two_pages)
    page.wait_for_timeout(800)
    assert questions == [QUESTION], questions
    if gesture == "vignette":
        assert page.evaluate("Editor.state.page") == 1
    elif gesture == "rail":
        expect(_rail(page, "Pages")).to_have_attribute("aria-pressed", "true")
    else:
        expect(page.get_by_label("Texte corrigé")).to_have_value("signé")


def test_without_a_typed_text_nothing_is_asked(scan_page, ui, two_pages):
    page = scan_page
    questions = []
    _typed(page, ui, two_pages, questions, accept=False, typed=False)
    page.locator('.thumb[data-page="1"]').click()
    page.wait_for_function("Editor.state.page === 1")
    assert questions == []
