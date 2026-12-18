"""Step 57, point 7 (defect B03 of step 51): « Supprimer la zone » cannot be read in the dark theme.

Defect: a mark chosen shows the button « Supprimer la zone » over the page (caviarder.js,
.cav-delete). The button had no background of its own: in the theme « sombre » its text,
almost white, stood on the white page of the PDF (contrast near 1.16 to 1).

Expected: in the light and in the dark theme, the text of the button stands out from what is
behind it, at least 3 to 1.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e51_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences
from test_e51_bouton_supprimer_zone_theme_sombre import contrast_of_capture
from test_e51_zone_a_masquer import draw_over, open_doc, start_tool, wait_marks, word_rect


def _theme(page, name: str) -> None:
    page.evaluate(f"document.documentElement.dataset.theme = '{name}'")
    expect(page.locator("html")).to_have_attribute("data-theme", name)


def test_the_delete_button_of_a_mark_reads_in_both_themes(page, ui):
    open_doc(page, ui, "texte.pdf", e51_pdfs.text_page())
    start_tool(page)
    draw_over(page, 0, word_rect(0, e51_pdfs.SECRET))
    wait_marks(page, 1)
    page.keyboard.press("Escape")
    expect(page.locator("#tool-pill")).to_be_hidden()
    page.locator(".cav-mark").click()
    button = page.get_by_role("button", name="Supprimer la zone")
    expect(button).to_be_visible()

    seen = {}
    for name in ("clair", "sombre"):
        _theme(page, name)
        seen[name] = round(contrast_of_capture(button.screenshot()), 2)
    assert seen["clair"] >= 3, seen  # precondition, read apart: the light theme reads
    assert seen["sombre"] >= 3, f"« Supprimer la zone »: contrast by theme {seen}"
