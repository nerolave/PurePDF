"""Step 83, recette points 1 to 5 in Chromium: « Options » is a window of six headings.

The gear of the rail opens a modal window in the middle of the page, the headings at left and the
settings of the one chosen at right, each with its name, an explanation in sight and its control.
Every setting of before the step is there (INVENTAIRE, taken from the view of step 82) and keeps its
effect. The keyboard does everything; the window opens again on the heading seen last.
"""

from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

import pytest
from playwright.sync_api import expect

from options_fenetre import KEYS, LECTURES, RUBRIQUES, fenetre, fermer, ouvrir, rubrique, theme
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

NAMES = list(RUBRIQUES)
# every control of the view of step 82, by its id (or the name of its radios), and its heading now
INVENTAIRE = {
    "e56-theme": "Apparence", "e56-accent": "Apparence", "e56-fond": "Apparence", "e56-fond-clair": "Apparence",
    "e58-zoom": "Ouverture des documents", "e58-affichage": "Ouverture des documents",
    "e58-session": "Ouverture des documents", "e58-recents-keep": "Ouverture des documents",
    "e82-aides-option": "Sur la page", "e69-cadres-calcul": "Sur la page",
    "e89-fond-liste": "Apparence",
    "e58-secours": "Enregistrement et impression", "e58-rappel": "Enregistrement et impression",
    "e58-portee": "Enregistrement et impression",
    "e68-js-defaut": "Sécurité et mises à jour", "e83-maj-auto": "Sécurité et mises à jour",
    "e58-forget-signature": "Gardé sur ce PC", "e58-forget-mentions": "Gardé sur ce PC",
    "e58-forget-style": "Gardé sur ce PC",
}


def reglages(expected, timeout=10.0):
    path = Path(os.environ["EDITEUR_PDF_PREFERENCES"]).parent / "options.json"
    deadline = time.monotonic() + timeout
    got = None
    while got != expected:
        assert time.monotonic() < deadline, f"options.json holds {got}, {expected} expected"
        time.sleep(0.05)
        try:
            got = json.loads(path.read_text(encoding="utf-8")).get("reglages")
        except (OSError, ValueError):
            got = None


def updates(page, available):
    """The answer of the server where the update exists (the executable installed) or not."""
    def answer(route):
        got = route.fetch()
        body = got.json()
        body["available"] = available
        route.fulfill(response=got, json=body)
    page.route(re.compile(r"/api/mise-a-jour$"), answer)


# ---- point 1 ------------------------------------------------------------------------------

def test_the_gear_opens_a_window_in_the_middle_with_the_headings_at_left(page):
    page.set_viewport_size({"width": 1264, "height": 821})
    gear = page.locator("#btn-options")
    expect(gear).to_have_attribute("aria-haspopup", "dialog")
    ouvrir(page)
    expect(page.get_by_role("dialog", name="Options", exact=True)).to_be_visible()
    assert fenetre(page).evaluate("(d) => d.matches(':modal')")
    box = fenetre(page).bounding_box()
    assert abs(box["x"] + box["width"] / 2 - 632) <= 1 and abs(box["y"] + box["height"] / 2 - 410.5) <= 1, box
    assert (round(box["width"]), round(box["height"])) == (820, 640)
    tabs = page.locator(".e83-tabs").bounding_box()
    panel = fenetre(page).get_by_role("tabpanel").bounding_box()
    assert tabs["x"] + tabs["width"] <= panel["x"]
    expect(gear).to_have_attribute("aria-expanded", "true")
    # the view of the panel of before is gone
    assert page.locator("#panel-slot .e59-row").count() == 0


@pytest.mark.parametrize("how", ["escape", "cross", "outside"])
def test_it_closes_by_escape_the_cross_and_a_click_outside(page, how):
    ouvrir(page)
    box = fenetre(page).bounding_box()
    if how == "escape":
        page.keyboard.press("Escape")
    elif how == "cross":
        fenetre(page).get_by_role("button", name="Fermer les options").click()
    else:
        page.mouse.click(box["x"] - 20, box["y"] + 40)
    expect(fenetre(page)).to_have_count(0)
    expect(page.locator("#btn-options")).to_be_focused()
    expect(page.locator("#btn-options")).to_have_attribute("aria-expanded", "false")
    ouvrir(page)   # and it opens again


def test_a_click_inside_or_a_drag_that_ends_outside_keeps_it(page):
    ouvrir(page)
    box = fenetre(page).bounding_box()
    page.mouse.click(box["x"] + 5, box["y"] + 5)
    page.mouse.click(box["x"] + 400, box["y"] + box["height"] - 10)
    page.mouse.move(box["x"] + 400, box["y"] + 150)
    page.mouse.down()
    page.mouse.move(box["x"] - 30, box["y"] + 150)
    page.mouse.up()
    page.wait_for_timeout(200)
    expect(fenetre(page)).to_be_visible()


