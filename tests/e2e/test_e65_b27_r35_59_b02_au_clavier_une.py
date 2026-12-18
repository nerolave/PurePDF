"""Step 65, B27 (recipe point 35, origin 59/B02): at the keyboard, an arrow on the closed list
« Copie de secours » no longer asks the question of « Jamais ».

Chromium changes the value of a closed list at each arrow, and the view asked « Ne plus garder de
copie de secours ? » as soon as an arrow went by « Jamais ». Expected: the list is browsed at the
keyboard without a question; the question comes when the choice is confirmed (Entrée, the focus
leaving the list), and a choice made with the mouse still asks at once (test_e58_recents_secours).
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences


def _box(page):
    page.get_by_role("navigation", name="Tâches").get_by_role("button", name="Options", exact=True).click()
    box = page.locator("#panel-slot").get_by_role("combobox", name="Copie de secours")
    expect(box).to_have_value("30")
    return box


def test_an_arrow_on_the_closed_list_asks_nothing_until_the_choice_is_confirmed(page):
    asked = []
    page.on("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    box = _box(page)
    box.focus()
    page.keyboard.press("ArrowUp")
    page.wait_for_timeout(300)
    assert asked == [], f"an arrow over « Jamais » asked at once: {asked}"
    expect(box).to_have_value("0")
    page.keyboard.press("ArrowDown")   # 30 s, taken at once
    page.wait_for_function("Editor.reglage('secours') === true")
    page.wait_for_timeout(300)
    page.keyboard.press("ArrowUp")
    page.wait_for_timeout(300)
    assert asked == [], f"browsing the list asked: {asked}"
    expect(box).to_have_value("0")
    # Entrée confirms « Jamais »: the question comes, once; refused, the list comes back to 30 s
    page.keyboard.press("Enter")
    expect(box).to_have_value("30")
    assert len(asked) == 1 and "Ne plus garder de copie de secours" in asked[0], asked
    assert page.evaluate("Editor.reglage('secours')") is True


def test_the_focus_leaving_the_list_on_jamais_asks_the_question(page):
    asked = []
    page.on("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    box = _box(page)
    box.focus()
    page.keyboard.press("ArrowUp")
    page.wait_for_timeout(200)
    assert asked == [], f"an arrow over « Jamais » asked at once: {asked}"
    expect(box).to_have_value("0")
    page.keyboard.press("Tab")
    expect(box).to_have_value("30")
    assert len(asked) == 1, asked
