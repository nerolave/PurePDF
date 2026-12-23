"""Step 79, defect found by the review of B05: « Signer et dater » pressed while a signature aimed at a field
(« Signer ici ») waited for a slow write was laid in that field too, over the first one. The same without any
slowness: « Signer ici », Échap, then « Signer et dater ».

Expected: the field aimed at belongs to the window opened on it, never to a later gesture.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from test_e79_b05_une_signature_datee_posee_mais_pas import BLOCK, _held, _lay, _start

SLOW = """([part, ms]) => { const real = window.fetch; window.fetch = async (url, init) => {
  if (String(url).includes(part)) await new Promise((r) => setTimeout(r, ms)); return real(url, init); }; }"""
IN_FIELD = """() => { const block = document.querySelector('.e03-image:has(img[alt="Signature à poser"])'); if (!block) return null;
  const b = block.getBoundingClientRect(), f = document.querySelector('#form-layer .e08f-sig').getBoundingClientRect();
  return b.left >= f.left - 3 && b.right <= f.right + 3 && b.top >= f.top - 3 && b.bottom <= f.bottom + 3; }"""


def _form() -> bytes:
    with pymupdf.open() as doc:
        page = doc.new_page()
        widget = pymupdf.Widget()
        widget.field_type, widget.field_name = pymupdf.PDF_WIDGET_TYPE_SIGNATURE, "sig"
        widget.rect = pymupdf.Rect(50, 100, 250, 150)
        page.add_widget(widget)
        return doc.tobytes()


def _sign_here(page):
    page.locator("#form-layer").get_by_role("button", name="Signer : sig").press("Enter")
    dialog = page.get_by_role("dialog", name="Signature")
    expect(dialog).to_be_visible()
    return dialog


def _use_pro(dialog):
    dialog.get_by_role("radio", name="Pro").click()
    dialog.get_by_role("button", name="Poser la signature seule").click()


def test_dated_while_signer_ici_waits_stays_out_of_its_field(page, ui, tmp_path):
    _start(page, ui, _form(), "f.pdf", 1)
    _lay(page, ui, "Moi", False)
    page.evaluate(SLOW, ["/signature-drawing", 2000])
    _use_pro(_sign_here(page))
    page.wait_for_timeout(300)
    page.locator("#sg-sign-and-date").click()
    expect(page.get_by_alt_text("Date à poser")).to_have_count(1, timeout=15000)
    assert page.evaluate(IN_FIELD) is False
    assert _held(page, tmp_path) == ([10, 20], 0)


def test_dated_after_signer_ici_given_up_stays_out_of_its_field(page, ui):
    _start(page, ui, _form(), "f.pdf", 1)
    _sign_here(page)
    page.keyboard.press("Escape")
    ui.open_task(page, "Ajouter")
    page.locator("#sg-sign-and-date").click()
    expect(page.locator(BLOCK)).to_have_count(2)
    assert page.evaluate(IN_FIELD) is False


def test_signer_ici_still_fills_its_field(page, ui):
    _start(page, ui, _form(), "f.pdf", 1)
    _lay(page, ui, "Moi", False)
    _use_pro(_sign_here(page))
    page.wait_for_function(IN_FIELD)
