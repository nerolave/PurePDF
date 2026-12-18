"""B08 category check (kept out of the copy): « Valider » unchanged writes nothing whatever the bounds
of the passages around line breaks; a real change still writes « Modification du texte »."""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from test_e27_pinceau_texte import AREA, CASE, arm, bar, centre_of, lay, objects, open_doc, revision, spans


def lone_bold_break(p):
    p.keyboard.press("Control+g"); p.keyboard.press("Enter"); p.keyboard.press("Control+g"); p.keyboard.type("def")


def bold_empty_lines(p):
    p.keyboard.press("Control+g")
    for _ in range(3):
        p.keyboard.press("Enter")
    p.keyboard.press("Control+g"); p.keyboard.type("def")


def size_over_two_breaks(p):
    p.keyboard.press("Enter"); p.keyboard.press("Enter"); p.keyboard.type("def")
    p.keyboard.press("Control+Home"); p.keyboard.press("End")
    for _ in range(3):
        p.keyboard.press("Shift+ArrowRight")
    bar(p).get_by_label("Taille").fill("20")


def bold_final_break(p):
    p.keyboard.press("Enter"); p.keyboard.type("def"); p.keyboard.press("Control+g"); p.keyboard.press("Enter")


def neighbours_alike(p):
    p.keyboard.press("Control+a"); p.keyboard.press("Control+g"); p.keyboard.press("End")
    p.keyboard.press("Control+g"); p.keyboard.press("Enter"); p.keyboard.press("Control+g"); p.keyboard.type("def")


def bold_leading_break(p):
    p.keyboard.press("Enter"); p.keyboard.type("def")
    p.keyboard.press("Control+Home"); p.keyboard.press("Control+g"); p.keyboard.press("Enter")


GESTURES = [lone_bold_break, bold_empty_lines, size_over_two_breaks, bold_final_break, neighbours_alike,
            bold_leading_break]


def _reopen(page):
    obj = next(o for o in objects(page) if o.get("settings") and "abc" in o["settings"]["text"])
    page.mouse.click(*centre_of(page, obj["rect"]))
    expect(page.locator(CASE)).to_have_count(1)
    return page.locator(CASE), obj


def _valider(page):
    bar(page).get_by_role("button", name="Valider", exact=True).click()
    expect(page.locator(CASE)).to_have_count(0)
    page.wait_for_timeout(500)
    return page.evaluate("Editor.api('/api/document').then((d) => [d.revision, d.undo_label])")


@pytest.mark.parametrize("gesture", GESTURES, ids=[g.__name__ for g in GESTURES])
def test_unchanged_writes_nothing_and_a_change_writes(page, ui, gesture):
    open_doc(page, ui)
    arm(page, ui)
    lay(page, 0.2, 0.2, "abc")
    gesture(page)
    before = _valider(page)
    case, obj = _reopen(page)
    print(gesture.__name__, repr(obj["settings"]["text"]), obj["settings"].get("runs"), spans(case))
    assert _valider(page) == before, gesture.__name__
    # a word typed writes
    case, _ = _reopen(page)
    case.get_by_role("textbox", name=AREA).press("Control+End")
    page.keyboard.type("x")
    after = _valider(page)
    assert after[0] == before[0] + 1 and after[1] == "Modification du texte", after
    # a visible formatting (italic on the whole text) writes
    case, _ = _reopen(page)
    case.get_by_role("textbox", name=AREA).press("Control+a")
    page.keyboard.press("Control+i")
    again = _valider(page)
    assert again[0] == after[0] + 1 and again[1] == "Modification du texte", again
