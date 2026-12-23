"""Step 55, point 9 (defect B07 of step 49): the palette showed « Aller à la page 1e+21 » for a
very large number.

Defect: palette.js wrote the page by ``Number(q)``, which JavaScript gives in scientific notation
from 10^21 on: 999999999999999999999 typed in the palette of a document of 5 pages proposed
« Aller à la page 1e+21 ».

Expected: « Aller à la page N » only for a whole number written in digits, the number typed as it
is (no scientific notation), greyed with the count of pages of the document.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e49_pdfs as F
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

OPTIONS = "#palette-list [role=option]"


def test_a_very_large_number_is_shown_in_digits(page, ui):
    ui.open_bytes(page, "palette.pdf", F.mixed())
    ui.wait_open(page, "palette.pdf", 5)
    page.keyboard.press("Control+k")
    expect(page.locator("#find-input")).to_be_focused()
    page.locator("#find-input").fill("999999999999999999999")
    first = page.locator(OPTIONS).first
    expect(first).to_contain_text("Aller à la page")
    assert first.evaluate("li => li.querySelector('span').textContent") == "Aller à la page 999999999999999999999"
    expect(first).to_have_attribute("aria-disabled", "true")
    expect(first.locator("small")).to_have_text("le document a 5 pages")
    for text in ("1e3", "2.5", "-3", "0x10"):
        page.locator("#find-input").fill(text)
        names = page.locator(OPTIONS).all_text_contents()
        assert not any(n.startswith("Aller à la page") for n in names), (text, names)
