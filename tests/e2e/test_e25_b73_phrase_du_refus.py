"""Step 25, B73: the tool « Texte » wrote a Hebrew or Arabic text backwards, without refusal.

« Texte », police Arial Regular, « مرحبا », Valider: the word was laid on the page left to
right, unshaped, read backwards.

Expected: the refusal of « Corriger le texte » (B29): the page says in French that the
right-to-left scripts are not supported, the block stays open with its text, and
nothing is written (no revision).
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e03_texte import BLOCK, FORMAT, _open, _start_text


def test_a_right_to_left_text_is_refused_in_french(page, ui):
    _open(page, ui)
    before = page.evaluate("Editor.state.doc.revision")
    area = _start_text(page, ui=ui)
    area.fill("مرحبا")
    page.get_by_label("Police").select_option(label="Arial Regular")
    page.locator(FORMAT).get_by_role("button", name="Valider", exact=True).click()
    message = page.locator(".message.error").last
    expect(message).to_contain_text("Les écritures de droite à gauche (hébreu, arabe) ne sont pas "
                                    "prises en charge\u00a0: retirez ces lettres.")
    expect(page.locator(BLOCK)).to_be_visible()
    expect(area).to_have_js_property("value", "مرحبا")
    assert page.evaluate("Editor.state.doc.revision") == before
