"""Defect B07 (step 21, net of turn 1): the colours of the orange and blue frames were written in a
rule of their own at the end of app.css (`.app{--doc-case-frame:#e8590c; --doc-text-frame:#1f5fd6}`),
after the rules of the task « Protection », so that the kept test of step 13
(test_e13_protection_page.py::test_style_from_the_theme_variables_in_both_themes) read a colour
written in the rules of a task.

Expected: --doc-case-frame and --doc-text-frame are variables of the theme, defined in the block of
variables of each theme (clair and sombre) before the rules of the tasks, with values readable on
the page in each theme; the rules `.e21-*` write no colour, they only read the variables.
"""

from __future__ import annotations

import re
from pathlib import Path

import test_e19_texte_reeditable as T

STATIC = Path(__file__).resolve().parents[2] / "app" / "static"
NAMES = ("--doc-case-frame", "--doc-text-frame")
COLOUR = re.compile(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(")


def _css():
    return (STATIC / "app.css").read_text(encoding="utf-8")


def _theme_block(css, theme):
    found = re.search(r"\.app\[data-theme=" + theme + r"\]\{([^}]*)\}", css)
    assert found, "no block of variables for the theme " + theme
    return found


def test_the_frame_colours_are_variables_of_each_theme_and_no_e21_rule_writes_a_colour():
    css = _css()
    tasks = css.index("/* task « Protection »")
    missing = []
    for theme in ("clair", "sombre"):
        block = _theme_block(css, theme)
        assert block.start() < tasks, "the block of the theme " + theme + " comes after the rules of a task"
        missing += [theme + " " + n for n in NAMES if not re.search(re.escape(n) + r"\s*:", block.group(1))]
    assert not missing, "frame colours not defined in the block of variables of their theme: " + str(missing)
    # every definition of the two variables lives in a block of a theme
    outside = [m.start() for n in NAMES for m in re.finditer(re.escape(n) + r"\s*:", css)
               if not any(b.start() <= m.start() < b.end() for b in
                          (_theme_block(css, "clair"), _theme_block(css, "sombre")))]
    assert not outside, "a frame colour defined outside the blocks of the themes, at " + str(outside)
    rules = [r for r in re.findall(r"([^{}]*\.e21-[^{}]*)\{([^}]*)\}", css)]
    assert rules, "no rule .e21-* found in app.css"
    written = [sel.strip() for sel, body in rules if COLOUR.search(body)]
    assert not written, "a colour written in the rules .e21-*: " + str(written)


def _luminance(rgb):
    def channel(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a, b):
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


READ = """() => { const probe = document.createElement('i'); document.body.append(probe);
  const css = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const rgb = (v) => { probe.style.color = ''; probe.style.color = v;
    return getComputedStyle(probe).color.match(/\\d+/g).slice(0, 3).map(Number); };
  const out = {case: rgb(css('--doc-case-frame')), text: rgb(css('--doc-text-frame')), page: rgb(css('--page')),
               defined: [css('--doc-case-frame'), css('--doc-text-frame')]};
  probe.remove(); return out; }"""


def test_the_frame_colours_are_readable_on_the_page_in_both_themes(page, ui):
    T._open(page, ui)
    seen = {}
    for theme in ("clair", "sombre"):
        if page.evaluate("document.documentElement.dataset.theme") != theme:
            page.locator("#btn-theme").click()
            page.wait_for_function("(t) => document.documentElement.dataset.theme === t", arg=theme)
        got = page.evaluate(READ)
        assert all(got["defined"]), (theme, got)
        seen[theme] = got
        # each frame stands out of the white page, and the two frames from each other
        assert _contrast(got["case"], got["page"]) >= 3, (theme, got)
        assert _contrast(got["text"], got["page"]) >= 3, (theme, got)
        assert sum(abs(a - b) for a, b in zip(got["case"], got["text"])) > 150, (theme, got)
    assert seen["clair"]["page"] == seen["sombre"]["page"], seen
