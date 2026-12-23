"""Step 59, recette point 15 in Chromium: in each of the 72 combinations of accent and background, the
ring of the swatch in place and the outline of the focus of the view « Options » keep 3:1 against the
card they are drawn on (step 83). The contrasts of the variables themselves (point 7 of recette 56) stay proved
by tests/e2e/test_e56_contraste.py, which this step does not touch.
"""

from __future__ import annotations

import re

from playwright.sync_api import expect

from options_fenetre import rubrique
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences
import test_e56_contraste as c56
import test_e56_options_page as opt

MEASURE = """() => {
  const slot = document.getElementById('options-dialog');
  const panel = getComputedStyle(slot.querySelector('.e83-card')).backgroundColor;
  const ring = (sel) => getComputedStyle(slot.querySelector(sel)).outlineColor;
  const shadow = (sel) => getComputedStyle(slot.querySelector(sel)).boxShadow;
  return {panel, accent: ring('#e56-accent-group .is-on .e56-swatch'),
          fond: ring('.e59-squares:not([hidden]) .is-on .e56-swatch'),
          focus: shadow('#e56-accent-group .is-on .e56-swatch'),
          theme: getComputedStyle(slot.querySelector('#e56-theme-group .is-on .e59-seg')).boxShadow,
          switch: getComputedStyle(slot.querySelector('#e58-rappel')).outlineColor,
          on: getComputedStyle(slot.querySelector('#e58-rappel:checked')).boxShadow};
}"""


def _rgb(css):
    return tuple(float(v) for v in re.findall(r"[0-9.]+", css)[:3])


def _last_colour(shadow):
    return re.findall(r"rgba?\([^)]*\)", shadow)[-1]


def test_ring_and_focus_hold_3_to_1_in_the_72_combinations(page):
    assert len(c56.COMBINATIONS) == 72
    opt.look_read(page)
    opt.open_view(page)
    gaps = []
    for theme, accent, fond in c56.COMBINATIONS:
        opt.set_theme(page, theme)
        expect(opt.view(page)).to_be_visible()
        c56.set_combination(page, theme, accent, fond)
        rubrique(page, "Apparence")
        # the focus on the accent in place, by the keyboard, and on a switch
        page.locator("#e56-accent-group .is-on input").focus()
        page.keyboard.press("Shift+Tab")
        page.keyboard.press("Tab")
        got = page.evaluate(MEASURE)
        rubrique(page, "Enregistrement et impression")
        page.locator("#e58-rappel").focus()
        page.keyboard.press("Shift+Tab")
        page.keyboard.press("Tab")
        turned = page.evaluate(MEASURE)
        switch = turned["switch"]
        base = _rgb(got["panel"])
        for what, colour in (("ring of the accent", got["accent"]), ("ring of the background", got["fond"]),
                             ("focus of a swatch", _last_colour(got["focus"])),
                             ("frame of the theme in place", _last_colour(got["theme"])),
                             ("focus of a switch", switch),
                             ("switch turned on", _last_colour(turned["on"]))):
            r = c56.ratio(_rgb(colour), base)
            if r < 3:
                gaps.append(f"{theme}/{accent}/{fond}: {what} {colour} on {got['panel']} {r:.2f}:1")
    assert not gaps, "\n".join(gaps)
