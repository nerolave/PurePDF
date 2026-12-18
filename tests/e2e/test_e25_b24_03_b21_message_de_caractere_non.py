"""Step 25, B24 (03/B21): the refusal of a character the font cannot write advised Arial
even when Arial was the font chosen.

« Texte », police Arial Regular, « Bonjour 中 », Valider: « La police « Arial Regular »
n'a pas ces caractères : 中. Retirez-les, ou choisissez une police de Windows comme
Arial. » The refusal and the block kept open are right; the advice is wrong.

Expected: an advice that fits the chosen font: a font of Windows is not told to choose
Arial; Helvetica, Times and Courier (the fonts of the PDF standard) still are
(test_e03_texte).
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e03_texte import BLOCK, FORMAT, _open, _start_text


def test_windows_font_is_not_advised_to_choose_arial(page, ui):
    _open(page, ui)
    area = _start_text(page, ui=ui)
    area.fill("Bonjour 中")
    page.get_by_label("Police").select_option(label="Arial Regular")
    page.locator(FORMAT).get_by_role("button", name="Valider", exact=True).click()
    message = page.locator(".message.error").last
    expect(message).to_contain_text("« Arial Regular » n'a pas ces caractères\u00a0: 中")
    expect(message).not_to_contain_text("Arial.")
    expect(message).not_to_contain_text("comme Arial")
    expect(message).to_contain_text("une autre police")
    expect(page.locator(BLOCK)).to_be_visible()
