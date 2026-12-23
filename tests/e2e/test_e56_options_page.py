"""Step 56, recette 56 points 1 to 3, 5, 6, 8 and 10 in Chromium: the menu « Options ».

The button « Options » (a gear) sits at the bottom of the rail, between the theme and the panel; it
opens the window « Options » (step 83), whose heading « Apparence », the first, holds the
theme (the same setting as #btn-theme), the eight accents (one setting for both themes, each theme its
variant), the four backgrounds of the dark theme and the five of the light theme as named radios with
a swatch, and « Réinitialiser l'apparence ». A choice applies at once (attributes data-accent,
data-fond and data-fond-clair of <html>, read by app.css), is written to options.json next to
preferences.json (EDITEUR_PDF_PREFERENCES, a folder of the test) and is read again at the next load.
The two backgrounds are two settings apart; the warning stays amber in both themes.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from playwright.sync_api import expect

from options_fenetre import fenetre, ouvrir

ACCENTS = [("bleu-electrique", "Bleu électrique"), ("cobalt", "Cobalt"), ("glacier", "Glacier"),
           ("indigo", "Indigo"), ("rose", "Rose"), ("orange", "Orange"), ("framboise", "Rouge framboise"),
           ("ambre", "Ambre")]
FONDS = [("graphite", "Graphite"), ("nuit-bleutee", "Nuit bleutée"), ("noir-profond", "Noir profond"),
         ("ardoise", "Ardoise")]
FONDS_CLAIR = [("papier", "Papier"), ("gris-neutre", "Gris neutre"), ("blanc-pur", "Blanc pur"),
               ("brume-bleutee", "Brume bleutée"), ("lin", "Lin")]
DEFAULT = {"accent": "bleu-electrique", "fond": "graphite", "fond_clair": "papier"}
ATTRS = ("[document.documentElement.dataset.accent, document.documentElement.dataset.fond, "
         "document.documentElement.dataset.fondClair]")

# The light theme before step 56 (app/static/app.css, block .app[data-theme=clair], commit 0677331),
# as Chromium computes each value: « Papier » keeps all but the accent, the warning stays amber.
CLAIR = {
    "--bg": "#e6e3dc", "--chrome": "#f8f6f1", "--chrome-2": "#ffffff", "--chrome-3": "#ece9e2", "--rail": "#efece5",
    "--line": "#dcd8cf", "--line-strong": "#bdb8ac", "--text": "#23252b", "--muted": "#5d626d",
    "--ok": "#1a7f4b", "--danger": "#b3261e", "--warn-bg": "#fcefd3", "--warn": "#8a5200",
    "--float": "#ffffff", "--scroll": "#bdb8ac", "--scrim": "rgba(40,34,20,.4)",
    "--doc-case-frame": "#e8590c", "--doc-text-frame": "#1f5fd6", "--doc-proposal-frame": "#1a7f4b",
}
# The accents of the light theme (recette 56, point 5 of the amended recette): accent, on, soft, ink.
# « Ambre » is the light accent before step 56.
CLAIR_ACCENTS = {
    "bleu-electrique": ("#1f63f0", "#ffffff", "#dfe9ff", "#1447b8"),
    "cobalt": ("#2f4fd8", "#ffffff", "#e1e6fb", "#2238a8"),
    "glacier": ("#0a84c6", "#ffffff", "#d9eefa", "#06608f"),
    "indigo": ("#5a55e0", "#ffffff", "#e7e6fd", "#3f3ab8"),
    "rose": ("#e0307f", "#ffffff", "#fde3ef", "#b0185f"),
    "orange": ("#d85b09", "#ffffff", "#fde6d5", "#a84300"),   # #e8620a in the recette, darkened (pilot)
    "framboise": ("#d42a44", "#ffffff", "#fbe0e4", "#a81a31"),
    "ambre": ("#b47200", "#1f1500", "#fcefd3", "#8a5200"),
}
# The backgrounds of the light theme (point 6 bis): bg, chrome, chrome-2, line, text, muted
CLAIR_FONDS = {
    "papier": ("#e6e3dc", "#f8f6f1", "#ffffff", "#dcd8cf", "#23252b", "#5d626d"),
    "gris-neutre": ("#e9ecf1", "#f7f8fa", "#ffffff", "#d9dde4", "#1f2329", "#5a6170"),
    "blanc-pur": ("#f1f2f4", "#ffffff", "#f6f7f9", "#e2e4e8", "#1c1e22", "#5b606a"),
    "brume-bleutee": ("#e2e9f3", "#f3f6fb", "#ffffff", "#d1dae7", "#1c2433", "#566178"),
    "lin": ("#ebe5d6", "#faf6ec", "#fffdf7", "#ded5c0", "#2a2620", "#655d4f"),
}
ACCENT_VARS = ["--accent", "--accent-on", "--accent-soft", "--accent-ink"]
FOND_VARS = ["--bg", "--chrome", "--chrome-2", "--line", "--text", "--muted"]
# every variable a background or an accent sets (app/static/app.css, palette of step 56)
LOOK_VARS = ["--bg", "--chrome", "--chrome-2", "--chrome-3", "--rail", "--line", "--line-strong", "--text", "--muted",
             "--float", "--scroll", "--accent", "--accent-strong", "--accent-on", "--accent-soft", "--accent-ink"]
# Variables that never follow the accent nor the background (recette 56, point 8)
FIXED = ["--ok", "--danger", "--warn", "--warn-bg", "--doc-accent", "--doc-accent-wash", "--doc-sel",
         "--doc-accent-on", "--doc-hover-tag", "--doc-hover-on", "--doc-accent-ink", "--doc-edit-bg", "--field",
         "--field-line", "--page", "--sig-pad", "--sig-base", "--sig-hint", "--sig-text", "--sig-ink", "--sig-ink-1",
         "--sig-ink-2", "--sig-ink-3", "--doc-ink", "--doc-block-bg", "--form-line", "--form-bg", "--form-box",
         "--form-sig-bg", "--form-sig-hover", "--form-sig-ink", "--form-ro-bg", "--form-ro-line", "--form-ro-ink",
         "--form-ro-box", "--form-btn-bg", "--form-btn-ink", "--doc-case-frame", "--doc-text-frame",
         "--doc-proposal-frame"]

# the colour of a variable as Chromium paints it: a probe coloured by it
COLOURS = """(names) => {
  const probe = document.createElement('span');
  document.body.appendChild(probe);
  const out = {};
  for (const n of names) { probe.style.color = 'var(' + n + ')'; out[n] = getComputedStyle(probe).color; }
  probe.remove();
  return out;
}"""


def colours(page, names):
    return page.evaluate(COLOURS, list(names))


def css_colour(page, value):
    return page.evaluate("""(v) => { const p = document.createElement('span'); p.style.color = v;
      document.body.appendChild(p); const c = getComputedStyle(p).color; p.remove(); return c; }""", value)


def folder() -> Path:
    return Path(os.environ["EDITEUR_PDF_PREFERENCES"]).parent


def stored(timeout=10.0):
    deadline = time.monotonic() + timeout
    path = folder() / "options.json"
    while not path.exists():
        assert time.monotonic() < deadline, "options.json never written"
        time.sleep(0.05)
    return json.loads(path.read_text(encoding="utf-8"))


def wait_stored(expected, timeout=10.0):
    deadline = time.monotonic() + timeout
    while True:
        try:
            got = stored(timeout)
        except ValueError:
            got = None
        if got == expected:
            return
        assert time.monotonic() < deadline, f"options.json holds {got}, {expected} expected"
        time.sleep(0.05)


def look_read(page):
    page.wait_for_function("document.documentElement.dataset.fond && document.documentElement.dataset.accent"
                           " && document.documentElement.dataset.fondClair")


def put_look(page, accent=None, fond=None, fond_clair=None):
    page.evaluate("""([a, f, c]) => { const d = document.documentElement.dataset;
      if (a) d.accent = a; if (f) d.fond = f; if (c) d.fondClair = c; }""", [accent, fond, fond_clair])


def set_theme(page, theme):
    if page.evaluate("document.documentElement.dataset.theme") != theme:
        page.evaluate("document.getElementById('btn-theme').click()")   # the window makes the rail inert
        page.wait_for_function("(t) => document.documentElement.dataset.theme === t", arg=theme)


def rail(page):
    return page.get_by_role("navigation", name="Tâches")


def options_button(page):
    return rail(page).get_by_role("button", name="Options", exact=True)


def view(page):
    return fenetre(page)


def open_view(page):
    ouvrir(page, "Apparence")


def radio(page, group, label):
    # step 59: each choice is a group of radios drawn as swatches (role radiogroup)
    return view(page).get_by_role("radiogroup", name=group).get_by_role("radio", name=label, exact=True)


def held(page, name, value):
    """The radio of a choice, shown or not (step 59 shows one row of backgrounds, the one of the theme)."""
    return view(page).locator(f"input[type=radio][name={name}][value={value}]")


def wait_stored_look(expected, timeout=10.0):
    """The appearance part of options.json (« Réinitialiser les options » also writes the settings)."""
    deadline = time.monotonic() + timeout
    while True:
        try:
            got = {k: stored(timeout).get(k) for k in expected}
        except ValueError:
            got = None
        if got == expected:
            return
        assert time.monotonic() < deadline, f"options.json holds {got}, {expected} expected"
        time.sleep(0.05)


# ---- point 1 ------------------------------------------------------------------------------

def test_the_gear_sits_at_the_bottom_of_the_rail_with_the_other_buttons(page):
    button = options_button(page)
    expect(button).to_be_visible()
    expect(button).to_have_attribute("title", "Options")
    expect(button).to_have_attribute("aria-haspopup", "dialog")
    expect(button).to_have_class("util")
    # drawn in the page itself: no external resource, a gear of a circle and its teeth
    assert button.locator("svg circle").count() == 2 and button.locator("svg path").count() == 1
    order = page.evaluate("[...document.querySelectorAll('#rail > *')].map((e) => e.id || e.className)")
    assert order[-5:] == ["grow", "e80-rail", "btn-about", "btn-theme", "btn-options"], order  # step 67: no #btn-side
    # at the bottom, under the theme
    gear = button.bounding_box()
    theme = page.locator("#btn-theme").bounding_box()
    assert abs(gear["x"] - theme["x"]) < 1
    assert theme["y"] < gear["y"] <= theme["y"] + theme["height"] + 12


def test_the_button_by_the_keyboard_opens_and_escape_closes_back_to_the_button(page):
    button = options_button(page)
    expect(button).to_have_attribute("aria-expanded", "false")
    button.focus()
    page.keyboard.press("Enter")
    expect(view(page).get_by_role("heading", name="Options")).to_be_visible()
    expect(button).to_have_attribute("aria-expanded", "true")
    # into the view by the keyboard, then Échap: the view ends, the focus is back on the button
    radio(page, "Couleur d'accent", "Rose").focus()
    page.keyboard.press("Escape")
    expect(view(page)).to_be_hidden()
    expect(button).to_be_focused()
    expect(button).to_have_attribute("aria-expanded", "false")
    # Space opens it again, on its headings, and Échap closes it from there
    page.keyboard.press(" ")
    expect(view(page).get_by_role("heading", name="Options")).to_be_visible()
    expect(view(page).get_by_role("tab", selected=True)).to_be_focused()
    page.keyboard.press("Escape")
    expect(view(page)).to_be_hidden()
    expect(button).to_be_focused()


def test_a_second_click_on_the_button_closes_the_window(page):
    open_view(page)
    box = options_button(page).bounding_box()   # behind the window: a click outside
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    expect(view(page)).to_be_hidden()
    expect(options_button(page)).to_be_focused()


# ---- point 2 ------------------------------------------------------------------------------

def test_the_section_appearance_holds_named_radios_with_swatches_in_order(page):
    set_theme(page, "sombre")
    open_view(page)
    groups = view(page).get_by_role("tabpanel").locator("[role=radiogroup]")
    assert groups.evaluate_all("""(g) => g.map((x) => x.getAttribute('aria-label')
      || document.getElementById(x.getAttribute('aria-labelledby')).textContent)""") == \
        ["Thème", "Couleur d'accent", "Fond du mode sombre", "Fond du mode clair"]
    for theme in ("sombre", "clair"):
        set_theme(page, theme)
        expect(view(page)).to_be_visible()
        # step 59: one row of backgrounds, the one of the theme in place
        shown, other = ("Fond du mode sombre", "Fond du mode clair")[::1 if theme == "sombre" else -1]
        expect(view(page).locator(f"[role=radiogroup][aria-label='{other}']")).to_be_hidden()
        for group, items in (("Couleur d'accent", ACCENTS), ("Fond du mode sombre", FONDS),
                             ("Fond du mode clair", FONDS_CLAIR)):
            if group == other:
                continue
            box = view(page).get_by_role("radiogroup", name=group)
            names = box.get_by_role("radio").evaluate_all(
                "(r) => r.map((x) => [x.value, x.closest('label').textContent.trim()])")
            assert names == [list(i) for i in items], names
            for value, label in items:
                r = radio(page, group, label)
                expect(r).to_be_visible()
                swatch = r.locator("xpath=..").locator(".e56-swatch")
                expect(swatch).to_be_visible()
                background = swatch.evaluate("(s) => getComputedStyle(s).backgroundColor")
                # the swatch of an accent shows its variant in the theme in place
                if group == "Couleur d'accent":
                    variable = f"--e56-{value}" if theme == "sombre" else f"--e56-clair-{value}"
                else:
                    variable = f"--e56-{value}-bg"
                assert background == colours(page, [variable])[variable] and background != "rgba(0, 0, 0, 0)", \
                    (theme, value, background)
    expect(radio(page, "Thème", "Clair")).to_be_visible()
    expect(radio(page, "Thème", "Sombre")).to_be_visible()
    # step 59: « Réinitialiser l'apparence » gave way to the link of the whole view
    expect(view(page).get_by_role("button", name="Réinitialiser les options")).to_be_visible()


def test_the_choice_in_place_is_marked_otherwise_than_by_colour(page):
    open_view(page)
    expect(radio(page, "Couleur d'accent", "Bleu électrique")).to_be_checked()
    expect(held(page, "e56-fond", "graphite")).to_be_checked()
    expect(held(page, "e56-fond-clair", "papier")).to_be_checked()
    # step 59: a ring around the swatch in place and its name written beside « Accent », not a tick
    on = view(page).locator(".e56-choice.is-on").filter(has_text="Bleu électrique")
    ring = on.locator(".e56-swatch").evaluate("(s) => [getComputedStyle(s).outlineStyle, getComputedStyle(s).outlineWidth]")
    off = view(page).locator(".e56-choice").filter(has_text="Cobalt")
    assert ring == ["solid", "2px"], ring
    assert off.locator(".e56-swatch").evaluate("(s) => getComputedStyle(s).outlineStyle") == "none"
    expect(view(page).locator("#e59-accent-now")).to_have_text("Bleu électrique")


def test_the_theme_of_the_view_and_the_theme_button_stay_in_agreement(page):
    set_theme(page, "clair")
    open_view(page)
    expect(radio(page, "Thème", "Clair")).to_be_checked()
    # the button of the rail: the view follows
    page.evaluate("document.getElementById('btn-theme').click()")   # the window makes the rail inert
    expect(radio(page, "Thème", "Sombre")).to_be_checked()
    assert page.evaluate("document.documentElement.dataset.theme") == "sombre"
    # the view: the same way as the button, written to preferences.json
    radio(page, "Thème", "Clair").check()
    page.wait_for_function("document.documentElement.dataset.theme === 'clair'")
    prefs = Path(os.environ["EDITEUR_PDF_PREFERENCES"])
    deadline = time.monotonic() + 10
    while not (prefs.exists() and json.loads(prefs.read_text(encoding="utf-8")) == {"theme": "clair"}):
        assert time.monotonic() < deadline, "the theme chosen in the view was not written"
        time.sleep(0.05)
    expect(radio(page, "Thème", "Clair")).to_be_checked()
    expect(view(page)).to_be_visible()


# ---- point 3, 4 ---------------------------------------------------------------------------

def test_defaults_without_a_file_and_nothing_written_by_the_reading(page):
    look_read(page)
    assert page.evaluate(ATTRS) == ["bleu-electrique", "graphite", "papier"]
    assert not (folder() / "options.json").exists() and not (folder() / "options.lock").exists()


def test_a_choice_applies_at_once_is_written_and_kept_at_the_next_load(page):
    set_theme(page, "sombre")
    look_read(page)
    open_view(page)
    radio(page, "Couleur d'accent", "Rose").check()
    # at once, no button « Appliquer »: the colours of the page are the ones of the accent
    assert colours(page, ["--accent"])["--accent"] == "rgb(255, 79, 154)"
    radio(page, "Fond du mode sombre", "Nuit bleutée").check()
    assert colours(page, ["--bg"])["--bg"] == "rgb(11, 16, 32)"
    assert page.locator("#side").evaluate("(s) => getComputedStyle(s).backgroundColor") in \
        (colours(page, ["--chrome"])["--chrome"], colours(page, ["--chrome-2"])["--chrome-2"])
    # step 59: the light row shows in the light theme; its background does not touch the dark one
    set_theme(page, "clair")
    radio(page, "Fond du mode clair", "Lin").check()
    set_theme(page, "sombre")
    assert colours(page, ["--bg"])["--bg"] == "rgb(11, 16, 32)"
    wait_stored({"accent": "rose", "fond": "nuit-bleutee", "fond_clair": "lin"})
    page.reload()
    page.wait_for_function("window.Editor && Editor.ready")
    page.evaluate("Editor.ready")
    look_read(page)
    assert page.evaluate(ATTRS) == ["rose", "nuit-bleutee", "lin"]
    open_view(page)
    expect(radio(page, "Couleur d'accent", "Rose")).to_be_checked()
    expect(radio(page, "Fond du mode sombre", "Nuit bleutée")).to_be_checked()
    expect(held(page, "e56-fond-clair", "lin")).to_be_checked()
    # the light theme then shows the light variant of the accent on « Lin »
    set_theme(page, "clair")
    got = colours(page, ["--accent", "--bg"])
    assert got == {"--accent": css_colour(page, "#e0307f"), "--bg": css_colour(page, "#ebe5d6")}, got


def test_the_arrow_keys_choose_at_once(page):
    set_theme(page, "sombre")
    look_read(page)
    open_view(page)
    radio(page, "Couleur d'accent", "Bleu électrique").focus()
    page.keyboard.press("ArrowDown")
    page.wait_for_function("document.documentElement.dataset.accent === 'cobalt'")
    wait_stored({"accent": "cobalt", "fond": "graphite", "fond_clair": "papier"})


def test_reset_gives_back_blue_graphite_and_paper_and_keeps_the_theme(page):
    set_theme(page, "sombre")
    look_read(page)
    open_view(page)
    radio(page, "Couleur d'accent", "Orange").check()
    radio(page, "Fond du mode sombre", "Ardoise").check()
    set_theme(page, "clair")
    radio(page, "Fond du mode clair", "Brume bleutée").check()
    set_theme(page, "sombre")
    wait_stored({"accent": "orange", "fond": "ardoise", "fond_clair": "brume-bleutee"})
    # step 59: « Réinitialiser les options », after its question, gives the same look back
    page.on("dialog", lambda d: d.accept())
    view(page).get_by_role("button", name="Réinitialiser les options").click()
    page.wait_for_function("document.documentElement.dataset.accent === 'bleu-electrique' && "
                           "document.documentElement.dataset.fond === 'graphite' && "
                           "document.documentElement.dataset.fondClair === 'papier'")
    expect(radio(page, "Couleur d'accent", "Bleu électrique")).to_be_checked()
    expect(radio(page, "Fond du mode sombre", "Graphite")).to_be_checked()
    expect(held(page, "e56-fond-clair", "papier")).to_be_checked()
    assert page.evaluate("document.documentElement.dataset.theme") == "sombre"
    assert colours(page, ["--accent"])["--accent"] == "rgb(47, 125, 255)"
    wait_stored_look(DEFAULT)


def test_a_refused_write_says_so_in_french(page):
    look_read(page)
    page.route("**/api/options", lambda route: route.fulfill(
        status=422, content_type="application/json",
        body=json.dumps({"error": "options_write_failed", "detail": "x"})) if route.request.method == "PUT"
        else route.continue_())
    open_view(page)
    radio(page, "Couleur d'accent", "Glacier").check()
    expect(page.locator("#messages .message.error").last).to_contain_text(
        "L'apparence n'a pas pu être enregistrée")


# ---- point 5, 8, 10: the variables -------------------------------------------------------

def test_the_dark_default_is_electric_blue_on_graphite(page):
    set_theme(page, "sombre")
    look_read(page)
    got = colours(page, ["--accent", "--accent-ink", "--accent-soft", "--bg", "--chrome", "--text"])
    assert got == {"--accent": "rgb(47, 125, 255)", "--accent-ink": "rgb(138, 182, 255)",
                   "--accent-soft": "rgba(47, 125, 255, 0.165)", "--bg": "rgb(18, 19, 22)",
                   "--chrome": "rgb(28, 29, 33)", "--text": "rgb(236, 238, 242)"}, got


def test_each_accent_and_background_gives_its_values_and_the_rest_stays(page):
    set_theme(page, "sombre")
    look_read(page)
    base = colours(page, FIXED)
    expected = {
        "cobalt": "#577fff", "glacier": "#00a8ff", "indigo": "#6f7dff", "rose": "#ff4f9a", "orange": "#ff7a1a",
        "framboise": "#f0364f", "ambre": "#f2a93b", "bleu-electrique": "#2f7dff"}
    bgs = {"graphite": "#121316", "nuit-bleutee": "#0b1020", "noir-profond": "#050506", "ardoise": "#0e1418"}
    gaps = []
    for accent, value in expected.items():
        for fond, bg in bgs.items():
            put_look(page, accent, fond)
            got = colours(page, ["--accent", "--bg"] + FIXED)
            if got["--accent"] != css_colour(page, value) or got["--bg"] != css_colour(page, bg):
                gaps.append(f"{accent}/{fond}: {got['--accent']} {got['--bg']}")
            changed = [n for n in FIXED if got[n] != base[n]]
            if changed:
                gaps.append(f"{accent}/{fond}: changed {changed}")
    assert not gaps, gaps
    # the warning stays amber whatever the accent
    assert base["--warn"] == "rgb(255, 199, 111)" and base["--warn-bg"] == "rgba(242, 169, 59, 0.18)"


def test_the_light_default_is_electric_blue_on_paper_and_amber_stays_the_warning(page):
    set_theme(page, "clair")
    look_read(page)
    expected = {n: css_colour(page, v) for n, v in CLAIR.items()}
    expected.update({n: css_colour(page, v) for n, v in zip(ACCENT_VARS, CLAIR_ACCENTS["bleu-electrique"])})
    got = colours(page, list(expected))
    assert got == expected, {n: got[n] for n in expected if got[n] != expected[n]}


def test_each_light_accent_and_background_gives_its_values_and_the_rest_stays(page):
    set_theme(page, "clair")
    look_read(page)
    base = colours(page, FIXED)
    gaps = []
    for accent, values in CLAIR_ACCENTS.items():
        for fond, fvalues in CLAIR_FONDS.items():
            put_look(page, accent, None, fond)
            got = colours(page, ACCENT_VARS + FOND_VARS + FIXED)
            want = dict(zip(ACCENT_VARS + FOND_VARS, values + fvalues))
            gaps += [f"{accent}/{fond} {n}: {got[n]}" for n, v in want.items() if got[n] != css_colour(page, v)]
            changed = [n for n in FIXED if got[n] != base[n]]
            if changed:
                gaps.append(f"{accent}/{fond}: changed {changed}")
    assert not gaps, gaps
    # the warning stays amber whatever the accent
    assert base["--warn"] == css_colour(page, "#8a5200") and base["--warn-bg"] == css_colour(page, "#fcefd3")


def test_the_two_backgrounds_are_two_settings_apart(page):
    """The background of one theme never moves the colours of the other (amended recette, point 2)."""
    look_read(page)
    gaps = []
    for theme, other, values in (("sombre", "fond_clair", [f for f, _ in FONDS_CLAIR]),
                                 ("clair", "fond", [f for f, _ in FONDS])):
        set_theme(page, theme)
        put_look(page, "rose", "ardoise", "lin")
        base = colours(page, LOOK_VARS)
        for value in values:
            put_look(page, **{other: value})
            got = colours(page, LOOK_VARS)
            gaps += [f"{theme}, {other}={value} {n}: {got[n]}" for n in LOOK_VARS if got[n] != base[n]]
        put_look(page, fond="ardoise", fond_clair="lin")
    assert not gaps, gaps


def test_the_light_theme_is_never_painted_with_a_choice_of_the_dark_one(page):
    """data-fond names no background of the light theme: Papier stays when only it is set."""
    set_theme(page, "clair")
    look_read(page)
    expected = {n: css_colour(page, v) for n, v in zip(FOND_VARS, CLAIR_FONDS["papier"])}
    for fond, _ in FONDS:
        put_look(page, "bleu-electrique", fond, "papier")
        got = colours(page, FOND_VARS)
        assert got == expected, (fond, got)
