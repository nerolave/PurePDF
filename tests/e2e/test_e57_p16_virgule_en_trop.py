"""Step 57, point 16 (defect B15 of step 53): a comma too many in a range (« 1,3, » or « 1,,3 »)
was refused by « «  » n'est pas lisible », a message that quotes an empty item instead of naming
the comma.

Expected: the range is accepted, or refused by a message that names the comma. Chosen here: the
refusal stays (the one reading of a range is the engine's), its message names the comma too many.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e02_pdfs as f
from fixtures import e53_pdfs as g
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401


@pytest.mark.parametrize("text", ["1,3,", "1,,3", ",1,3"])
def test_a_comma_too_many_is_named_by_the_refusal(page, text):
    f.open_doc(page, g.long_pdf(3), name="trois.pdf")
    page.locator("#viewer").click()
    page.keyboard.press("Control+p")
    dialog = page.locator("#print-scope-dialog")
    expect(dialog).to_be_visible()
    dialog.get_by_label("Plage de pages").fill(text)
    with page.expect_response(lambda r: r.url.endswith("/api/pages/range")):
        dialog.get_by_role("button", name="Imprimer", exact=True).click()
    error = dialog.locator(".error")
    expect(error).to_be_visible()
    message = error.text_content()
    assert "virgule" in message and "«  »" not in message, message
    expect(dialog.get_by_label("Plage de pages")).to_be_focused()
