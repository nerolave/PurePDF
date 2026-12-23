"""Step 59, recette points 3 to 11 in Chromium: the controls of « Options ».

The view condensed of step 59 gave way to the window of step 83 (its headings, its layout and its explanations:
test_e83_options_fenetre.py). What stays true is here: the accents and the backgrounds are swatches that
stay radios for the keyboard; the background row is the one of the theme in place; the switches are
named check boxes; the explanation of a setting describes its control.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from playwright.sync_api import expect

from options_fenetre import fenetre, ouvrir, rubrique
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

ACCENTS = ["Bleu électrique", "Cobalt", "Glacier", "Indigo", "Rose", "Orange", "Rouge framboise", "Ambre"]
FONDS = ["Graphite", "Nuit bleutée", "Noir profond", "Ardoise"]
FONDS_CLAIR = ["Papier", "Gris neutre", "Blanc pur", "Brume bleutée", "Lin"]
SWITCHES = {"Garder les fichiers récents": "Ouverture des documents", "Rouvrir la dernière session": "Ouverture des documents",
            "Rappel des champs obligatoires": "Enregistrement et impression",
            "Choisir les pages à imprimer": "Enregistrement et impression",
            "Encadrer les champs de calcul": "Sur la page"}
HEADING = {"Zoom à l'ouverture": "Ouverture des documents", "Affichage": "Ouverture des documents",
           "Copie de secours": "Enregistrement et impression", **SWITCHES}
LISTS = {"Zoom à l'ouverture": ["Largeur de la page", "Page entière", "100 %"],
         "Affichage": ["Une page", "Deux pages côte à côte"],
         "Copie de secours": ["Jamais", "30 s", "1 min", "2 min", "5 min"]}


def view(page):
    return fenetre(page)


def open_view(page, name="Apparence"):
    ouvrir(page, name)


def control(page, role, name):
    """The control `name`, its heading shown."""
    rubrique(page, HEADING[name])
    return view(page).get_by_role(role, name=name, exact=True)


def set_theme(page, theme):
    if page.evaluate("document.documentElement.dataset.theme") != theme:
        page.evaluate("document.getElementById('btn-theme').click()")   # the window makes the rail inert
        page.wait_for_function("(t) => document.documentElement.dataset.theme === t", arg=theme)


def group(page, name):
    return view(page).get_by_role("radiogroup", name=name, exact=True)


def stored_reglages(expected, timeout=10.0):
    path = Path(os.environ["EDITEUR_PDF_PREFERENCES"]).parent / "options.json"
    deadline = time.monotonic() + timeout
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


# ---- point 3 ------------------------------------------------------------------------------

def test_the_theme_is_a_selector_at_two_positions_in_agreement_with_the_rail(page):
    set_theme(page, "sombre")
    open_view(page)
    theme = group(page, "Thème")
    assert theme.get_by_role("radio").evaluate_all("(r) => r.map((x) => x.closest('label').textContent.trim())") \
        == ["Clair", "Sombre"]
    expect(theme.get_by_role("radio", name="Sombre")).to_be_checked()
    page.evaluate("document.getElementById('btn-theme').click()")   # the window makes the rail inert
    expect(theme.get_by_role("radio", name="Clair")).to_be_checked()
    theme.get_by_role("radio", name="Sombre").click()
    page.wait_for_function("document.documentElement.dataset.theme === 'sombre'")
    expect(theme.get_by_role("radio", name="Sombre")).to_be_checked()
    # the position in place is marked otherwise than by colour: bold and framed
    on = theme.locator(".is-on .e59-seg").evaluate("(s) => [getComputedStyle(s).fontWeight, getComputedStyle(s).boxShadow]")
    off = theme.locator(".e59-choice:not(.is-on) .e59-seg").evaluate(
        "(s) => [getComputedStyle(s).fontWeight, getComputedStyle(s).boxShadow]")
    assert int(on[0]) >= 600 and on[1] != "none" and int(off[0]) < 600 and off[1] == "none", (on, off)


# ---- points 4 and 5 ---------------------------------------------------------------------------

def _ring(radio):
    return radio.evaluate("""(r) => { const s = getComputedStyle(r.closest('label').querySelector('.e56-swatch'));
      return [s.outlineStyle, parseFloat(s.outlineWidth)]; }""")


def test_eight_accents_as_round_swatches_named_with_a_ring_and_the_name_beside(page):
    set_theme(page, "sombre")
    open_view(page)
    accents = group(page, "Couleur d'accent")
    radios = accents.get_by_role("radio")
    assert radios.evaluate_all("(r) => r.map((x) => x.closest('label').textContent.trim())") == ACCENTS
    assert radios.evaluate_all("(r) => r.map((x) => x.closest('label').title)") == ACCENTS
    assert radios.evaluate_all("""(r) => r.every((x) => {
      const s = x.closest('label').querySelector('.e56-swatch').getBoundingClientRect();
      return getComputedStyle(x.closest('label').querySelector('.e56-swatch')).borderRadius === '50%'
             && s.width >= 14 && Math.abs(s.width - s.height) < 0.5; })""")
    # one row: every swatch at the same height
    tops = radios.evaluate_all("(r) => r.map((x) => Math.round(x.closest('label').getBoundingClientRect().top))")
    assert len(set(tops)) == 1, tops
    expect(view(page).locator("#e59-accent-now")).to_have_text("Bleu électrique")
    assert _ring(accents.get_by_role("radio", name="Bleu électrique")) == ["solid", 2]
    assert _ring(accents.get_by_role("radio", name="Cobalt"))[0] == "none"
    accents.get_by_role("radio", name="Indigo").check()
    page.wait_for_function("document.documentElement.dataset.accent === 'indigo'")
    expect(view(page).locator("#e59-accent-now")).to_have_text("Indigo")
    assert _ring(accents.get_by_role("radio", name="Indigo")) == ["solid", 2]
    assert _ring(accents.get_by_role("radio", name="Bleu électrique"))[0] == "none"


def test_one_row_of_backgrounds_the_one_of_the_theme_each_theme_keeping_its_own(page):
    set_theme(page, "sombre")
    open_view(page)
    dark, light = group(page, "Fond du mode sombre"), group(page, "Fond du mode clair")
    expect(dark).to_be_visible()
    expect(light).to_be_hidden()
    assert dark.get_by_role("radio").evaluate_all("(r) => r.map((x) => x.closest('label').title)") == FONDS
    expect(view(page).locator("#e59-fond-now")).to_have_text("Graphite")
    dark.get_by_role("radio", name="Ardoise").check()
    page.wait_for_function("document.documentElement.dataset.fond === 'ardoise'")
    expect(view(page).locator("#e59-fond-now")).to_have_text("Ardoise")
    assert _ring(dark.get_by_role("radio", name="Ardoise")) == ["solid", 2]
    set_theme(page, "clair")
    expect(dark).to_be_hidden()
    expect(light).to_be_visible()
    assert light.get_by_role("radio").evaluate_all("(r) => r.map((x) => x.closest('label').title)") == FONDS_CLAIR
    expect(view(page).locator("#e59-fond-now")).to_have_text("Papier")
    light.get_by_role("radio", name="Lin").check()
    page.wait_for_function("document.documentElement.dataset.fondClair === 'lin'")
    expect(view(page).locator("#e59-fond-now")).to_have_text("Lin")
    set_theme(page, "sombre")
    expect(view(page).locator("#e59-fond-now")).to_have_text("Ardoise")
    assert page.evaluate("[document.documentElement.dataset.fond, document.documentElement.dataset.fondClair]") \
        == ["ardoise", "lin"]


# ---- point 6 ------------------------------------------------------------------------------

def test_tab_enters_the_group_the_arrows_choose_and_the_focus_shows(page):
    set_theme(page, "sombre")
    open_view(page)
    group(page, "Thème").get_by_role("radio", name="Sombre").focus()
    page.keyboard.press("Tab")
    at = page.evaluate("[document.activeElement.name, document.activeElement.value]")
    assert at == ["e56-accent", "bleu-electrique"], at
    swatch = view(page).locator("#e56-accent-group .e56-swatch").first
    shadow = swatch.evaluate("(s) => getComputedStyle(s).boxShadow")
    ink = page.evaluate("""() => { const p = document.createElement('span'); p.style.color = 'var(--accent-ink)';
      document.body.appendChild(p); const c = getComputedStyle(p).color; p.remove(); return c; }""")
    assert ink in shadow, (shadow, ink)
    page.keyboard.press("ArrowRight")
    page.wait_for_function("document.documentElement.dataset.accent === 'cobalt'")
    page.keyboard.press("Tab")
    assert page.evaluate("[document.activeElement.name, document.activeElement.value]") == ["e56-fond", "graphite"]
    page.keyboard.press("ArrowRight")
    page.wait_for_function("document.documentElement.dataset.fond === 'nuit-bleutee'")
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.id") == "e89-fond-liste"   # step 89
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.id") == "e58-reset-all"   # the last setting of the heading


# ---- points 7, 8 and 10 -------------------------------------------------------------------------

def test_lists_and_switches_named_and_space_toggles_a_switch(page):
    open_view(page)
    for name, labels in LISTS.items():
        box = control(page, "combobox", name)
        expect(box).to_be_visible()
        assert box.locator("option").evaluate_all("(o) => o.map((x) => x.textContent)") == labels
    for name in SWITCHES:
        expect(control(page, "checkbox", name)).to_be_checked()
    expect(control(page, "combobox", "Zoom à l'ouverture")).to_have_value("100")
    expect(control(page, "combobox", "Affichage")).to_have_value("une")
    expect(control(page, "combobox", "Copie de secours")).to_have_value("30")
    control(page, "checkbox", "Choisir les pages à imprimer").focus()
    page.keyboard.press("Space")
    page.wait_for_function("Editor.reglage('demander_portee') === false")
    control(page, "combobox", "Zoom à l'ouverture").select_option(label="Page entière")
    page.wait_for_function("Editor.reglage('zoom_ouverture') === 'page'")
    stored_reglages({"demander_portee": False, "zoom_ouverture": "page"})
    # a switch is drawn with its knob at right when on: not the colour alone
    rubrique(page, "Enregistrement et impression")
    knob = view(page).locator("#e58-rappel").evaluate("(b) => getComputedStyle(b).backgroundImage")
    off = view(page).locator("#e58-portee").evaluate("(b) => getComputedStyle(b).backgroundImage")
    assert "24px" in knob and "10px" in off, (knob, off)


def test_the_rescue_copy_never_is_the_copy_off_after_the_same_question(page):
    asked = []
    answers = [False, True]
    page.on("dialog", lambda d: (asked.append(d.message), d.accept() if answers.pop(0) else d.dismiss()))
    open_view(page)
    box = control(page, "combobox", "Copie de secours")
    box.select_option(label="Jamais")   # the question refused: the copy stays, at its interval
    expect(box).to_have_value("30")
    assert page.evaluate("Editor.reglage('secours')") is True
    box.select_option(label="Jamais")   # accepted
    expect(page.locator("#messages .message.success").last).to_contain_text("Copie de secours coupée")
    assert len(asked) == 2 and all("copies de secours qui restent sur ce PC sont effacées" in m for m in asked)
    assert page.evaluate("[Editor.reglage('secours'), Editor.reglage('secours_intervalle')]") == [False, 30]
    expect(box).to_have_value("0")
    box.select_option(label="2 min")    # a duration: the copy kept at that interval
    page.wait_for_function("Editor.reglage('secours') === true && Editor.reglage('secours_intervalle') === 120")
    stored_reglages({"secours": True, "secours_intervalle": 120})
    assert len(asked) == 2


# ---- point 9 ------------------------------------------------------------------------------

def test_kept_on_this_pc_three_lines_each_with_its_forget(page):
    page.evaluate("""async () => {
      const h = {'X-Editor-Token': new URLSearchParams(location.hash.slice(1)).get('token'), 'Content-Type': 'application/json'};
      for (const text of ['Lu et approuvé', 'Bon pour accord']) {
        await fetch('/api/mentions', {method: 'POST', headers: h, body: JSON.stringify({text})});
      }
    }""")
    open_view(page, "Gardé sur ce PC")
    sec = view(page).get_by_role("tabpanel")
    assert sec.locator(".e59-name").evaluate_all("(n) => n.map((x) => x.textContent)") == \
        ["Signature", "Mentions", "Style du texte"]
    assert sec.locator("button").evaluate_all("(b) => b.map((x) => x.textContent)") == ["Oublier"] * 3
    expect(view(page).locator("#e58-forget-mentions-state")).to_have_text("2 mentions sont gardées sur ce PC.")
    expect(sec.get_by_role("button", name="Oublier les mentions")).to_be_enabled()
    expect(sec.get_by_role("button", name="Oublier la signature")).to_be_disabled()
    expect(sec.get_by_role("button", name="Oublier le style")).to_be_disabled()


# ---- point 11 -----------------------------------------------------------------------------

def test_the_explanation_in_sight_describes_its_control(page):
    open_view(page)
    said = "(b) => document.getElementById(b.getAttribute('aria-describedby')).textContent"
    assert "« Imprimer une plage » reste dans « Pages »" in control(page, "checkbox", "Choisir les pages à imprimer").evaluate(said)
    for name in ("Zoom à l'ouverture", "Affichage"):
        assert "Vaut pour les documents ouverts ensuite" in control(page, "combobox", name).evaluate(said)
    # every control of the window has one, the groups of radios included
    without = view(page).evaluate("""(d) => [...d.querySelectorAll('.e59-row input:not([type=radio]), .e59-row select, .e59-row button, [role=radiogroup]')]
      .filter((c) => !(document.getElementById(c.getAttribute('aria-describedby')) || {textContent: ''}).textContent.trim())
      .map((c) => c.id)""")
    assert without == []
