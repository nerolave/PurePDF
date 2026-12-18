"""Step 57, point 25 (defect B05 of step 49): Ctrl+plus, Ctrl+minus and Ctrl+0 did not zoom the
page while the caret was in the search bar.

Defect: Ctrl+F, a word typed, then Ctrl+plus: the zoom stayed at 100 % (the bar followed the rule
of every field of the editor, keepsHistoryKeys of core.js, which leaves these keys to the field).

Expected: in the bar, Ctrl+plus, Ctrl+minus and Ctrl+0 zoom the page as their buttons do; the
caret stays in the bar and the text typed is kept.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e49_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

INPUT = "#find-input"


def _zoom_becomes(page, test: str) -> None:
    page.wait_for_function(f"() => {{ const z = Editor.state.zoom; return {test}; }}")


def test_zoom_keys_zoom_the_page_from_the_search_bar(page, ui):
    ui.open_bytes(page, "recherche.pdf", e49_pdfs.mixed())
    ui.wait_open(page, "recherche.pdf", 5)
    page.locator("#viewer").focus()
    page.keyboard.press("Control+f")
    field = page.locator(INPUT)
    expect(field).to_be_focused()
    field.fill("texte")
    assert page.evaluate("Editor.state.zoom") == 1  # precondition, read apart

    page.keyboard.press("Control+Equal")
    _zoom_becomes(page, "z > 1.01")
    page.keyboard.press("Control+Minus")
    _zoom_becomes(page, "Math.abs(z - 1) < 1e-6")
    page.keyboard.press("Control+Minus")
    _zoom_becomes(page, "z < 0.99")
    page.keyboard.press("Control+Digit0")
    _zoom_becomes(page, "Math.abs(z - 1) < 1e-6")

    expect(field).to_be_focused()
    expect(field).to_have_value("texte")
