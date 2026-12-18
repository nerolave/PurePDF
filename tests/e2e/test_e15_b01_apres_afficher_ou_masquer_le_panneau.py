"""Step 15, ergonomics pass of turn 1: the button « À Propos » does not show its panel once the
panel was hidden by « Afficher ou masquer le panneau » while the panel « À Propos » was open.

Defect: open « À Propos » (button of the rail), then hide the panel by the rail button
« Afficher ou masquer le panneau ». The button « À Propos » stays marked open (class is-on,
aria-expanded="true") though nothing is shown. A click on it then closes the hidden view instead of
showing it: with the panel open before « À Propos », the panel comes back on the list of the task
(Pages), not on « À Propos »; with the panel hidden before « À Propos », the panel stays hidden and
the click shows nothing at all. A second click is needed.

Expected (recipe 15, point 5): « Un clic sur le bouton ouvre le volet par Editor.showPanelView, titre
« À Propos », panneau ouvert s'il était masqué. » After that click, the panel is open and shows the
panel « À Propos ».
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect
from volet_droit import PanelToggle


class PreconditionFailed(Exception):
    """The setup did not reach the state the defect needs (not the defect itself)."""


STATE = """() => ({
  volet: document.getElementById('app-frame').dataset.volet,
  slotShown: !document.getElementById('panel-slot').hidden,
  title: (document.getElementById('panel-slot-title') || {}).textContent || null,
})"""


def _rail(page):
    return page.get_by_role("navigation", name="Tâches")


@pytest.mark.parametrize("hidden_before", [False, True], ids=["panneau-ouvert-avant", "panneau-masque-avant"])
def test_a_click_on_about_shows_its_panel_after_the_panel_was_hidden(page, hidden_before):
    about = _rail(page).get_by_role("button", name="À propos", exact=True)
    side = PanelToggle(page)
    if hidden_before:
        side.click()
        page.wait_for_function("document.getElementById('app-frame').dataset.volet === 'ferme'")
    about.click()
    page.wait_for_function("document.getElementById('panel-slot-title') && "
                           "!document.getElementById('panel-slot').hidden && "
                           "document.getElementById('panel-slot-title').textContent === 'À propos'")
    # the user hides the panel by its rail button, the panel « À Propos » still in place
    side.click()
    page.wait_for_function("document.getElementById('app-frame').dataset.volet === 'ferme'")
    before = page.evaluate(STATE)
    if before["volet"] != "ferme":
        raise PreconditionFailed(f"the panel is not hidden before the click: {before}")

    about.click()
    try:
        page.wait_for_function(
            "document.getElementById('app-frame').dataset.volet === 'ouvert' && "
            "!document.getElementById('panel-slot').hidden && "
            "document.getElementById('panel-slot-title').textContent === 'À propos'", timeout=3000)
    except Exception:  # noqa: BLE001 - the assertion below says what is shown instead
        pass
    after = page.evaluate(STATE)
    assert after == {"volet": "ouvert", "slotShown": True, "title": "À propos"}, (
        f"one click on « À Propos » with the panel hidden should show the panel « À propos »; "
        f"shown instead: {after}")
    expect(about).to_have_attribute("aria-expanded", "true")
