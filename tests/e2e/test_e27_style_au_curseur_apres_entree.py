"""Step 27 defect: in the field of a case of « Texte », a style set at the caret on the empty line made
by Entrée (Ctrl+U, Ctrl+G, Ctrl+I) sends the text typed next to the start of the case, before the
first line, and pushes the line break to the end (recette 27, points 1 and 2).

Expected, as in Word: « abc », Entrée, Ctrl+U, « xy » gives two lines, « abc » then « xy », the
underline on « xy » only; the text the case shows, and the text « Valider » writes, keep that order.
Observed: the field reads « xyabc » then an empty line, « xy » underlined at the start.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from test_e27_pinceau_texte import AREA, CASE, arm, bar, lay, objects, open_doc, spans


def _lines(case):
    text = case.get_by_role("textbox", name=AREA).inner_text()
    return [ln for ln in text.replace("​", "").replace(" ", " ").split("\n") if ln != ""]


@pytest.mark.parametrize("key, flag", [("Control+u", 5), ("Control+g", 3)])
def test_a_style_at_the_caret_after_enter_keeps_the_text_typed_on_the_new_line(page, ui, key, flag):
    open_doc(page, ui)
    arm(page, ui)
    case = lay(page, 0.2, 0.2, "abc")
    page.keyboard.press("End")
    page.keyboard.press("Enter")
    # precondition, read apart: Entrée made a line break after « abc », nothing else typed
    raw = case.get_by_role("textbox", name=AREA).inner_text()
    if _lines(case) != ["abc"] or "\n" not in raw:
        raise RuntimeError(f"Entrée did not break the line after abc: {raw!r}")
    page.keyboard.press(key)
    page.keyboard.type("xy")
    assert _lines(case) == ["abc", "xy"], (key, _lines(case), spans(case))
    styled = [s[0] for s in spans(case) if s[flag]]
    assert styled == ["xy"], (key, spans(case))
    bar(page).get_by_role("button", name="Valider", exact=True).click()
    expect(page.locator(CASE)).to_have_count(0)
    written = [o["settings"]["text"] for o in objects(page)]
    assert written == ["abc\nxy"], written
