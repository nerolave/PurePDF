"""Step 27 from the page, in the two themes: the case of « Texte » and its painter (recette 27, points 2
and 9).

In « clair » and « sombre »: the painter of the panel of a case is drawn against its background,
loaded or not; the letters of the case keep the colour of the document whatever the theme; the field
shows the cursor of the loaded painter while it is loaded, the text cursor once released.
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e24_pinceau_page import _contrast
from test_e27_pinceau_texte import AREA, arm, bar, brush, click_char, lay, open_doc


def test_the_case_and_its_painter_in_both_themes(page, ui):
    open_doc(page, ui)
    arm(page, ui)
    case = lay(page, 0.2, 0.2, "Clair sombre")
    for _ in range(6):
        page.keyboard.press("Shift+ArrowLeft")
    bar(page).get_by_role("button", name="Gras", exact=True).click()
    field = case.get_by_role("textbox", name=AREA)
    b = brush(page)
    for theme in ("clair", "sombre"):
        if page.evaluate("document.documentElement.dataset.theme") != theme:
            page.locator("#btn-theme").click()
            page.wait_for_function("(t) => document.documentElement.dataset.theme === t", arg=theme)
        colours = field.evaluate("(e) => [...e.querySelectorAll('.e07-span')].map((s) => getComputedStyle(s).color)")
        assert colours == ["rgb(0, 0, 0)", "rgb(0, 0, 0)"], (theme, colours)
        click_char(page, field, "Clair", 1)
        for pressed in (False, True):
            if (b.get_attribute("aria-pressed") == "true") != pressed:
                b.click()
            expect(b).to_have_attribute("aria-pressed", "true" if pressed else "false")
            stroke = b.locator("svg").evaluate("e => getComputedStyle(e).stroke")
            back = b.evaluate("e => { const c = getComputedStyle(e).backgroundColor;"
                              " return c === 'rgba(0, 0, 0, 0)' ? getComputedStyle(e.parentNode).backgroundColor : c; }")
            assert _contrast(stroke, back) >= 3, (theme, pressed, stroke, back)
            cursor = field.evaluate("(e) => getComputedStyle(e).cursor")
            assert cursor.startswith("url(") == pressed, (theme, pressed, cursor[:60])
        page.keyboard.press("Escape")
        expect(b).to_have_attribute("aria-pressed", "false")
