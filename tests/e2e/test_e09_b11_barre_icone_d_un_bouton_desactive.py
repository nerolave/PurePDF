"""Step 09, style pass of lot A: the icon of a disabled button of the bar is paler than in the
mock-up.

Mock-up (src/B.html): ``.tb .ic{color:var(--muted)}`` and ``.tb.icon:not(:disabled) .ic{color:
var(--text)}``, with no rule for the icon of a disabled button: the icon of "Rétablir", disabled
in every capture B-*.png, is drawn in --muted (rgb(93, 98, 109) in the light theme).
The application adds ``.tb:disabled .ic{color:var(--line-strong)}`` (app.css): the icons of
"Annuler" and "Rétablir", disabled when a document has just been opened, are drawn in
rgb(189, 184, 172), close to the background of the bar.

Expected: in both themes, the icon of the disabled button "Rétablir" has the colour of the
icon of the disabled button "Rétablir" of the mock-up.
"""

from __future__ import annotations

import test_e09_captures_aide as aide

_ICON = """(selector) => {
  const button = document.querySelector(selector);
  if (!button || !button.disabled) return null;
  return getComputedStyle(button.querySelector('svg')).color;
}"""


def test_disabled_icon_of_the_bar_has_the_colour_of_the_mockup(page, ui, browser):
    page.set_viewport_size({"width": 1440, "height": 900})
    ui.open_bytes(page, "dossier-inscription-2026.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier-inscription-2026.pdf", 6)
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    refused = aide.guard_mockup(context)
    mock = context.new_page()
    gaps = []
    try:
        for theme in ("clair", "sombre"):
            if page.evaluate("document.documentElement.dataset.theme") != theme:
                page.locator("#btn-theme").click()
            page.wait_for_function("(t) => document.documentElement.dataset.theme === t", arg=theme)
            got = page.evaluate(_ICON, "#btn-redo")
            assert got is not None, "precondition: Rétablir is disabled on a document just opened"
            aide.open_mockup(mock, "principal", theme)
            want = mock.evaluate(_ICON, '.tb.icon[aria-label="Rétablir"]')
            assert want is not None, "mock-up without its disabled button Rétablir"
            if got != want:
                gaps.append(f"theme {theme}: icon of the disabled Rétablir {got} in the application, "
                            f"{want} in the mock-up")
    finally:
        context.close()
    assert not refused, f"the mock-up made requests: {refused}"
    assert not gaps, f"{len(gaps)} differences with the mock-up:\n" + "\n".join(gaps)
