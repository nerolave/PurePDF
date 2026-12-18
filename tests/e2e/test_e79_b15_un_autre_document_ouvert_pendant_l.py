"""Step 79, defect found by the review of B05: another document opened while the kept signature was being
updated, just before its write, received the signature of the first one.

Expected: nothing is written in the other document, whether the signature was being applied by the next one
or by its own « Valider ».
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e03_pdfs
from test_e79_b05_une_signature_datee_posee_mais_pas import BLOCK, _draw, _held, _lay, _start, _waiting, _window

SLOW = """([part, ms]) => { const real = window.fetch; window.fetch = async (url, init) => {
  if (String(url).includes(part)) await new Promise((r) => setTimeout(r, ms)); return real(url, init); }; }"""


@pytest.mark.parametrize("how", ["next_signature", "valider"])
def test_nothing_is_written_in_the_document_opened_meanwhile(page, ui, tmp_path, how):
    _start(page, ui)
    _lay(page, ui, "Moi", False)
    page.evaluate(SLOW, ["/signature-gardee/taille", 2500])
    if how == "valider":
        page.locator(BLOCK).get_by_role("button", name="Valider").click()
    else:
        page.locator("#sg-sign-and-date").click()
    page.wait_for_timeout(300)
    ui.open_bytes(page, "autre.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "autre.pdf", 3)
    page.wait_for_timeout(3000)
    expect(page.locator(BLOCK)).to_have_count(0)
    assert _held(page, tmp_path) == ([], 0)
