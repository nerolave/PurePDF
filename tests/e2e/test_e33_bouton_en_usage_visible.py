"""Step 33, defect of the ergonomics pass (recette, point 1): the button « Sélectionner » is
marked in use by its attribute aria-pressed only; on the screen it looks the same whether the
tool is active or another tool (« Texte ») is in use.

The rule `.tb` of app.css (background none, box-shadow none, colour of the text) wins over
`:where(button)[aria-pressed=true]`, so the pressed button is drawn as a plain command.

Expected: point 1 asks for a button marked in use while the tool is active; a sighted user
sees that mark. The test compares the computed style of the button (background, box-shadow,
colour, weight, colour of its icon) when the tool is active and when « Texte » is in use, the
mouse away from the button, in both themes: some of it must differ.

Fixed on 2026-11-27 (human, proposal B of the mock-up): amber text and icon, a light amber wash and
an amber line under the button, for « Sélectionner » as for « Corriger ».
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e33_pdfs as F

STYLE = """() => { const b = document.getElementById('btn-select');
  const s = getComputedStyle(b); const i = getComputedStyle(b.querySelector('svg'));
  return [s.backgroundColor, s.boxShadow, s.color, s.fontWeight, s.outlineStyle, i.color]; }"""


@pytest.mark.parametrize("theme", ["clair", "sombre"])
def test_the_pressed_button_looks_pressed(page, server, ui, theme):
    F.open_pdf(page, server, F.fonts_pdf(), "polices.pdf", 1)
    button = page.locator("#btn-select")
    if page.evaluate("document.documentElement.dataset.theme") != theme:
        page.locator("#btn-theme").click()
    expect(page.locator("html")).to_have_attribute("data-theme", theme)
    page.mouse.move(600, 600)
    expect(button).to_have_attribute("aria-pressed", "true")
    on = page.evaluate(STYLE)
    ui.command(page, "Texte").click()
    page.mouse.move(600, 600)
    expect(button).to_have_attribute("aria-pressed", "false")
    off = page.evaluate(STYLE)
    assert on != off, f"the button looks the same in use and not in use: {on}"


LINE = """(id) => { const b = document.getElementById(id); const a = getComputedStyle(b, '::after');
  const bar = b.closest('.top').getBoundingClientRect(); const r = b.getBoundingClientRect();
  return { content: a.content, colour: a.backgroundColor, height: parseFloat(a.height),
           below: bar.bottom - r.bottom, bottom: parseFloat(a.bottom) }; }"""
ACCENT = """() => { const p = document.createElement('i'); p.style.background = 'var(--accent)';
  document.body.append(p); const c = getComputedStyle(p).backgroundColor; p.remove(); return c; }"""


def _has_line(page, button_id):
    line = page.evaluate(LINE, button_id)
    assert line["content"] not in ("none", "normal"), f"no line under #{button_id}: {line}"
    assert line["colour"] == page.evaluate(ACCENT), f"the line is not of the accent colour: {line}"
    assert line["height"] >= 2, line
    # the line sits on the bottom edge of the bar, not inside the button
    assert abs(line["bottom"] + line["below"]) <= 1, line


def _has_no_line(page, button_id):
    line = page.evaluate(LINE, button_id)
    assert line["content"] in ("none", "normal"), f"a line stays under #{button_id}: {line}"


def test_the_tool_in_use_has_an_amber_line_under_its_button(page, server, ui):
    F.open_pdf(page, server, F.fonts_pdf(), "polices.pdf", 1)
    page.mouse.move(600, 600)
    expect(page.locator("#btn-select")).to_have_attribute("aria-pressed", "true")
    _has_line(page, "btn-select")
    _has_no_line(page, "btn-correct")
    page.locator("#btn-correct").click()
    page.mouse.move(600, 600)
    expect(page.locator("#btn-select")).to_have_attribute("aria-pressed", "false")
    expect(page.locator("#btn-correct")).to_have_attribute("aria-pressed", "true")
    _has_no_line(page, "btn-select")
    _has_line(page, "btn-correct")
