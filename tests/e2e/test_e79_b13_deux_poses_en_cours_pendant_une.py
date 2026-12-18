"""Step 79, defect found by the review of B05: two signatures laid during one slow write, and one was lost.

« Moi » waits on the page, its write is slow: « Signer et dater », then a signature drawn in the window. Both
waited for the same write, and the block of the first took the place of the other, or the window closed by
itself on the drawing. Expected: one after the other, in the order of the gestures, none lost; the window
stays open until its signature is laid.
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e79_b05_une_signature_datee_posee_mais_pas import BLOCK, _draw, _held, _lay, _start, _waiting, _window

SLOW = """([part, ms]) => { const real = window.fetch; window.fetch = async (url, init) => {
  if (String(url).includes(part)) await new Promise((r) => setTimeout(r, ms)); return real(url, init); }; }"""


def _slow_write_then_signed_and_dated(page, ui):
    _start(page, ui)
    _lay(page, ui, "Moi", False)
    page.evaluate(SLOW, ["/signature-drawing", 2000])
    page.locator("#sg-sign-and-date").click()
    return _window(page, ui)


def test_a_signature_drawn_meanwhile_waits_for_its_turn(page, ui, tmp_path):
    dialog = _slow_write_then_signed_and_dated(page, ui)
    _draw(page, dialog)
    expect(dialog).to_have_count(0, timeout=15000)
    expect(page.locator(BLOCK).get_by_label("Date à poser")).to_have_count(0)  # the drawing waits now
    expect(page.locator(BLOCK)).to_have_count(1)
    assert _held(page, tmp_path) == ([10, 10], 1)  # « Moi », then « Moi » with the date


def test_the_window_stays_open_on_a_signature_being_drawn(page, ui, tmp_path):
    dialog = _slow_write_then_signed_and_dated(page, ui)
    expect(page.locator(BLOCK).get_by_label("Date à poser")).to_have_count(1, timeout=15000)
    expect(dialog).to_be_visible()
    assert _held(page, tmp_path) == ([10], 0)


def test_signer_et_dater_again_while_it_waits_lays_one(page, ui, tmp_path):
    _start(page, ui)
    _lay(page, ui, "Moi", False)
    page.evaluate(SLOW, ["/signature-drawing", 2000])
    page.locator("#sg-sign-and-date").click()
    page.wait_for_timeout(900)
    page.locator("#sg-sign-and-date").click()
    _waiting(page, 10, True)
    page.wait_for_timeout(2500)
    assert _held(page, tmp_path) == ([10], 0)
