"""Step 27, validator: « Valider » on a reopened text of several passages, nothing changed, writes a
« Modification du texte » when a passage starts at a line break.

Defect: a passage that starts with the line break (Ctrl+G at the end of a line then Entrée, or a
selection from the end of a line over the break) is written as « \\nW »; reopened, the line break is
read with the passage before it (« abc\\n », « W »), so the case seems changed and « Valider » writes
the text again, with an entry « Modification du texte » in the history and the document marked
modified, though the user changed nothing and the page looks the same.

Expected (recette 27, point 4): « Valider » without any change writes nothing (step 19): the revision
and the last entry of the history stay as they were.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from test_e27_pinceau_texte import AREA, CASE, arm, bar, centre_of, lay, objects, open_doc, revision, spans


def _bold_then_enter(page):
    page.keyboard.press("Control+g")
    page.keyboard.press("Enter")
    page.keyboard.type("def")


def _size_over_the_break(page):
    page.keyboard.press("Enter")
    page.keyboard.type("def")
    page.keyboard.press("Control+Home")
    page.keyboard.press("End")
    page.keyboard.press("Shift+ArrowRight")
    page.keyboard.press("Shift+ArrowRight")
    bar(page).get_by_label("Taille").fill("20")


@pytest.mark.parametrize("gesture", [_bold_then_enter, _size_over_the_break], ids=["ctrl_g_then_entree", "taille_over_the_break"])
def test_valider_unchanged_on_a_passage_starting_at_a_line_break_writes_nothing(page, ui, gesture):
    open_doc(page, ui)
    arm(page, ui)
    case = lay(page, 0.2, 0.2, "abc")
    gesture(page)
    shown = spans(case)
    bar(page).get_by_role("button", name="Valider", exact=True).click()
    expect(page.locator(CASE)).to_have_count(0)
    expect(page.locator(".message.success").last).to_have_text("Texte ajouté.")
    rev = revision(page)
    label = page.evaluate("Editor.state.doc.undo_label")
    obj = next(o for o in objects(page) if o.get("settings") and o["settings"]["text"] == "abc\ndef")
    # precondition: the text reopens as it was shown, same lines and same formatting per letter
    page.mouse.click(*centre_of(page, obj["rect"]))
    expect(page.locator(CASE)).to_have_count(1)
    again = page.locator(CASE)
    lines = again.get_by_role("textbox", name=AREA).inner_text().replace("​", "").split("\n")

    def letters(passages):
        return [(ch, p[1:]) for p in passages for ch in p[0] if ch != "\n"]

    if lines != ["abc", "def"] or letters(spans(again)) != letters(shown):
        raise RuntimeError(f"the text does not reopen as shown: {lines} {spans(again)} against {shown}")
    # « Valider » without changing anything
    bar(page).get_by_role("button", name="Valider", exact=True).click()
    expect(page.locator(CASE)).to_have_count(0)
    page.wait_for_timeout(500)
    server = page.evaluate("Editor.api('/api/document').then((d) => [d.revision, d.undo_label])")
    assert server == [rev, label], (server, [rev, label])
