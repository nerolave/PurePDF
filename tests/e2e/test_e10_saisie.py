"""A typed text of « Corriger le texte » is never dropped without the question (recette 10, points 1 to 4).

« A chosen word with a typed text »: the tool « Corriger le texte » armed, the word « Dossier »
of the page clicked, « Nouveau » typed in the field « Nouveau texte ». Three gestures would drop
it: a click on another word of the page (point 1, B44), a click on another task of the rail
(point 2), the arming of another tool that waits for a gesture on the page (point 3). Each asks
« Abandonner le texte en cours de modification ? » once: refused, everything stays; accepted,
the gesture is done. Without a typed text no gesture asks, and the gestures of the tool itself
(Annuler, Échap in the field, Remplacer, Entrée) never ask (point 4).

While the chosen word is shown, its view hides the list of the commands of « Corriger »: the
other tools are armed by a click on their command button through the DOM (the same handler as a
click), after a real mouse click on the rail or the pill everywhere else. « Quitter » of the pill
calls the same onQuit as the arming of another tool, by a real mouse click.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

import test_e09_captures_aide as aide

QUESTION = "Abandonner le texte en cours de modification\u00a0?"
WORD = "Dossier"
TYPED = "Nouveau"
OTHER_TOOLS = [("text", "Texte"), ("richtext-line", "Modifier la ligne")]


def _on_page(page, x, y):
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * x / 595, box["y"] + box["height"] * y / 842)


def _rail(page, name):
    return page.get_by_role("navigation", name="Tâches").get_by_role("button", name=name, exact=True)


def _frame_box(page):
    frame = page.locator("#textedit-frame")
    return frame.bounding_box() if frame.is_visible() else None


def _chosen_word(page, ui, questions, *, accept, typed=True):
    """Open the PDF, arm « Corriger le texte », choose « Dossier », type « Nouveau » when `typed`."""

    def answer(dialog):
        questions.append(dialog.message)
        dialog.accept() if accept else dialog.dismiss()

    page.on("dialog", answer)
    ui.open_bytes(page, "atelier.pdf", aide.atelier_pdf())
    ui.wait_open(page, "atelier.pdf", 6)
    page.wait_for_function("document.getElementById('page-image').complete")
    ui.click_command(page, "Corriger le texte")
    _on_page(page, 90, 83)
    field = page.locator("#textedit-input")
    expect(field).to_have_value(WORD)  # precondition: the word is chosen
    expect(page.locator("#textedit-frame")).to_be_visible()
    if typed:
        page.keyboard.type(TYPED)
        expect(field).to_have_value(TYPED)  # precondition: a new text is typed
    assert questions == [], f"precondition: no question yet, got {questions}"
    return field


def _arm(page, tool_id):
    """A click on the command button of another tool (hidden behind the view of the word)."""
    page.evaluate("(id) => document.getElementById('tool-' + id).click()", tool_id)
    page.wait_for_timeout(500)


def _textedit_armed(page):
    return page.locator("#tool-textedit").get_attribute("aria-pressed") == "true"


# ---- point 1: another word of the page --------------------------------------------------

def test_another_word_refused_keeps_the_first_word_its_frame_and_its_text(page, ui):
    questions = []
    field = _chosen_word(page, ui, questions, accept=False)
    before = _frame_box(page)

    _on_page(page, 300, 83)
    page.wait_for_timeout(800)

    assert questions == [QUESTION], questions
    assert field.input_value() == TYPED and _frame_box(page) == before, (
        f"refused, the first word and its text stay; field {field.input_value()!r}")
    assert _textedit_armed(page)


def test_another_word_accepted_is_chosen_with_its_text(page, ui):
    questions = []
    field = _chosen_word(page, ui, questions, accept=True)
    before = _frame_box(page)

    _on_page(page, 300, 83)
    page.wait_for_timeout(800)

    assert questions == [QUESTION], questions
    value = field.input_value()
    assert value not in (WORD, TYPED, "") and _frame_box(page) not in (None, before), (
        f"accepted, the other word is chosen with its text; field {value!r}")


# ---- point 2: another task of the rail --------------------------------------------------

def test_another_task_of_the_rail_refused_keeps_the_panel_on_the_word(page, ui):
    questions = []
    field = _chosen_word(page, ui, questions, accept=False)

    _rail(page, "Pages").click()
    page.wait_for_timeout(500)

    assert questions == [QUESTION], questions
    expect(page.locator("#panel-slot")).to_be_visible()
    expect(field).to_be_visible()
    assert field.input_value() == TYPED
    expect(_rail(page, "Corriger")).to_have_attribute("aria-pressed", "true")
    expect(_rail(page, "Pages")).to_have_attribute("aria-pressed", "false")
    expect(page.locator("#textedit-frame")).to_be_visible()


def test_another_task_of_the_rail_accepted_opens_and_drops_the_word(page, ui):
    questions = []
    _chosen_word(page, ui, questions, accept=True)

    _rail(page, "Pages").click()
    page.wait_for_timeout(500)

    assert questions == [QUESTION], questions
    expect(_rail(page, "Pages")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#panel-slot")).to_be_hidden()
    expect(page.locator("#textedit-frame")).to_be_hidden()


# ---- point 3: another tool armed, and « Quitter » of the pill ---------------------------

@pytest.mark.parametrize("tool_id, name", OTHER_TOOLS, ids=[t for t, _ in OTHER_TOOLS])
def test_another_tool_refused_keeps_corriger_le_texte_with_its_word(page, ui, tool_id, name):
    questions = []
    field = _chosen_word(page, ui, questions, accept=False)

    _arm(page, tool_id)

    assert questions == [QUESTION], questions
    assert _textedit_armed(page), "refused, « Corriger le texte » stays the tool in use"
    assert page.locator("#tool-" + tool_id).get_attribute("aria-pressed") != "true", f"« {name} » is not armed"
    expect(page.locator("#tool-pill")).to_be_visible()
    expect(page.locator("#tool-pill")).to_contain_text("Corriger le texte")
    assert field.input_value() == TYPED
    expect(page.locator("#textedit-frame")).to_be_visible()

    # the tool still works: another word still asks (the pill shown again is the live one)
    _on_page(page, 300, 83)
    page.wait_for_timeout(800)
    assert questions == [QUESTION, QUESTION] and field.input_value() == TYPED


@pytest.mark.parametrize("tool_id, name", OTHER_TOOLS, ids=[t for t, _ in OTHER_TOOLS])
def test_another_tool_accepted_is_armed_and_the_word_dropped(page, ui, tool_id, name):
    questions = []
    _chosen_word(page, ui, questions, accept=True)

    _arm(page, tool_id)

    assert questions == [QUESTION], questions
    assert not _textedit_armed(page)
    assert page.locator("#tool-" + tool_id).get_attribute("aria-pressed") == "true", f"« {name} » is armed"
    expect(page.locator("#tool-pill")).to_contain_text(name)
    expect(page.locator("#textedit-frame")).to_be_hidden()


def test_quitter_of_the_pill_refused_keeps_the_tool_and_its_word(page, ui):
    questions = []
    field = _chosen_word(page, ui, questions, accept=False)

    page.locator("#tool-pill").get_by_role("button", name="Quitter").click()
    page.wait_for_timeout(300)

    assert questions == [QUESTION], questions
    assert _textedit_armed(page) and field.input_value() == TYPED
    expect(page.locator("#tool-pill")).to_contain_text("Corriger le texte")


def test_quitter_of_the_pill_accepted_leaves_the_tool(page, ui):
    questions = []
    _chosen_word(page, ui, questions, accept=True)

    page.locator("#tool-pill").get_by_role("button", name="Quitter").click()
    page.wait_for_timeout(300)

    assert questions == [QUESTION], questions
    assert not _textedit_armed(page)
    expect(page.locator("#tool-pill")).to_be_hidden()
    expect(page.locator("#textedit-frame")).to_be_hidden()


# ---- point 4: no typed text, and the gestures of the tool itself ------------------------

def test_without_a_typed_text_another_word_asks_nothing(page, ui):
    questions = []
    field = _chosen_word(page, ui, questions, accept=False, typed=False)
    _on_page(page, 300, 83)
    page.wait_for_timeout(800)
    assert questions == [] and field.input_value() not in (WORD, ""), (questions, field.input_value())


def test_without_a_typed_text_another_task_asks_nothing(page, ui):
    questions = []
    _chosen_word(page, ui, questions, accept=False, typed=False)
    _rail(page, "Pages").click()
    expect(_rail(page, "Pages")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#panel-slot")).to_be_hidden()
    assert questions == []


@pytest.mark.parametrize("tool_id, name", OTHER_TOOLS, ids=[t for t, _ in OTHER_TOOLS])
def test_without_a_typed_text_another_tool_asks_nothing(page, ui, tool_id, name):
    questions = []
    _chosen_word(page, ui, questions, accept=False, typed=False)
    _arm(page, tool_id)
    assert questions == []
    assert not _textedit_armed(page)
    assert page.locator("#tool-" + tool_id).get_attribute("aria-pressed") == "true"


def test_without_a_typed_text_quitter_asks_nothing(page, ui):
    questions = []
    _chosen_word(page, ui, questions, accept=False, typed=False)
    page.locator("#tool-pill").get_by_role("button", name="Quitter").click()
    page.wait_for_timeout(300)
    assert questions == [] and not _textedit_armed(page)


@pytest.mark.parametrize("gesture", ["annuler", "echap", "remplacer", "entree"])
def test_the_gestures_of_the_tool_itself_ask_nothing(page, ui, gesture):
    questions = []
    field = _chosen_word(page, ui, questions, accept=False)
    if gesture == "annuler":
        page.locator("#panel-slot").get_by_role("button", name="Annuler", exact=True).click()
    elif gesture == "echap":
        field.press("Escape")
    elif gesture == "remplacer":
        page.locator("#panel-slot").get_by_role("button", name="Remplacer", exact=True).click()
    else:
        field.press("Enter")
    if gesture in ("remplacer", "entree"):
        expect(page.locator("#messages")).to_contain_text("Texte remplacé.")
    page.wait_for_timeout(300)
    assert questions == [], f"« {gesture} » must not ask, got {questions}"
    expect(page.locator("#panel-slot")).to_be_hidden()
    assert _textedit_armed(page), "the tool stays armed after its own gesture"