# ---- point 2 ------------------------------------------------------------------------------

def test_six_headings_in_order_with_an_icon_and_every_setting_in_its_heading(page):
    updates(page, True)
    ouvrir(page)
    tabs = fenetre(page).get_by_role("tab")
    assert tabs.evaluate_all("(t) => t.map((x) => x.textContent)") == NAMES
    assert tabs.evaluate_all("(t) => t.every((x) => x.querySelector('svg path').getTotalLength() > 20)")
    found = {}
    for name, settings in RUBRIQUES.items():
        rubrique(page, name)
        panel = fenetre(page).get_by_role("tabpanel")
        expect(panel).to_have_count(1)
        expect(panel.get_by_role("heading", level=3)).to_have_text(name)
        expect(panel.locator(".e59-name:visible")).to_have_text(
            settings + (list(LECTURES.values()) if name == "Sécurité et mises à jour" else []))
        for key in panel.locator("input, select, .e59-row button").evaluate_all("(c) => c.map((x) => x.id || x.name)"):
            found[key] = name
    assert found == INVENTAIRE


def test_the_update_shows_only_where_it_exists_and_is_the_setting_of_a_propos(page):
    updates(page, False)
    ouvrir(page, "Sécurité et mises à jour")
    page.wait_for_timeout(500)
    expect(fenetre(page).locator("#e83-maj-card")).to_be_hidden()
    fermer(page)
    page.unroute(re.compile(r"/api/mise-a-jour$"))
    updates(page, True)
    ouvrir(page)
    box = fenetre(page).get_by_role("checkbox", name="Rechercher les mises à jour chaque jour", exact=True)
    expect(box).to_be_checked()
    expect(fenetre(page).locator("#e83-maj-hint")).to_contain_text("Aucune donnée des documents n'est envoyée.")
    with page.expect_response(lambda r: r.url.endswith("/api/mise-a-jour/option") and r.request.method == "PUT") as got:
        box.uncheck()
    assert got.value.json() == {"auto": False}
    fermer(page)
    ouvrir(page)
    expect(box).not_to_be_checked()


# ---- point 3 ------------------------------------------------------------------------------

LAYOUT = """() => {
  const dialog = document.getElementById('options-dialog');
  const edge = dialog.getBoundingClientRect();
  const bad = [];
  if (edge.left < 0 || edge.top < 0 || edge.right > innerWidth || edge.bottom > innerHeight) bad.push(['window past the page']);
  const cards = [...dialog.querySelectorAll('.e83-card')].filter((c) => c.getClientRects().length);
  for (const n of dialog.querySelectorAll('*')) {
    if (!n.getClientRects().length || n.closest('.sr-only, svg') || n.matches('option')) continue;
    if (n.scrollWidth > n.clientWidth + 1 && n.clientWidth && getComputedStyle(n).display !== 'inline') bad.push(['cut', n.id || n.className]);
    if (n.getBoundingClientRect().right > edge.right + 0.5) bad.push(['past the window', n.id || n.className]);
  }
  for (const card of cards) {
    const c = card.getBoundingClientRect();
    for (const row of card.querySelectorAll('.e59-row')) {
      const [left, control] = [row.children[0].getBoundingClientRect(), row.children[1].getBoundingClientRect()];
      const hint = row.querySelector('.e59-hint');
      if (!hint.textContent || !hint.getBoundingClientRect().height) bad.push(['no explanation', row.id]);
      if (control.right > c.right || left.left < c.left) bad.push(['past the card', row.id]);
      if (innerWidth > 760 && control.left < left.right) bad.push(['over the text', row.id]);
    }
  }
  const panels = dialog.querySelector('.e83-panels');
  return {bad, rows: cards.reduce((n, c) => n + c.querySelectorAll('.e59-row').length, 0),
          scroll: panels.scrollHeight > panels.clientHeight + 1};
}"""


@pytest.mark.parametrize("size", [(1024, 720), (1264, 821), (1920, 1080), (640, 480)])
def test_nothing_cut_nor_past_the_window_in_both_themes(page, size):
    updates(page, True)
    page.set_viewport_size({"width": size[0], "height": size[1]})
    ouvrir(page)
    expect(fenetre(page).locator("#e83-maj-card")).not_to_have_attribute("hidden", "")
    for name in ("clair", "sombre"):
        theme(page, name)
        for heading, settings in RUBRIQUES.items():
            rubrique(page, heading)
            got = page.evaluate(LAYOUT)
            assert got["bad"] == [] and got["rows"] == len(settings), (size, name, heading, got)
            assert size[0] < 1024 or not got["scroll"], (size, heading)


