"""Step 25, B49 (07/B25): invisible marks pasted (U+202A, U+202C, U+00AD, U+200E, U+000B,
U+2028) entered the zone, then « Valider » refused without saying which.

A number copied from Teams or a web page carries such marks; pasted, it was refused by
richtext_control_char. pastePlain made the line ends and the tab plain already.

Expected: the rule of B46 for the paste: the marks are left out, a line separator
(U+000B, U+2028, U+2029) becomes a line break, the number is written; and when an
invisible character the page does not leave out remains (typed, not pasted), the refusal
names it.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e07_pdfs
from test_e25_b46_07_b19_un_paragraphe_du_pdf import open_zone, read_back

PASTED = "\u202a06\u00ad12\u200e34\u202c\u000b56\u202878"

PASTE = """(text) => {
  const dt = new DataTransfer();
  dt.setData('text/plain', text);
  document.querySelector('.e07-zone').dispatchEvent(
    new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true }));
}"""


def _report(page, ui):
    return open_zone(page, ui, e07_pdfs.CASES["rapport"]["build"](), name="rapport.pdf")


def test_pasted_marks_are_left_out_and_the_number_written(page, ui):
    zone = _report(page, ui)
    zone.click()
    page.keyboard.press("Control+End")
    page.keyboard.type(" ")
    page.evaluate(PASTE, PASTED)
    held = page.evaluate("() => document.querySelector('.e07-zone').textContent")
    left = [f"U+{ord(c):04X}" for c in held if c in PASTED and not c.isalnum()]
    assert not left, f"marks pasted into the zone: {left}"
    page.get_by_role("button", name="Valider", exact=True).click()
    expect(page.locator(".message.success").last).to_have_text("Paragraphe modifié.")
    assert page.locator(".message.error").all_inner_texts() == []
    text = read_back(page)
    assert "061234" in text and "56" in text and "78" in text, text[-200:]


def test_invisible_character_left_is_named_by_the_refusal(page, ui):
    zone = _report(page, ui)
    zone.click()
    page.keyboard.press("Control+End")
    # a character of private use typed (an input method may give one): not pasted
    page.evaluate("() => document.execCommand('insertText', false, ' a' + String.fromCharCode(0xe000) + 'b')")
    page.get_by_role("button", name="Valider", exact=True).click()
    expect(page.locator(".message.error").last).to_contain_text("U+E000")
    expect(page.locator(".e07-zone")).to_be_visible()
