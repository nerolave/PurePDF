"""Step 83, ergonomics validator t1: the heading seen last is lost when PurePDF closes with the window open.

options.js writes the heading (setting rubrique_options) only when the window « Options » closes
(ended()). Quit PurePDF, or reload its page, while the window is open on « Sur la page », and the next
launch opens it on « Apparence »: recette point 5 says the window opens again on the heading seen
last. Expected: the heading chosen is kept as soon as it is chosen, so the next launch opens on it.
The reload of the page stands for the end of PurePDF and its next launch: both lose the page.
"""

from __future__ import annotations

from playwright.sync_api import expect

from options_fenetre import fenetre, ouvrir
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences


def test_the_heading_chosen_survives_the_end_of_purepdf_with_the_window_open(page):
    ouvrir(page, "Sur la page")
    # precondition, read apart: the heading is the one seen, and the window is still open
    expect(fenetre(page).get_by_role("tab", selected=True)).to_have_text("Sur la page")
    expect(fenetre(page)).to_be_visible()
    page.wait_for_timeout(500)   # room for any write made at the choice

    page.reload()
    page.wait_for_function("window.Editor && Editor.ready")
    page.evaluate("Editor.ready")
    page.wait_for_function("Editor.reglage('zoom_ouverture') !== undefined")
    page.wait_for_timeout(500)   # the settings read again
    ouvrir(page)
    got = fenetre(page).get_by_role("tab", selected=True).inner_text()
    assert got == "Sur la page", f"the next launch opens on {got!r}, not on the heading seen last"