CONTRAST = """() => {
  const rgb = (c) => { const p = document.createElement('canvas').getContext('2d', {willReadFrequently: true});
    p.fillStyle = c; p.fillRect(0, 0, 1, 1); return [...p.getImageData(0, 0, 1, 1).data]; };
  const under = (n) => { const stack = []; for (let e = n; e; e = e.parentElement) {
      const p = document.createElement('canvas').getContext('2d'); stack.push(getComputedStyle(e).backgroundColor); }
    const p = document.createElement('canvas').getContext('2d', {willReadFrequently: true});
    for (const c of stack.reverse()) { p.fillStyle = c; p.fillRect(0, 0, 1, 1); }
    return [...p.getImageData(0, 0, 1, 1).data]; };
  const lum = (c) => { const f = c.slice(0, 3).map((v) => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; });
    return .2126 * f[0] + .7152 * f[1] + .0722 * f[2]; };
  const bad = [];
  for (const n of document.querySelectorAll('#options-dialog h2, #options-dialog h3, #options-dialog h4, #options-dialog p, ' +
      '.e83-tab > span, .e59-name, .e59-hint, .e59-now, .e59-seg, #e58-reset-all')) {
    if (!n.getClientRects().length) continue;
    const a = lum(rgb(getComputedStyle(n).color)), b = lum(under(n));
    const ratio = (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
    if (ratio < 4.5) bad.push([n.className || n.tagName, n.textContent.slice(0, 30), ratio.toFixed(2)]);
  }
  return bad;
}"""


def test_every_text_keeps_4_5_to_1_in_both_themes(page):
    ouvrir(page)
    for name in ("clair", "sombre"):
        theme(page, name)
        for heading in NAMES:
            rubrique(page, heading)
            page.mouse.move(2, 2)
            page.wait_for_timeout(200)   # the transition of the background of a button
            assert page.evaluate(CONTRAST) == [], (name, heading)


# ---- point 4 ------------------------------------------------------------------------------

def test_the_arrows_change_of_heading_and_tab_goes_to_the_settings(page):
    page.locator("#btn-options").focus()
    page.keyboard.press("Enter")
    selected = fenetre(page).get_by_role("tab", selected=True)
    expect(selected).to_be_focused()
    expect(selected).to_have_text("Apparence")
    for name in NAMES[1:]:
        page.keyboard.press("ArrowDown")
        expect(selected).to_have_text(name)
        expect(selected).to_be_focused()
        assert selected.evaluate("(t) => getComputedStyle(t).outlineStyle") == "solid"
        expect(fenetre(page).get_by_role("tabpanel").get_by_role("heading", level=3)).to_have_text(name)
    page.keyboard.press("ArrowDown")
    expect(selected).to_have_text(NAMES[0])
    page.keyboard.press("ArrowUp")
    expect(selected).to_have_text(NAMES[-1])
    page.keyboard.press("Home")
    expect(selected).to_have_text(NAMES[0])
    page.keyboard.press("End")
    expect(selected).to_have_text(NAMES[-1])


FOCUS = """() => { const a = document.activeElement; const s = getComputedStyle(a.classList.contains('e59-hit') ? a.nextElementSibling : a);
  return [a.id || a.name, s.outlineStyle !== 'none' || s.boxShadow !== 'none']; }"""


def test_tab_reaches_every_setting_with_a_focus_in_sight(page):
    updates(page, True)
    theme(page, "sombre")
    ouvrir(page)
    expect(fenetre(page).locator("#e83-maj-card")).not_to_have_attribute("hidden", "")
    expected = {"Apparence": ["e56-theme", "e56-accent", "e56-fond", "e89-fond-liste"]}
    for key, name in INVENTAIRE.items():
        if name not in ("Apparence", "Gardé sur ce PC"):   # nothing kept: its buttons are off
            expected.setdefault(name, []).append(key)
    expected["Sécurité et mises à jour"] += list(LECTURES)
    for key, name in zip(KEYS, NAMES):
        rubrique(page, name)
        reached = []
        for _ in range(len(expected.get(name, [])) + 3):
            page.keyboard.press("Tab")
            at, seen = page.evaluate(FOCUS)
            assert seen, (name, at)
            reached.append(at)
        assert reached == expected.get(name, []) + ["e58-reset-all", "e83-close", "e83-tab-" + key], (name, reached)


# ---- point 5 ------------------------------------------------------------------------------

