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
thresholds (app/static/app.css, palette of step 56). No case is expected to fail; the accent
« Ambre » of the light theme, the look before step 56, is the only exception, named in AMBRE_CLAIR.
"""

from __future__ import annotations

import math
import re

import pytest

import test_e56_options_page as opt

# Ambre en clair : valeurs d'avant l'étape 56, contraste du contour connu et accepté par le pilote le
# 2026-11-30. The accent and its wash of the light theme before step 56 stay below 3:1 against the
# backgrounds; each pair is pinned at its measured ratio (rounded down to the thousandth), so that it
# never gets worse. Every other pair of Ambre in light (--accent-ink, the text on the accent) keeps
# its normal threshold.
AMBRE_CLAIR = {
    'papier': {
        '--accent (focus, line) on --bg': 1.558,
        '--accent (focus, line) on --chrome': 1.849,
        '--accent (focus, line) on --chrome-2': 1.997,
        '--accent (focus, line) on --chrome-3': 1.647,
        '--accent (focus, line) on --float': 1.997,
        '--accent (focus, line) on --rail': 1.692,
        '--accent on --accent-soft over --bg': 1.752,
        '--accent on --accent-soft over --chrome': 1.752,
        '--accent on --accent-soft over --chrome-2': 1.752,
        '--accent on --accent-soft over --float': 1.752,
        '--accent on --accent-soft over --rail': 1.752,
    },
    'gris-neutre': {
        '--accent (focus, line) on --bg': 1.686,
        '--accent (focus, line) on --chrome': 1.879,
        '--accent (focus, line) on --chrome-2': 1.997,
        '--accent (focus, line) on --chrome-3': 1.731,
        '--accent (focus, line) on --float': 1.997,
        '--accent (focus, line) on --rail': 1.780,
        '--accent on --accent-soft over --bg': 1.752,
        '--accent on --accent-soft over --chrome': 1.752,
        '--accent on --accent-soft over --chrome-2': 1.752,
        '--accent on --accent-soft over --float': 1.752,
        '--accent on --accent-soft over --rail': 1.752,
    },
    'blanc-pur': {
        '--accent (focus, line) on --bg': 1.783,
        '--accent (focus, line) on --chrome': 1.997,
        '--accent (focus, line) on --chrome-2': 1.863,
        '--accent (focus, line) on --chrome-3': 1.718,
        '--accent (focus, line) on --float': 1.997,
        '--accent (focus, line) on --rail': 1.879,
        '--accent on --accent-soft over --bg': 1.752,
        '--accent on --accent-soft over --chrome': 1.752,
        '--accent on --accent-soft over --chrome-2': 1.752,
        '--accent on --accent-soft over --float': 1.752,
        '--accent on --accent-soft over --rail': 1.752,
    },
    'brume-bleutee': {
        '--accent (focus, line) on --bg': 1.634,
        '--accent (focus, line) on --chrome': 1.843,
        '--accent (focus, line) on --chrome-2': 1.997,
        '--accent (focus, line) on --chrome-3': 1.681,
        '--accent (focus, line) on --float': 1.997,
        '--accent (focus, line) on --rail': 1.744,
        '--accent on --accent-soft over --bg': 1.752,
        '--accent on --accent-soft over --chrome': 1.752,
        '--accent on --accent-soft over --chrome-2': 1.752,
        '--accent on --accent-soft over --float': 1.752,
        '--accent on --accent-soft over --rail': 1.752,
    },
    'lin': {
        '--accent (focus, line) on --bg': 1.589,
        '--accent (focus, line) on --chrome': 1.850,
        '--accent (focus, line) on --chrome-2': 1.963,
        '--accent (focus, line) on --chrome-3': 1.650,
        '--accent (focus, line) on --float': 1.963,
        '--accent (focus, line) on --rail': 1.725,
        '--accent on --accent-soft over --bg': 1.752,
        '--accent on --accent-soft over --chrome': 1.752,
        '--accent on --accent-soft over --chrome-2': 1.752,
        '--accent on --accent-soft over --float': 1.752,
        '--accent on --accent-soft over --rail': 1.752,
    },
}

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


def gaps_of(c, where, known=None):
    """Every pair below its threshold, for the colours `c` read on the page; `known` maps a pair to the
    lower bound it keeps instead (AMBRE_CLAIR)."""
    gaps = []
    solid = {n: _rgba(c[n])[0] for n in NAMES if n != "--accent-soft"}   # the soft: translucent in the dark theme
    for n in NAMES:
        if n != "--accent-soft":
            assert _rgba(c[n])[1] == 1.0, f"{where}: {n} is translucent ({c[n]})"
    soft = _rgba(c["--accent-soft"])

    def need(fg, bg, minimum, what):
        minimum = (known or {}).get(what, minimum)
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
    known = AMBRE_CLAIR[fond] if (theme, accent) == ("clair", "ambre") else None
    gaps = gaps_of(c, f"{theme}/{accent}/{fond}", known)
    assert not gaps, "\n".join(gaps)


def test_the_exception_of_ambre_in_light_is_only_its_outline():
    """Only the accent against a background or its wash is excepted, never the text."""
    for pairs in AMBRE_CLAIR.values():
        for what, bound in pairs.items():
            assert what.startswith("--accent (focus, line) on ") or what.startswith("--accent on --accent-soft"), what
            assert 1.5 < bound < 3, (what, bound)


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
