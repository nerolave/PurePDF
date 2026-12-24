"""Step 98 (27/B11): Ctrl+G then Ctrl+I at the caret before the typing (bold and italic), or Ctrl+I
pressed twice: an invisible mark stays in the text, one press of an arrow moves nothing."""

from __future__ import annotations

import pytest

import test_e19_texte_reeditable as T
import test_e21_cases_multiples as C
import test_e26_suppr_case as S


@pytest.mark.parametrize("keys", [("Control+g", "Control+i"), ("Control+i", "Control+i")])
def test_no_mark_stays_after_two_shortcuts(page, ui, keys):
    T._open(page, ui)
    C.arm(page, ui)
    C.lay(page, 0.3, 0.3, "Un ")
    for key in keys:
        page.keyboard.press(key)
    page.keyboard.type("mot")
    field = page.locator(S.CASE + " .e27-input")
    page.keyboard.press("Home")
    seen = []
    for _ in range(6):
        page.keyboard.press("ArrowRight")
        seen.append(page.evaluate("""() => { const r = getSelection().getRangeAt(0).cloneRange();
            r.setStart(document.querySelector('.e27-input'), 0);
            return r.toString().split(String.fromCharCode(0x200b)).join('').length; }"""))
    assert seen == [1, 2, 3, 4, 5, 6], seen
    assert field.evaluate("(e) => e.textContent.includes(String.fromCharCode(0x200b))") is False