def test_every_setting_applies_at_once_and_is_kept(page):
    ouvrir(page, "Ouverture des documents")
    page.get_by_label("Zoom à l'ouverture").select_option("page")
    page.get_by_label("Affichage", exact=True).select_option("deux")
    page.get_by_label("Rouvrir la dernière session").uncheck()
    rubrique(page, "Sur la page")
    page.get_by_role("checkbox", name="Aides visuelles", exact=True).uncheck()
    page.get_by_label("Encadrer les champs de calcul").uncheck()
    rubrique(page, "Enregistrement et impression")
    page.get_by_label("Copie de secours").select_option("120")
    page.get_by_label("Rappel des champs obligatoires").uncheck()
    page.get_by_label("Choisir les pages à imprimer").uncheck()
    chosen = {"zoom_ouverture": "page", "affichage_ouverture": "deux", "rouvrir_session": False,
              "aides_visuelles": False, "encadrer_calculs": False, "secours": True, "secours_intervalle": 120,
              "rappel_obligatoires": False, "demander_portee": False}
    for key, value in chosen.items():
        assert page.evaluate("(k) => Editor.reglage(k)", key) == value, key
    reglages({**chosen, "rubrique_options": "enregistrement"})   # before the window closes: written at once
    rubrique(page, "Sécurité et mises à jour")
    page.get_by_label("JavaScript des PDF").select_option("autorise")
    fermer(page)
    reglages({**chosen, "rubrique_options": "securite"})
    page.reload()
    page.wait_for_function("window.Editor && Editor.reglage && Editor.reglage('zoom_ouverture') === 'page'")
    ouvrir(page)
    expect(fenetre(page).get_by_role("tab", selected=True)).to_have_text("Sécurité et mises à jour")
    expect(page.get_by_label("JavaScript des PDF")).to_have_value("autorise")
    rubrique(page, "Enregistrement et impression")
    expect(page.get_by_label("Copie de secours")).to_have_value("120")
    expect(page.get_by_label("Choisir les pages à imprimer")).not_to_be_checked()


def test_the_late_write_of_the_heading_never_puts_back_an_old_setting(page):
    """The answer of the heading (every setting, as they were) comes after a setting changed."""
    page.evaluate("""() => { const real = window.fetch; window.__late = 0;
      window.fetch = async (u, o) => { const r = await real(u, o);
        if (o && typeof o.body === 'string' && o.body.includes('rubrique_options')) {
          await new Promise((done) => setTimeout(done, 700)); window.__late++; }
        return r; }; }""")
    ouvrir(page, "Sur la page")
    box = page.get_by_label("Encadrer les champs de calcul")
    page.evaluate("""() => { window.__seen = []; addEventListener('editor-reglages',
      () => window.__seen.push(Editor.reglage('encadrer_calculs'))); }""")
    box.uncheck()
    page.wait_for_function("window.__late === 1")   # precondition: the late answer came
    reglages({"rubrique_options": "page", "encadrer_calculs": False})
    page.wait_for_timeout(200)
    assert page.evaluate("window.__seen.every((v) => v === false)"), "the setting came back a moment"
    expect(box).not_to_be_checked()


def test_it_opens_again_on_the_heading_seen_last_which_the_reset_keeps(page):
    page.on("dialog", lambda d: d.accept())
    ouvrir(page, "Gardé sur ce PC")
    fermer(page)
    ouvrir(page)
    selected = fenetre(page).get_by_role("tab", selected=True)
    expect(selected).to_have_text("Gardé sur ce PC")
    fenetre(page).get_by_role("button", name="Réinitialiser les options").click()
    expect(fenetre(page).get_by_role("status")).to_have_text("Toutes les options sont revenues à leur réglage d'origine.")
    expect(selected).to_have_text("Gardé sur ce PC")
    page.keyboard.press("Escape")
    expect(fenetre(page)).to_have_count(0)
    ouvrir(page)
    expect(selected).to_have_text("Gardé sur ce PC")


def test_a_refused_write_is_said_in_the_window(page):
    page.route("**/api/options/reglages", lambda route: route.fulfill(
        status=422, json={"error": "options_write_failed", "detail": "x"}) if route.request.method == "PUT"
        else route.continue_())
    ouvrir(page, "Sur la page")
    page.get_by_label("Encadrer les champs de calcul").uncheck()
    said = fenetre(page).get_by_role("status")
    expect(said).to_contain_text("Le réglage n'a pas pu être enregistré")
    expect(said).to_be_visible()
    expect(page.get_by_label("Encadrer les champs de calcul")).to_be_checked()
    # the heading, no choice of the user, is never said: closing adds no message
    before = page.locator("#messages .message").count()
    fermer(page)
    page.wait_for_timeout(400)
    assert page.locator("#messages .message").count() == before
    ouvrir(page)
    expect(fenetre(page).get_by_role("tab", selected=True)).to_have_text("Sur la page")
