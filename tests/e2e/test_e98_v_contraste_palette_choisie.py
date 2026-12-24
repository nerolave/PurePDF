"""Step 98, recette point 1: the panel of « Rechercher » (Ctrl+K): the grey word at the right of the chosen
command is under 4.5:1 on its wash."""

from __future__ import annotations

from playwright.sync_api import expect

import test_e56_contraste as c56
import test_e56_options_page as opt
import test_e98_contraste_boutons as K


def test_the_chosen_command_of_the_palette(page, ui):
    K._document(page, ui)
    page.keyboard.press("Control+k")
    page.locator("#find-input").fill("texte")
    small = page.locator("#palette-list li[aria-selected=true] small").first
    expect(small).to_be_visible()
    gaps = []
    for theme, accent, fond in c56.COMBINATIONS:
        opt.set_theme(page, theme)
        c56.set_combination(page, theme, accent, fond)
        text, wash, ground = small.evaluate("""(e) => {
            const back = (n) => getComputedStyle(n).backgroundColor, li = e.closest('li');
            // a mixed colour reads « color(srgb 0.78 …) »: written as rgb(), which the helper knows
            const rgb = (c) => { const m = c.match(/^color[(]srgb ([^/)]+)/); return m ?
                'rgb(' + m[1].trim().split(' ').map((v) => Math.round(v * 255)).join(', ') + ')' : c; };
            let n = li.parentElement;
            while (n && back(n) === 'rgba(0, 0, 0, 0)') n = n.parentElement;
            return [rgb(getComputedStyle(e).color), back(li), back(n)]; }""")
        ratio = c56.ratio(c56._rgba(text)[0], c56._over(c56._rgba(wash), c56._rgba(ground)[0]))
        if ratio < 4.5:
            gaps.append(f"{theme}/{accent}/{fond}: {ratio:.2f}:1, {text} on {wash} over {ground}")
    assert not gaps, "\n".join(gaps)
