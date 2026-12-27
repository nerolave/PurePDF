"""Step 58, recette points 1 to 8 and 10 in Chromium: the sections of the view « Options ».

Since step 83 the settings sit under the headings of the window « Options » (the place of each, the
layout and the walk of the keyboard: test_e83_options_fenetre.py). A change applies at once (Editor.reglage), is written to options.json under
« reglages » (EDITEUR_PDF_PREFERENCES, a folder of the test) and is read again at the next load.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from playwright.sync_api import expect

from options_fenetre import fenetre, ouvrir, rubrique
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

DEFAULTS = {"zoom_ouverture": "100", "affichage_ouverture": "une", "rouvrir_session": True, "secours": True,
            "secours_intervalle": 30, "rappel_obligatoires": True, "demander_portee": True,
            "encadrer_calculs": True, "aides_visuelles": True, "aides_affichees": True, "commentaires_affiches": False,
            "fond_presentation": "theme"}   # rubrique_options aside
# step 59: four switches, and « Copie de secours » a list whose « Jamais » is the copy off
CHECKS = {"Garder les fichiers récents": "Ouverture des documents", "Rouvrir la dernière session": "Ouverture des documents",
          "Rappel des champs obligatoires": "Enregistrement et impression",
          "Choisir les pages à imprimer": "Enregistrement et impression",
          "Encadrer les champs de calcul": "Sur la page", "Aides visuelles": "Sur la page"}
BUTTONS = ["Oublier la signature", "Oublier les mentions", "Oublier le style", "Réinitialiser les options"]


def folder() -> Path:
    return Path(os.environ["EDITEUR_PDF_PREFERENCES"]).parent


def stored_reglages(expected, timeout=10.0):
    deadline = time.monotonic() + timeout
    path = folder() / "options.json"
    got = None
    while True:
        try:
            got = json.loads(path.read_text(encoding="utf-8")).get("reglages")
            got.pop("rubrique_options", None)   # step 83: the heading seen last, written as it is chosen
        except (OSError, ValueError):
            got = None
        if got == expected:
            return
        assert time.monotonic() < deadline, f"options.json holds {got}, {expected} expected"
        time.sleep(0.05)


def view(page):
    return fenetre(page)


def open_view(page, name=None):
    ouvrir(page, name)


def control(page, role, name):
    """The control `name`, its heading shown."""
    lists = {"Zoom à l'ouverture": "Ouverture des documents", "Affichage": "Ouverture des documents",
             "Copie de secours": "Enregistrement et impression"}
    rubrique(page, {**CHECKS, **lists}[name])
    return view(page).get_by_role(role, name=name, exact=True)


def set_theme(page, theme):
    if page.evaluate("document.documentElement.dataset.theme") != theme:
        page.evaluate("document.getElementById('btn-theme').click()")   # the window makes the rail inert
        page.wait_for_function("(t) => document.documentElement.dataset.theme === t", arg=theme)


def reglage(page, key):
    return page.evaluate("(k) => Editor.reglage(k)", key)


def test_the_defaults_are_shown_and_nothing_is_written_by_the_view(page):
    assert page.evaluate("() => Object.fromEntries(Object.keys(%s).map((k) => [k, Editor.reglage(k)]))"
                         % json.dumps(DEFAULTS)) == DEFAULTS
    open_view(page)
    for name in CHECKS:
        expect(control(page, "checkbox", name)).to_be_checked()
    for group, value in (("Zoom à l'ouverture", "100"), ("Affichage", "une"), ("Copie de secours", "30")):
        expect(control(page, "combobox", group)).to_have_value(value)
    expect(view(page).locator("#e58-forget-signature-state")).to_have_text("Aucune signature n'est gardée.")
    expect(view(page).locator("#e58-forget-mentions-state")).to_have_text("Aucune mention n'est gardée.")
    expect(view(page).locator("#e58-forget-style-state")).to_have_text("Aucun style de l'outil « Texte » n'est retenu.")
    rubrique(page, "Gardé sur ce PC")
    for name in BUTTONS[:3]:
        expect(view(page).get_by_role("button", name=name, exact=True)).to_be_disabled()
    page.wait_for_timeout(300)
    # step 83: the heading seen last is the one thing written, never a setting
    stored = json.loads((folder() / "options.json").read_text(encoding="utf-8"))
    assert stored == {"reglages": {"rubrique_options": "garde"}}, stored


def test_a_change_applies_at_once_is_written_and_read_again_at_the_next_load(page):
    open_view(page)
    control(page, "combobox", "Zoom à l'ouverture").select_option(label="Page entière")
    assert reglage(page, "zoom_ouverture") == "page"
    control(page, "checkbox", "Choisir les pages à imprimer").uncheck()
    assert reglage(page, "demander_portee") is False
    control(page, "combobox", "Copie de secours").select_option(label="2 min")
    control(page, "checkbox", "Rappel des champs obligatoires").uncheck()
    # a duration chosen in the list writes the copy kept with it (step 59)
    stored_reglages({"zoom_ouverture": "page", "demander_portee": False, "secours": True, "secours_intervalle": 120,
                     "rappel_obligatoires": False})
    page.reload()
    page.evaluate("Editor.ready")
    page.wait_for_function("Editor.reglage('zoom_ouverture') === 'page'")
    open_view(page)
    expect(control(page, "combobox", "Zoom à l'ouverture")).to_have_value("page")
    expect(control(page, "combobox", "Copie de secours")).to_have_value("120")
    expect(control(page, "checkbox", "Choisir les pages à imprimer")).not_to_be_checked()
    expect(control(page, "checkbox", "Rappel des champs obligatoires")).not_to_be_checked()
    assert reglage(page, "secours") is True


def test_space_ticks_a_box_and_the_arrows_choose_in_a_list(page):
    open_view(page)
    # Space ticks a box, the arrows choose in a list
    control(page, "checkbox", "Choisir les pages à imprimer").focus()
    page.keyboard.press("Space")
    page.wait_for_function("Editor.reglage('demander_portee') === false")
    control(page, "combobox", "Zoom à l'ouverture").focus()
    page.keyboard.press("ArrowUp")
    page.wait_for_function("Editor.reglage('zoom_ouverture') === 'page'")


def test_a_refused_write_says_so_in_french_and_the_view_comes_back(page):
    page.route("**/api/options/reglages", lambda route: route.fulfill(
        status=422, content_type="application/json",
        body=json.dumps({"error": "options_write_failed", "detail": "x"})) if route.request.method == "PUT"
        else route.continue_())
    open_view(page)
    box = control(page, "checkbox", "Choisir les pages à imprimer")
    box.uncheck()
    expect(page.locator("#messages .message.error").last).to_contain_text("Le réglage n'a pas pu être enregistré")
    expect(box).to_be_checked()
    assert reglage(page, "demander_portee") is True


def test_reset_all_gives_back_every_default_and_erases_nothing(page):
    asked = []
    page.on("dialog", lambda d: (asked.append(d.message), d.accept()))
    page.evaluate("""async () => {
      const t = new URLSearchParams(location.hash.slice(1)).get('token');
      const h = {'X-Editor-Token': t, 'Content-Type': 'application/json'};
      await fetch('/api/mentions', {method: 'POST', headers: h, body: JSON.stringify({text: 'Lu et approuvé'})});
      await fetch('/api/mentions/style', {method: 'PUT', headers: h, body: JSON.stringify({font: 'cour', size: 14, color: '#112233'})});
    }""")
    open_view(page)
    set_theme(page, "sombre")
    rubrique(page, "Apparence")
    view(page).get_by_role("radio", name="Rose").check()
    control(page, "combobox", "Zoom à l'ouverture").select_option(label="Largeur de la page")
    control(page, "combobox", "Affichage").select_option(label="Deux pages côte à côte")
    control(page, "combobox", "Copie de secours").select_option(label="5 min")
    page.wait_for_function("Editor.reglage('secours_intervalle') === 300")
    for name in list(CHECKS)[1:]:
        control(page, "checkbox", name).uncheck()
    control(page, "combobox", "Copie de secours").select_option(label="Jamais")   # the copy off, accepted
    control(page, "checkbox", "Garder les fichiers récents").uncheck()   # « Ne plus garder », accepted
    page.wait_for_function("Editor.reglage('demander_portee') === false && Editor.reglage('secours') === false")
    asked.clear()
    view(page).get_by_role("button", name="Réinitialiser les options").click()
    expect(page.locator("#messages .message.success").last).to_contain_text("Toutes les options sont revenues")
    assert any("Réinitialiser toutes les options\u00a0?" in m and "Rien n'est effacé" in m for m in asked), asked
    # the theme in place stays (amendment of point 7, answer of the human of 2026-11-30)
    assert page.evaluate("document.documentElement.dataset.theme") == "sombre"
    assert page.evaluate("document.documentElement.dataset.accent") == "bleu-electrique"
    # the heading in place is not among them, nor the comments beside the page, a button of the bar
    stored_reglages({k: v for k, v in DEFAULTS.items() if k != "commentaires_affiches"})
    for name in CHECKS:
        expect(control(page, "checkbox", name)).to_be_checked()
    expect(control(page, "combobox", "Zoom à l'ouverture")).to_have_value("100")
    expect(control(page, "combobox", "Affichage")).to_have_value("une")
    expect(control(page, "combobox", "Copie de secours")).to_have_value("30")
    # the mention and the style are still there
    expect(view(page).locator("#e58-forget-mentions-state")).to_have_text("1 mention est gardée sur ce PC.")
    expect(view(page).locator("#e58-forget-style-state")).to_have_text("Un style de l'outil « Texte » est retenu.")
