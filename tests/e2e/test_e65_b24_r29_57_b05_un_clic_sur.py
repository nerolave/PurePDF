"""Step 65, B24 (recipe point 29, origin 57/B05): a click on another task of the rail that closes
« Chercher et masquer » says so.

« Chercher et masquer » after a search, a click on the task « Ajouter » of the rail closed the view
and its list found without a word, where Ctrl+Z and another page say it (57, point 9). Expected:
the same message, « relancez la recherche », once the view has closed.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e51_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences
from test_e51_zone_a_masquer import open_doc, panel

SAID = "« Chercher et masquer » s'est fermé\u00a0: ses résultats ne valent plus, relancez la recherche."


def _found(page, ui):
    open_doc(page, ui, "motifs.pdf", e51_pdfs.patterns())
    panel(page).get_by_role("button", name="Chercher et masquer").click()
    expect(page.locator(".cav-find")).to_be_visible()
    page.get_by_role("button", name="Chercher", exact=True).click()
    expect(page.locator(".cav-summary")).to_contain_text("trouvée")


def test_a_click_on_another_task_of_the_rail_says_the_results_are_gone(page, ui):
    _found(page, ui)
    page.get_by_role("navigation", name="Tâches").get_by_role("button", name="Ajouter", exact=True).click()
    expect(page.locator(".cav-find")).to_have_count(0)   # precondition: the view closed
    expect(page.locator("#messages .message", has_text=SAID)).to_have_count(1)


def test_a_search_never_made_says_nothing(page, ui):
    open_doc(page, ui, "motifs.pdf", e51_pdfs.patterns())
    panel(page).get_by_role("button", name="Chercher et masquer").click()
    expect(page.locator(".cav-find")).to_be_visible()
    page.get_by_role("navigation", name="Tâches").get_by_role("button", name="Ajouter", exact=True).click()
    expect(page.locator(".cav-find")).to_have_count(0)
    page.wait_for_timeout(200)
    expect(page.locator("#messages .message", has_text=SAID)).to_have_count(0)
