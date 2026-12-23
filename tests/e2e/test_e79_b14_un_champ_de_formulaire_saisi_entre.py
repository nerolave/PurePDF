"""Step 79, defect found by the review of B05: a field of the form typed between two signatures closed the
block of the first one, which was neither on screen nor in the document, without a word.

Expected: the value of a field moves no page, the block stays; the next signature laid applies it.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from test_e79_b05_une_signature_datee_posee_mais_pas import BLOCK, _draw, _held, _lay, _start, _waiting, _window


def _form() -> bytes:
    with pymupdf.open() as doc:
        page = doc.new_page()
        for kind, name, rect in ((pymupdf.PDF_WIDGET_TYPE_TEXT, "nom", (50, 50, 250, 75)),
                                 (pymupdf.PDF_WIDGET_TYPE_SIGNATURE, "sig", (50, 100, 250, 150))):
            widget = pymupdf.Widget()
            widget.field_type, widget.field_name, widget.rect = kind, name, pymupdf.Rect(rect)
            page.add_widget(widget)
        return doc.tobytes()


def _typed(page, ui):
    _start(page, ui, _form(), "f.pdf", 1)
    _lay(page, ui, "Moi", False)
    page.locator("#form-layer input[type=text]").first.focus()
    page.keyboard.type("Jean")


def test_the_block_stays_when_the_field_is_left(page, ui, tmp_path):
    _typed(page, ui)
    page.keyboard.press("Tab")
    page.wait_for_function("Editor.state.doc.can_undo")
    page.wait_for_timeout(300)
    _waiting(page, 10, False)
    page.locator(BLOCK).get_by_role("button", name="Valider").click()
    expect(page.locator(BLOCK)).to_have_count(0)
    assert _held(page, tmp_path)[0] == [10]


@pytest.mark.parametrize("how", ["signer_et_dater", "signer_ici"])
def test_the_next_signature_applies_the_first(page, ui, tmp_path, how):
    _typed(page, ui)
    if how == "signer_et_dater":
        page.locator("#sg-sign-and-date").click()
        _waiting(page, 10, True)
    else:
        page.locator("#form-layer").get_by_role("button", name="Signer : sig").press("Enter")
        dialog = page.get_by_role("dialog", name="Signature")
        dialog.get_by_role("radio", name="Pro").click()
        dialog.get_by_role("button", name="Poser la signature seule").click()
        _waiting(page, 20, False)
    page.wait_for_timeout(500)
    expect(page.locator(BLOCK)).to_have_count(2 if how == "signer_et_dater" else 1)
    assert _held(page, tmp_path)[0] == [10]
    assert page.evaluate("Editor.api('/api/overlay/fields')")["fields"][0]["value"] == "Jean"
