"""Step 56, recette 56 point 7: the contrast of the 72 combinations (8 accents by 4 dark backgrounds,
8 accents by 5 light backgrounds), on the values the page applies.

For each theme, accent and background, set on <html> as options.js does, the colours are read from
Chromium (a probe coloured by each variable, and the real elements that wear them) and the ratios of
WCAG 2 are computed. Thresholds of the pilot (2026-11-30): text on the accent (--accent-on on
--accent, and on --accent-strong, the hover of the main button) holds 3:1; text in the colour of the
accent (--accent-ink) and the current text (--text, --muted) hold 4.5:1 on every background of the
interface (--bg, --chrome, --chrome-2, --chrome-3, --rail, --float); the focus ring and the line of the
tool in use (--accent) hold 3:1 against them. The wash of a chosen item (--accent-soft, translucent in
the dark theme, solid in the light one) is laid over each background it sits on before the reckoning
(never over --chrome-3, the hover grey it replaces).

The values are those of the recette, except the ones the pilot had adjusted on 2026-11-30 for these
thresholds (app/static/app.css, palette of step 56). No case is expected to fail. The accent « Ambre »
of the light theme was an exception until 2026-12-22, its outline between 1.6 and 2:1: the user asked
for the threshold there too, and the accent went from #f2a93b to #b47200.
"""

from __future__ import annotations

import math
import re

import pytest

import test_e56_options_page as opt

COMBINATIONS = ([("sombre", a, f) for a, _ in opt.ACCENTS for f, _ in opt.FONDS]
                + [("clair", a, f) for a, _ in opt.ACCENTS for f, _ in opt.FONDS_CLAIR])

BACKGROUNDS = ["--bg", "--chrome", "--chrome-2", "--chrome-3", "--rail", "--float"]
NAMES = BACKGROUNDS + ["--accent", "--accent-strong", "--accent-on", "--accent-soft", "--accent-ink", "--text",
                       "--muted"]


def _rgba(css):
    parts = [float(v) for v in re.findall(r"[0-9.]+", css)]
    return tuple(parts[:3]), (parts[3] if len(parts) > 3 else 1.0)


def _over(top, base):
    (rgb, alpha) = top
    return tuple(round(c * alpha + b * (1 - alpha)) for c, b in zip(rgb, base))


def _luminance(rgb):
    def chan(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (chan(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ratio(a, b):
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def gaps_of(c, where):
    """Every pair below its threshold, for the colours `c` read on the page."""
    gaps = []
    solid = {n: _rgba(c[n])[0] for n in NAMES if n != "--accent-soft"}   # the soft: translucent in the dark theme
    for n in NAMES:
        if n != "--accent-soft":
            assert _rgba(c[n])[1] == 1.0, f"{where}: {n} is translucent ({c[n]})"
    soft = _rgba(c["--accent-soft"])

    def need(fg, bg, minimum, what):
        r = ratio(fg, bg)
        if r < minimum - 1e-9:
            gaps.append(f"{where}: {what} {math.floor(r * 1000) / 1000:.3f}:1 < {minimum}")

    need(solid["--accent-on"], solid["--accent"], 3, "--accent-on on --accent")
    need(solid["--accent-on"], solid["--accent-strong"], 3, "--accent-on on --accent-strong")
    for bg in BACKGROUNDS:
        base = solid[bg]
        for text in ("--accent-ink", "--text", "--muted"):
            need(solid[text], base, 4.5, f"{text} on {bg}")
        need(solid["--accent"], base, 3, f"--accent (focus, line) on {bg}")
        if bg != "--chrome-3":
            washed = _over(soft, base)
            need(solid["--accent-ink"], washed, 4.5, f"--accent-ink on --accent-soft over {bg}")
            need(solid["--text"], washed, 4.5, f"--text on --accent-soft over {bg}")
            need(solid["--accent"], washed, 3, f"--accent on --accent-soft over {bg}")
    return gaps


def test_the_reckoning_itself():
    # white on black is 21:1, and a wash of nothing leaves the background
    assert round(ratio((255, 255, 255), (0, 0, 0)), 1) == 21.0
    assert _over(((255, 0, 0), 0.0), (10, 20, 30)) == (10, 20, 30)
    # the amber of before on graphite, as the value set by step 09 (#ffc76f on #1c1d21)
    assert ratio((255, 199, 111), (28, 29, 33)) > 10


def test_72_distinct_combinations(page):
    assert len(COMBINATIONS) == 72 and len(set(COMBINATIONS)) == 72
    seen = set()
    for theme, accent, fond in COMBINATIONS:
        opt.set_theme(page, theme)
        set_combination(page, theme, accent, fond)
        c = opt.colours(page, ["--accent", "--bg"])
        seen.add((theme, c["--accent"], c["--bg"]))
    assert len(seen) == 72, f"{len(seen)} distinct triples of theme, accent and background, 72 expected"


def set_combination(page, theme, accent, fond):
    key = "fond" if theme == "sombre" else "fondClair"
    page.evaluate("([a, k, f]) => { document.documentElement.dataset.accent = a;"
                  " document.documentElement.dataset[k] = f; }", [accent, key, fond])


@pytest.mark.parametrize("theme, accent, fond", COMBINATIONS)
def test_the_combination_holds_its_contrast_on_the_applied_values(page, theme, accent, fond):
    opt.set_theme(page, theme)
    opt.look_read(page)
    set_combination(page, theme, accent, fond)
    c = opt.colours(page, NAMES)
    gaps = gaps_of(c, f"{theme}/{accent}/{fond}")
    assert not gaps, "\n".join(gaps)


@pytest.mark.parametrize("theme, fond", [("sombre", "ardoise"), ("clair", "lin")])
def test_the_real_elements_wear_the_variables_that_were_measured(page, theme, fond):
    """The probe above reads the variables; here the elements of the page that draw them."""
    opt.set_theme(page, theme)
    opt.look_read(page)
    set_combination(page, theme, "framboise", fond)
    c = opt.colours(page, NAMES)
    # the focus ring of a control
    button = page.locator("#btn-options")
    button.focus()
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Tab")
    outline = button.evaluate("(b) => getComputedStyle(b).outlineColor")
    assert outline == c["--accent"], (outline, c["--accent"])
    # the tool in use of the rail: the wash, the ink, and its line
    task = page.locator("#rail button[data-task]").first
    task.click()
    got = task.evaluate("""(b) => ({wash: getComputedStyle(b).backgroundColor, ink: getComputedStyle(b).color,
                                    line: getComputedStyle(b, '::after').backgroundColor})""")
    assert got == {"wash": c["--accent-soft"], "ink": c["--accent-ink"], "line": c["--accent"]}, (got, c)
    # the rail and the panel on the background chosen
    assert page.locator("#rail").evaluate("(r) => getComputedStyle(r).backgroundColor") == c["--rail"]
    assert page.evaluate("getComputedStyle(document.body).backgroundColor") == c["--bg"]
