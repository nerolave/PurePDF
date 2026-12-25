"""The window « Options » (step 83) as the tests drive it: opened by the gear of the rail, a heading
chosen by a click, closed by Échap. ``page`` is a page of Playwright, or the frame of a tab."""

from __future__ import annotations

from playwright.sync_api import expect

# heading -> the names of its settings, in order (dossiers/83/demande.md)
RUBRIQUES = {
    "Apparence": ["Thème", "Couleur d'accent", "Fond", "Fond de la présentation"],
    "Ouverture des documents": ["Zoom à l'ouverture", "Affichage", "Rouvrir la dernière session",
                                "Garder les fichiers récents"],
    "Sur la page": ["Aides visuelles", "Encadrer les champs de calcul"],
    "Enregistrement et impression": ["Copie de secours", "Rappel des champs obligatoires",
                                     "Choisir les pages à imprimer"],
    "Sécurité et mises à jour": ["JavaScript des PDF", "Rechercher les mises à jour chaque jour"],
    "Gardé sur ce PC": ["Signature", "Mentions", "Style du texte"],
}
# the optional readers of tables (step 99), each with one button, at the end of « Sécurité et mises à jour »
LECTURES = {"ia-card-rapide": "Lecture rapide", "ia-card-poussee": "Analyse poussée"}
KEYS = ["apparence", "ouverture", "page", "enregistrement", "securite", "garde"]


def fenetre(page):
    return page.locator("#options-dialog")


def rubrique(page, name):
    """Show the heading `name` of the window already open; gives the window."""
    tab = fenetre(page).get_by_role("tab", name=name, exact=True)
    tab.click()
    expect(tab).to_have_attribute("aria-selected", "true")
    return fenetre(page)


def ouvrir(page, name=None):
    """Open the window (left as it is when open already), on the heading `name` when given."""
    if not fenetre(page).count():
        page.locator("#btn-options").click()
    expect(fenetre(page)).to_be_visible()
    # what this PC keeps is read
    expect(fenetre(page).locator("#e58-forget-mentions-state")).not_to_contain_text("lecture")
    return rubrique(page, name) if name else fenetre(page)


def fermer(page):
    fenetre(page).get_by_role("button", name="Fermer les options").click()
    expect(fenetre(page)).to_have_count(0)


def theme(page, name):
    """The theme by its button: the window makes the rail inert, so by a click of the script."""
    if page.evaluate("document.documentElement.dataset.theme") != name:
        page.evaluate("document.getElementById('btn-theme').click()")
        page.wait_for_function("(t) => document.documentElement.dataset.theme === t", arg=name)
