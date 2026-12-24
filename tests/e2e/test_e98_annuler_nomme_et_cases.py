"""Step 98: « Annuler » and « Rétablir » name their step (26/B06, 29/B08), a text typed after
« Annuler » keeps its case (26/B08), a case closed by Échap comes back (26/B09), and no invisible
mark stays in a text after Ctrl+I (27/B11)."""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

import test_e19_texte_reeditable as T
import test_e21_cases_multiples as C
import test_e26_suppr_case as S

NB = "\u00a0"
ROTATE = "Editor.api('/api/pages/rotate', { json: { pages: [0], angle: 90 } }).then(() => Editor.refresh())"


def test_the_tooltips_name_the_step_of_the_document(page, ui):
    T._open(page, ui)
    undo, redo = page.locator("#btn-undo"), page.locator("#btn-redo")
    expect(undo).to_have_attribute("title", "Annuler (Ctrl+Z)")
    page.evaluate(ROTATE)
    page.wait_for_function("Editor.state.doc.can_undo")
    label = page.evaluate("Editor.state.doc.undo_label")
    named = f"{NB}: {label[0].lower()}{label[1:]}"
    expect(undo).to_have_attribute("title", f"Annuler{named} (Ctrl+Z)")
    expect(undo).to_have_accessible_name("Annuler")
    undo.click()
    expect(redo).to_have_attribute("title", f"Rétablir{named} (Ctrl+Y)")
    expect(undo).to_have_attribute("title", "Annuler (Ctrl+Z)")


def _removed_then_back(page, ui, text):
    T._open(page, ui)
    C.arm(page, ui)
    C.lay(page, 0.3, 0.3, text)
    S.select(S.the_case(page, text))
    page.keyboard.press("Delete")
    expect(page.locator(S.CASE)).to_have_count(0)
    expect(page.locator("#btn-undo")).to_have_attribute("title", f"Annuler{NB}: suppression du texte (Ctrl+Z)")
    page.keyboard.press("Control+z")
    expect(page.locator(S.CASE)).to_have_count(1)
    expect(page.locator("#btn-redo")).to_have_attribute("title", f"Rétablir{NB}: suppression du texte (Ctrl+Y)")


def test_a_text_typed_after_annuler_leaves_nothing_to_redo(page, ui):
    _removed_then_back(page, ui, "Partira")
    page.locator(S.CASE).get_by_label(T.AREA).click()
    page.keyboard.press("End")
    page.keyboard.type(" et revient")
    expect(page.locator("#btn-redo")).to_be_disabled()
    page.locator("#btn-fit").click()
    page.keyboard.press("Control+y")
    page.wait_for_timeout(400)
    assert C.shown_cases(page) == ["Partira et revient"]


@pytest.mark.parametrize("how", ["selection", "paste"])
def test_a_text_replaced_or_pasted_leaves_nothing_to_redo(page, ui, how):
    _removed_then_back(page, ui, "Partira")
    page.locator(S.CASE).get_by_label(T.AREA).click()
    if how == "selection":
        page.keyboard.press("Control+a")
        page.keyboard.type("Neuf")
    else:   # an event made here: the clipboard of the computer is not touched
        page.locator(S.CASE + " .e27-input").evaluate("""(e) => { const d = new DataTransfer();
            d.setData('text/plain', 'Neuf');
            e.dispatchEvent(new ClipboardEvent('paste', { clipboardData: d, bubbles: true, cancelable: true })); }""")
    assert "Neuf" in C.shown_cases(page)[0]
    expect(page.locator("#btn-redo")).to_be_disabled()


@pytest.mark.parametrize("how", ["Échap", "Annuler"])
def test_a_new_case_closed_comes_back_by_ctrl_z(page, ui, how):
    T._open(page, ui)
    C.arm(page, ui)
    C.lay(page, 0.3, 0.3, "Gardé")
    if how == "Échap":
        S.select(S.the_case(page, "Gardé"))
        page.keyboard.press("Escape")
    else:
        page.locator("#panel-slot").get_by_role("button", name="Annuler", exact=True).click()
    expect(page.locator(S.CASE)).to_have_count(0)
    page.keyboard.press("Control+z")
    expect(page.locator(S.CASE)).to_have_count(1)
    assert C.shown_cases(page) == ["Gardé"]


def test_an_empty_case_closed_leaves_no_step(page, ui):
    T._open(page, ui)
    C.arm(page, ui)
    T._click_at(page, 0.3, 0.3)
    expect(page.locator(S.CASE)).to_have_count(1)
    page.keyboard.press("Escape")
    expect(page.locator(S.CASE)).to_have_count(0)
    expect(page.locator("#btn-undo")).to_be_disabled()


def test_each_press_of_the_arrow_moves_the_caret_after_ctrl_i(page, ui):
    T._open(page, ui)
    C.arm(page, ui)
    C.lay(page, 0.3, 0.3, "Un ")
    page.keyboard.press("Control+i")
    page.keyboard.type("it ")
    page.keyboard.press("Control+i")
    page.keyboard.type("fin")
    field = page.locator(S.CASE + " .e27-input")
    assert field.evaluate("(e) => e.textContent.includes(String.fromCharCode(0x200b))") is False
    italic = field.evaluate("(e) => [...e.querySelectorAll('.e07-span')].map((s) => s.dataset.italic)")
    assert italic == ["false", "true", "false"]
    page.keyboard.press("Home")
    seen = []
    for _ in range(9):
        page.keyboard.press("ArrowRight")
        seen.append(page.evaluate("""() => { const r = getSelection().getRangeAt(0).cloneRange();
            r.setStart(document.querySelector('.e27-input'), 0); return r.toString().length; }"""))
    assert seen == list(range(1, 10)), seen
