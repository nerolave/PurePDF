"""Step 58, recette points 1 to 8 and 10 in Chromium: the sections of the view « Options ».

Under « Apparence » (step 56) the view holds the settings of step 58, drawn since step 59 in the groups
« Documents », « Enregistrement et impression » and « Gardé sur ce PC », then the link « Réinitialiser
les options »: each setting a named control under the title of its group, reached by the keyboard,
readable in both themes and at 1024 px. A change applies at once (Editor.reglage), is written to options.json under
« reglages » (EDITEUR_PDF_PREFERENCES, a folder of the test) and is read again at the next load.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

SECTIONS = ["Apparence", "Documents", "Enregistrement et impression", "Gardé sur ce PC"]
DEFAULTS = {"zoom_ouverture": "100", "affichage_ouverture": "une", "rouvrir_session": True, "secours": True,
            "secours_intervalle": 30, "rappel_obligatoires": True, "demander_portee": True,
            "encadrer_calculs": True, "aides_visuelles": True, "aides_affichees": True}
# step 59: four switches, and « Copie de secours » a list whose « Jamais » is the copy off
CHECKS = ["Garder les fichiers récents", "Rouvrir la dernière session", "Rappel des champs obligatoires",
          "Choisir les pages à imprimer", "Encadrer les champs de calcul", "Aides visuelles sur la page"]
RADIOS = {"Zoom à l'ouverture": ["Largeur de la page", "Page entière", "100 %"],
          "Affichage": ["Une page", "Deux pages côte à côte"],
          "Copie de secours": ["Jamais", "30 s", "1 min", "2 min", "5 min"]}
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
        except (OSError, ValueError):
            got = None
        if got == expected:
            return
        assert time.monotonic() < deadline, f"options.json holds {got}, {expected} expected"
        time.sleep(0.05)


def view(page):
    return page.locator("#panel-slot")


def open_view(page):
    page.get_by_role("navigation", name="Tâches").get_by_role("button", name="Options", exact=True).click()
    expect(view(page).get_by_role("heading", name="Gardé sur ce PC")).to_be_visible()
    # what « Signature et mentions » says is read
    expect(view(page).locator("#e58-forget-mentions-state")).not_to_contain_text("lecture")


def set_theme(page, theme):
    if page.evaluate("document.documentElement.dataset.theme") != theme:
        page.locator("#btn-theme").click()
        page.wait_for_function("(t) => document.documentElement.dataset.theme === t", arg=theme)


def reglage(page, key):
    return page.evaluate("(k) => Editor.reglage(k)", key)


def test_the_sections_follow_appearance_each_with_its_named_controls(page):
    open_view(page)
    headings = view(page).locator("h3").evaluate_all("(h) => h.map((x) => x.textContent)")
    assert headings == SECTIONS
    for name in CHECKS:
        expect(view(page).get_by_role("checkbox", name=name, exact=True)).to_be_visible()
    for group, labels in RADIOS.items():
        box = view(page).get_by_role("combobox", name=group, exact=True)
        assert box.locator("option").evaluate_all("(r) => r.map((x) => x.textContent.trim())") == labels
    for name in BUTTONS:
        expect(view(page).get_by_role("button", name=name, exact=True)).to_be_visible()
    # each control sits in the section of its title
    where = page.evaluate("""() => {
      const out = {};
      for (const c of document.querySelectorAll('#panel-slot input, #panel-slot select, #panel-slot button.e58-forget, #e58-reset-all')) {
        const sec = c.closest('section');
        out[c.id || c.name + ':' + c.value] = sec ? sec.querySelector('h3').textContent : null;
      }
      return out;
    }""")
    assert where["e58-recents-keep"] == where["e58-session"] == "Documents"
    assert where["e58-zoom"] == where["e58-affichage"] == "Documents"
    assert where["e58-secours"] == where["e58-rappel"] == where["e58-portee"] == "Enregistrement et impression"
    assert where["e58-forget-signature"] == where["e58-forget-style"] == "Gardé sur ce PC"
    assert where["e58-reset-all"] is None   # the link closes the view, under the four groups


def test_the_defaults_are_shown_and_nothing_is_written_by_the_view(page):
    assert page.evaluate("() => Object.fromEntries(Object.keys(%s).map((k) => [k, Editor.reglage(k)]))"
                         % json.dumps(DEFAULTS)) == DEFAULTS
    open_view(page)
    for name in CHECKS:
        expect(view(page).get_by_role("checkbox", name=name, exact=True)).to_be_checked()
    for group, value in (("Zoom à l'ouverture", "100"), ("Affichage", "une"), ("Copie de secours", "30")):
        expect(view(page).get_by_role("combobox", name=group, exact=True)).to_have_value(value)
    expect(view(page).locator("#e58-forget-signature-state")).to_have_text("Aucune signature n'est gardée.")
    expect(view(page).locator("#e58-forget-mentions-state")).to_have_text("Aucune mention n'est gardée.")
    expect(view(page).locator("#e58-forget-style-state")).to_have_text("Aucun style de l'outil « Texte » n'est retenu.")
    for name in BUTTONS[:3]:
        expect(view(page).get_by_role("button", name=name, exact=True)).to_be_disabled()
    page.wait_for_timeout(300)
    assert not (folder() / "options.json").exists()


def test_a_change_applies_at_once_is_written_and_read_again_at_the_next_load(page):
    open_view(page)
    view(page).get_by_role("combobox", name="Zoom à l'ouverture").select_option(label="Page entière")
    assert reglage(page, "zoom_ouverture") == "page"
    view(page).get_by_role("checkbox", name="Choisir les pages à imprimer").uncheck()
    assert reglage(page, "demander_portee") is False
    view(page).get_by_role("combobox", name="Copie de secours").select_option(label="2 min")
    view(page).get_by_role("checkbox", name="Rappel des champs obligatoires").uncheck()
    # a duration chosen in the list writes the copy kept with it (step 59)
    stored_reglages({"zoom_ouverture": "page", "demander_portee": False, "secours": True, "secours_intervalle": 120,
                     "rappel_obligatoires": False})
    page.reload()
    page.evaluate("Editor.ready")
    page.wait_for_function("Editor.reglage('zoom_ouverture') === 'page'")
    open_view(page)
    expect(view(page).get_by_role("combobox", name="Zoom à l'ouverture")).to_have_value("page")
    expect(view(page).get_by_role("combobox", name="Copie de secours")).to_have_value("120")
    expect(view(page).get_by_role("checkbox", name="Choisir les pages à imprimer")).not_to_be_checked()
    expect(view(page).get_by_role("checkbox", name="Rappel des champs obligatoires")).not_to_be_checked()
    assert reglage(page, "secours") is True


def test_the_keyboard_reaches_every_setting_in_order(page):
    open_view(page)
    # from the row of the backgrounds, the last control of « Apparence » (step 59)
    first = view(page).locator(".e59-squares:not([hidden]) input:checked")
    first.focus()
    reached = []
    for _ in range(40):
        page.keyboard.press("Tab")
        at = page.evaluate("""() => { const a = document.activeElement;
          return a && a.closest('#panel-slot') ? (a.id || a.name) : null; }""")
        if at is None:
            break
        reached.append(at)
    assert reached == ["e58-zoom", "e58-affichage", "e58-recents-keep", "e58-session", "e68-js-defaut", "e69-cadres-calcul",
                       "e82-aides-option", "e58-secours",
                       "e58-rappel", "e58-portee", "e58-reset-all"], reached
    # Space ticks a box, the arrows choose in a list
    view(page).get_by_role("checkbox", name="Choisir les pages à imprimer").focus()
    page.keyboard.press("Space")
    page.wait_for_function("Editor.reglage('demander_portee') === false")
    view(page).get_by_role("combobox", name="Zoom à l'ouverture").focus()
    page.keyboard.press("ArrowUp")
    page.wait_for_function("Editor.reglage('zoom_ouverture') === 'page'")


def test_readable_in_both_themes_and_at_1024_px(page):
    page.set_viewport_size({"width": 1024, "height": 720})
    open_view(page)
    for theme in ("clair", "sombre"):
        set_theme(page, theme)
        out = page.evaluate("""() => {
          const probe = (c) => { const s = getComputedStyle(c); return [s.color, s.backgroundColor]; };
          const slot = document.getElementById('panel-slot');
          const bad = [];
          for (const n of slot.querySelectorAll('.e59-group h3, .e59-name, .e59-now, .e59-seg')) {
            const r = n.getBoundingClientRect();
            if (r.width <= 0 || r.height <= 0) bad.push(['hidden', n.textContent]);
            if (n.scrollWidth > n.clientWidth + 1 && getComputedStyle(n).overflow !== 'visible') bad.push(['cut', n.textContent]);
          }
          return {bad, wide: slot.scrollWidth > slot.clientWidth + 1, color: probe(slot.querySelector('.e59-name'))[0],
                  hint: probe(slot.querySelector('.e59-now'))[0]};
        }""")
        assert out["bad"] == [] and not out["wide"], (theme, out)
        assert out["color"] != out["hint"]
    # the text keeps its contrast against the panel: the colour of the text of the theme
    text = page.evaluate("getComputedStyle(document.querySelector('.e59-name')).color")
    probe = page.evaluate("""() => { const p = document.createElement('span'); p.style.color = 'var(--text)';
      document.body.appendChild(p); const c = getComputedStyle(p).color; p.remove(); return c; }""")
    assert text == probe


def test_a_refused_write_says_so_in_french_and_the_view_comes_back(page):
    page.route("**/api/options/reglages", lambda route: route.fulfill(
        status=422, content_type="application/json",
        body=json.dumps({"error": "options_write_failed", "detail": "x"})) if route.request.method == "PUT"
        else route.continue_())
    open_view(page)
    box = view(page).get_by_role("checkbox", name="Choisir les pages à imprimer")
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
    view(page).get_by_role("radio", name="Rose").check()
    view(page).get_by_role("combobox", name="Zoom à l'ouverture").select_option(label="Largeur de la page")
    view(page).get_by_role("combobox", name="Affichage").select_option(label="Deux pages côte à côte")
    view(page).get_by_role("combobox", name="Copie de secours").select_option(label="5 min")
    page.wait_for_function("Editor.reglage('secours_intervalle') === 300")
    for name in CHECKS[1:]:
        view(page).get_by_role("checkbox", name=name, exact=True).uncheck()
    view(page).get_by_role("combobox", name="Copie de secours").select_option(label="Jamais")   # the copy off, accepted
    view(page).get_by_role("checkbox", name=CHECKS[0], exact=True).uncheck()   # « Ne plus garder », accepted
    page.wait_for_function("Editor.reglage('demander_portee') === false && Editor.reglage('secours') === false")
    asked.clear()
    view(page).get_by_role("button", name="Réinitialiser les options").click()
    expect(page.locator("#messages .message.success").last).to_contain_text("Toutes les options sont revenues")
    assert any("Réinitialiser toutes les options\u00a0?" in m and "Rien n'est effacé" in m for m in asked), asked
    # the theme in place stays (amendment of point 7, answer of the human of 2026-11-30)
    assert page.evaluate("document.documentElement.dataset.theme") == "sombre"
    assert page.evaluate("document.documentElement.dataset.accent") == "bleu-electrique"
    stored_reglages(DEFAULTS)
    for name in CHECKS:
        expect(view(page).get_by_role("checkbox", name=name, exact=True)).to_be_checked()
    expect(view(page).get_by_role("combobox", name="Zoom à l'ouverture")).to_have_value("100")
    expect(view(page).get_by_role("combobox", name="Affichage")).to_have_value("une")
    expect(view(page).get_by_role("combobox", name="Copie de secours")).to_have_value("30")
    # the mention and the style are still there
    expect(view(page).locator("#e58-forget-mentions-state")).to_have_text("1 mention est gardée sur ce PC.")
    expect(view(page).locator("#e58-forget-style-state")).to_have_text("Un style de l'outil « Texte » est retenu.")
