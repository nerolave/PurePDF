"""Step 65, ergonomics validator t1: Échap on the list « Copie de secours », left on « Jamais » by an
arrow, asks « Ne plus garder de copie de secours ? ».

Close to B27 (59/B02), fixed by this step: an arrow on the closed list no longer asks at once; the
question waits for the choice to be confirmed, by Entrée or by the focus leaving the list. Échap,
the key of giving up, closes the panel of Options, so the focus leaves the list and the question of
the destructive choice comes anyway (it erases the copies of secours left on this PC), at the very
moment the user said he gives up. Expected: Échap after an arrow onto « Jamais » asks nothing and
keeps the copy of secours (30 s), the way a list left without confirming keeps its value.
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401


def test_escape_after_an_arrow_onto_jamais_asks_nothing(page):
    asked = []
    page.on("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    page.get_by_role("navigation", name="Tâches").get_by_role("button", name="Options", exact=True).click()
    box = page.locator("#panel-slot").get_by_role("combobox", name="Copie de secours")
    expect(box).to_have_value("30")
    box.focus()
    page.keyboard.press("ArrowUp")
    # precondition, read apart: the arrow only browsed onto « Jamais », nothing asked, nothing changed
    expect(box).to_have_value("0")
    page.wait_for_timeout(300)
    assert asked == [], f"precondition: the arrow asked already: {asked}"
    assert page.evaluate("Editor.reglage('secours')") is True
    page.keyboard.press("Escape")
    page.wait_for_timeout(500)
    assert asked == [], f"Échap, the key of giving up, asked the question of « Jamais »: {asked}"
    assert page.evaluate("Editor.reglage('secours')") is True
