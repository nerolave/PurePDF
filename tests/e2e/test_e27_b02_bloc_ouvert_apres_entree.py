"""Step 27, B02: a style set at the caret (Ctrl+U, Ctrl+I, Ctrl+G) after a line break sends the text
typed next to the start of the passage that holds the caret (recette 27, points 1 and 2).

A line break typed by Entrée is a "\\n" text inside the passage, next to its letters: the passage then
holds several text nodes, and the empty passage of the style at the caret was put before or after
the whole passage, not at the caret. Seen in the open block of « Modifier le paragraphe » as in a case
of « Texte », on four caret places: the empty line made by Entrée at the end, the start of the line
made by Entrée in the middle of the text, the end of a line that is not the last, the third line of
two Entrée.

Expected, as in Word: the letters typed go where the caret is, the rest of the text keeps its order,
and only the letters typed take the style.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

import test_e24_pinceau_page as e24
import test_e27_pinceau_texte as e27

# the text of an editor, as the user reads it: the mark of an empty passage dropped, the hard spaces
# as spaces, the empty line the browser keeps after a last line break dropped
_TEXT = """(el) => el.textContent.split(String.fromCharCode(0x200b)).join('').split(String.fromCharCode(160)).join(' ')"""

# the place of the caret in the characters of that text
_CARET = """(el) => { const s = getSelection(); if (!s.rangeCount || !el.contains(s.anchorNode)) return null;
  const r = document.createRange(); r.setStart(el, 0); r.setEnd(s.anchorNode, s.anchorOffset);
  return r.toString().split(String.fromCharCode(0x200b)).join('').length; }"""

_FLAGGED = """(el, flag) => [...el.querySelectorAll('.e07-span')].filter((s) => s.dataset[flag] === 'true')
  .map((s) => s.textContent.split(String.fromCharCode(0x200b)).join('')).filter((t) => t !== '')"""

PLACES = {
    # keys after the caret was put at the end of the text
    "empty line after Entrée": ["Enter"],
    "start of a line cut by Entrée": ["Control+Home"] + ["ArrowRight"] * 2 + ["Enter"],
    "end of a line that is not the last": ["Control+Home"] + ["ArrowRight"] * 2 + ["Enter", "ArrowLeft"],
    "third line after two Entrée": ["Enter", "Enter"],
}
KEYS = [("Control+u", "underline"), ("Control+i", "italic")]


def _type_at(page, el, keys, key, flag):
    page.keyboard.press("Control+End")
    for k in keys:
        page.keyboard.press(k)
    before = el.evaluate(_TEXT)
    at = el.evaluate(_CARET)
    if at is None:
        raise RuntimeError("the caret is not in the editor")
    if el.evaluate(_FLAGGED, flag):
        raise RuntimeError(f"text already {flag} before the test: {el.evaluate(_FLAGGED, flag)}")
    page.keyboard.press(key)
    page.keyboard.type("xy")
    after = el.evaluate(_TEXT)
    wanted = before[:at] + "xy" + before[at:]
    return after.rstrip("\n"), wanted.rstrip("\n"), el.evaluate(_FLAGGED, flag)


@pytest.mark.parametrize("key, flag", KEYS)
@pytest.mark.parametrize("place", list(PLACES))
def test_open_block_a_style_at_the_caret_after_a_line_break_types_at_the_caret(page, ui, place, key, flag):
    e24.open_doc(page, ui)
    e24.tool(page, ui, "Modifier le paragraphe")
    e24.open_block(page, 0, "Un autre")
    el = e24.zone(page)
    after, wanted, styled = _type_at(page, el, PLACES[place], key, flag)
    assert after == wanted, (place, key, after)
    assert styled == ["xy"], (place, key, styled)


@pytest.mark.parametrize("key, flag", KEYS)
@pytest.mark.parametrize("place", list(PLACES))
def test_case_a_style_at_the_caret_after_a_line_break_types_at_the_caret(page, ui, place, key, flag):
    e27.open_doc(page, ui)
    e27.arm(page, ui)
    case = e27.lay(page, 0.2, 0.2, "abc def")
    el = case.get_by_role("textbox", name=e27.AREA)
    after, wanted, styled = _type_at(page, el, PLACES[place], key, flag)
    assert after == wanted, (place, key, after)
    assert styled == ["xy"], (place, key, styled)
    e27.bar(page).get_by_role("button", name="Valider", exact=True).click()
    expect(page.locator(e27.CASE)).to_have_count(0)
    written = [o["settings"]["text"] for o in e27.objects(page)]
    assert written == [wanted], (place, key, written)
