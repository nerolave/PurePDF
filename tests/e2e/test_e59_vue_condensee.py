"""Step 59, recette points 1 to 11 in Chromium: the view « Options » condensed (maquette A).

The view holds four groups, « Apparence », « Documents », « Enregistrement et impression » and « Gardé
sur ce PC », then the link « Réinitialiser les options », nothing to unfold. Each setting is a line, its
name at left and its control at right, without a cut name nor anything past the panel, at 1024 px of
window (a panel of 284 px) and in the panel of 320 px. The accents and the backgrounds are swatches that
stay radios for the keyboard; the background row is the one of the theme in place. The switches are
named check boxes; the sentences of help of step 58 are the title of the name and a description.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest
from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

GROUPS = ["Apparence", "Documents", "Enregistrement et impression", "Gardé sur ce PC"]
ACCENTS = ["Bleu électrique", "Cobalt", "Glacier", "Indigo", "Rose", "Orange", "Rouge framboise", "Ambre"]
FONDS = ["Graphite", "Nuit bleutée", "Noir profond", "Ardoise"]
FONDS_CLAIR = ["Papier", "Gris neutre", "Blanc pur", "Brume bleutée", "Lin"]
SWITCHES = ["Garder les fichiers récents", "Rouvrir la dernière session", "Rappel des champs obligatoires",
            "Choisir les pages à imprimer", "Encadrer les champs de calcul"]
LISTS = {"Zoom à l'ouverture": ["Largeur de la page", "Page entière", "100 %"],
         "Affichage": ["Une page", "Deux pages côte à côte"],
         "Copie de secours": ["Jamais", "30 s", "1 min", "2 min", "5 min"]}
NAMES = ["Thème", "Accent", "Fond", "Zoom à l'ouverture", "Affichage", "Garder les fichiers récents",
         "Rouvrir la dernière session", "JavaScript des PDF", "Encadrer les champs de calcul", "Aides visuelles sur la page",
         "Copie de secours", "Rappel des champs obligatoires",
         "Choisir les pages à imprimer", "Signature", "Mentions", "Style du texte"]


def view(page):
    return page.locator("#panel-slot")


def open_view(page):
    page.get_by_role("navigation", name="Tâches").get_by_role("button", name="Options", exact=True).click()
    expect(view(page).get_by_role("heading", name="Gardé sur ce PC")).to_be_visible()
    expect(view(page).locator("#e58-forget-mentions-state")).not_to_contain_text("lecture")


def set_theme(page, theme):
    if page.evaluate("document.documentElement.dataset.theme") != theme:
        page.locator("#btn-theme").click()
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
        except (OSError, ValueError):
            got = None
        if got == expected:
            return
        assert time.monotonic() < deadline, f"options.json holds {got}, {expected} expected"
        time.sleep(0.05)


# ---- point 1 ------------------------------------------------------------------------------

def test_four_groups_in_order_then_the_link_and_nothing_to_unfold(page):
    open_view(page)
    assert view(page).locator("h3").evaluate_all("(h) => h.map((x) => x.textContent)") == GROUPS
    assert view(page).locator("details, summary, [aria-expanded]").count() == 0
    link = view(page).get_by_role("button", name="Réinitialiser les options", exact=True)
    expect(link).to_be_visible()
    # the link closes the view: nothing focusable nor any setting after it
    after = link.evaluate("""(l) => { const all = [...document.querySelectorAll('#panel-slot .e59-options *')];
      return all.slice(all.indexOf(l) + 1).filter((n) => n.matches('input, select, button, h3')).length; }""")
    assert after == 0
    # each name sits in its group, in order
    where = page.evaluate("""() => [...document.querySelectorAll('#panel-slot .e59-name')]
      .filter((n) => n.getClientRects().length).map((n) => [n.closest('section').querySelector('h3').textContent,
                                                            n.textContent])""")
    assert [n for _, n in where] == NAMES, where
    assert [g for g, _ in where] == ["Apparence"] * 3 + ["Documents"] * 7 + ["Enregistrement et impression"] * 3 \
        + ["Gardé sur ce PC"] * 3, where


# ---- point 2 ------------------------------------------------------------------------------

LAYOUT = """() => {
  const slot = document.getElementById('panel-slot');
  const bad = [];
  const edge = slot.getBoundingClientRect();
  for (const row of slot.querySelectorAll('.e59-row')) {
    if (!row.getClientRects().length) continue;
    const name = row.querySelector('.e59-name');
    const control = [...row.children].find((c) => !c.matches('.e59-left, .sr-only'));
    const n = name.getBoundingClientRect(), c = control.getBoundingClientRect();
    const lh = parseFloat(getComputedStyle(name).lineHeight);
    if (name.scrollWidth > name.clientWidth + 1 || n.height > lh * 1.5) bad.push(['name cut or wrapped', name.textContent]);
    if (!(c.left >= n.right - 1)) bad.push(['control not at right of the name', name.textContent]);
    if (!(c.top < n.bottom && c.bottom > n.top)) bad.push(['control not on the line of the name', name.textContent]);
    if (c.right > edge.right + 0.5 || c.left < edge.left) bad.push(['past the panel', name.textContent]);
  }
  // the choice shown by a list is never cut: its text fits the list, its arrow apart (20 px)
  const pen = document.createElement('canvas').getContext('2d');
  for (const box of slot.querySelectorAll('select')) {
    const s = getComputedStyle(box);
    pen.font = s.fontSize + ' ' + s.fontFamily;
    for (const o of box.options) {
      const room = box.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight) - 20;
      if (pen.measureText(o.textContent).width > room) bad.push(['list cut', o.textContent]);
    }
  }
  for (const n of slot.querySelectorAll('*')) {
    if (!n.getClientRects().length || n.matches('.sr-only, select, option')) continue;
    const r = n.getBoundingClientRect();
    if (r.right > edge.right + 0.5) bad.push(['wider than the panel', n.className || n.tagName]);
  }
  return {bad, wide: slot.scrollWidth > slot.clientWidth + 1};
}"""


@pytest.mark.parametrize("width, panel", [(1024, 284), (1440, 320)])
def test_one_line_per_setting_name_at_left_nothing_cut_nothing_past_the_panel(page, width, panel):
    page.set_viewport_size({"width": width, "height": 900})
    open_view(page)
    assert round(page.locator("#side").bounding_box()["width"]) in (panel, panel + 1)
    for theme in ("sombre", "clair"):
        set_theme(page, theme)
        # the longest names chosen: the line of the colours with « Rouge framboise » and « Brume bleutée »
        group(page, "Accent").get_by_role("radio", name="Rouge framboise").check()
        if theme == "clair":
            group(page, "Fond du mode clair").get_by_role("radio", name="Brume bleutée").check()
        view(page).get_by_role("combobox", name="Zoom à l'ouverture").select_option(label="Largeur de la page")
        view(page).get_by_role("combobox", name="Affichage").select_option(label="Deux pages côte à côte")
        out = page.evaluate(LAYOUT)
        assert out == {"bad": [], "wide": False}, (width, theme, out)


# ---- point 3 ------------------------------------------------------------------------------

def test_the_theme_is_a_selector_at_two_positions_in_agreement_with_the_rail(page):
    set_theme(page, "sombre")
    open_view(page)
    theme = group(page, "Thème")
    assert theme.get_by_role("radio").evaluate_all("(r) => r.map((x) => x.closest('label').textContent.trim())") \
        == ["Clair", "Sombre"]
    expect(theme.get_by_role("radio", name="Sombre")).to_be_checked()
    page.locator("#btn-theme").click()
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
    accents = group(page, "Accent")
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
    assert page.evaluate("document.activeElement.id") == "e58-zoom"


# ---- points 7, 8 and 10 -------------------------------------------------------------------------

def test_lists_and_switches_named_and_space_toggles_a_switch(page):
    open_view(page)
    for name, labels in LISTS.items():
        box = view(page).get_by_role("combobox", name=name, exact=True)
        expect(box).to_be_visible()
        assert box.locator("option").evaluate_all("(o) => o.map((x) => x.textContent)") == labels
    for name in SWITCHES:
        expect(view(page).get_by_role("checkbox", name=name, exact=True)).to_be_checked()
    expect(view(page).get_by_role("combobox", name="Zoom à l'ouverture")).to_have_value("100")
    expect(view(page).get_by_role("combobox", name="Affichage")).to_have_value("une")
    expect(view(page).get_by_role("combobox", name="Copie de secours")).to_have_value("30")
    view(page).get_by_role("checkbox", name="Choisir les pages à imprimer").focus()
    page.keyboard.press("Space")
    page.wait_for_function("Editor.reglage('demander_portee') === false")
    view(page).get_by_role("combobox", name="Zoom à l'ouverture").select_option(label="Page entière")
    page.wait_for_function("Editor.reglage('zoom_ouverture') === 'page'")
    stored_reglages({"demander_portee": False, "zoom_ouverture": "page"})
    # a switch is drawn with its knob at right when on: not the colour alone
    knob = view(page).locator("#e58-rappel").evaluate("(b) => getComputedStyle(b).backgroundImage")
    off = view(page).locator("#e58-portee").evaluate("(b) => getComputedStyle(b).backgroundImage")
    assert "24px" in knob and "10px" in off, (knob, off)


def test_the_rescue_copy_never_is_the_copy_off_after_the_same_question(page):
    asked = []
    answers = [False, True]
    page.on("dialog", lambda d: (asked.append(d.message), d.accept() if answers.pop(0) else d.dismiss()))
    open_view(page)
    box = view(page).get_by_role("combobox", name="Copie de secours", exact=True)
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
    open_view(page)
    sec = view(page).locator("section").filter(has=page.get_by_role("heading", name="Gardé sur ce PC"))
    assert sec.locator(".e59-name").evaluate_all("(n) => n.map((x) => x.textContent)") == \
        ["Signature", "Mentions", "Style du texte"]
    assert sec.locator("button").evaluate_all("(b) => b.map((x) => x.textContent)") == ["Oublier"] * 3
    expect(view(page).locator("#e58-forget-mentions-line-now")).to_have_text("2 gardées")
    expect(sec.get_by_role("button", name="Oublier les mentions")).to_be_enabled()
    expect(sec.get_by_role("button", name="Oublier la signature")).to_be_disabled()
    expect(sec.get_by_role("button", name="Oublier le style")).to_be_disabled()


# ---- point 11 -----------------------------------------------------------------------------

def test_the_sentences_of_help_are_title_and_description(page):
    open_view(page)
    portee = view(page).get_by_role("checkbox", name="Choisir les pages à imprimer")
    said = portee.evaluate("(b) => document.getElementById(b.getAttribute('aria-describedby')).textContent")
    assert "« Imprimer une plage » reste dans « Pages »" in said
    title = view(page).locator("#e59-portee-name").get_attribute("title")
    assert title == said
    for name in ("Zoom à l'ouverture", "Affichage"):
        box = view(page).get_by_role("combobox", name=name)
        assert box.evaluate("(b) => document.getElementById(b.getAttribute('aria-describedby')).textContent") == \
            "Vaut pour les documents ouverts ensuite, pas pour celui qui est affiché."
    for id_ in ("e58-recents-keep", "e58-rappel", "e58-secours"):
        assert view(page).locator("#" + id_).evaluate(
            "(b) => !!document.getElementById(b.getAttribute('aria-describedby')).textContent")
    # the description is out of sight, never a second line of the row
    assert view(page).locator(".e59-hint").evaluate_all(
        "(h) => h.every((x) => getComputedStyle(x).position === 'absolute' && x.getBoundingClientRect().width <= 1)")
