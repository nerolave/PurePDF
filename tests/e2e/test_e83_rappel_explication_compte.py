"""Step 83, ergonomics validator t1: the explanation of « Rappel des champs obligatoires » is false.

The window « Options » says under that setting: « L'enregistrement signale les champs vides. Coupé,
seules leurs marques sur la page restent. » Turned off, the marks on the page stay, but so does the
count of the panel « Formulaire » (« 4 champs obligatoires à remplir ») and its button « Champ
obligatoire suivant »; the guide says so too (« ils restent marqués et leur compte reste affiché »),
and the view before the step said « les marques sur la page et le compteur restent ». The word
« seules » tells the user the count goes, which it does not. Expected: the explanation says the
count stays too.
"""

from __future__ import annotations

import re

from playwright.sync_api import expect

from fixtures import e50_pdfs
from options_fenetre import fermer, ouvrir
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

COUNT = "4 champs obligatoires à remplir"


def test_the_explanation_of_the_reminder_keeps_the_count_it_leaves(page, ui):
    ui.open_bytes(page, "obligatoires.pdf", e50_pdfs.required_form())
    ui.wait_open(page, "obligatoires.pdf", 2)
    ui.open_task(page, "Formulaire")
    expect(page.get_by_text(COUNT)).to_be_visible()

    window = ouvrir(page, "Enregistrement et impression")
    window.get_by_role("checkbox", name="Rappel des champs obligatoires", exact=True).set_checked(False)
    page.wait_for_function("Editor.reglage('rappel_obligatoires') === false")
    hint = window.locator("#e59-rappel-hint").inner_text()
    fermer(page)

    # precondition, read apart: the reminder off, the count of the panel stays in place
    ui.open_task(page, "Formulaire")
    expect(page.get_by_text(COUNT)).to_be_visible()
    expect(page.get_by_role("button", name="Champ obligatoire suivant")).to_be_visible()

    assert re.search(r"compte|nombre", hint), (
        f"the explanation says only the marks stay, but the count of the panel stays too: {hint!r}")
