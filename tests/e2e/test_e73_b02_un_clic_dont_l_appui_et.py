"""B02 (step 73): a reading of the retry that draws the list again between the press and the release
of the mouse must not lose the click."""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences
from test_e73_recents_reessai import WAITING, clocked, date, fill, forward, row, settle, share  # noqa: F401 - fixtures


class Precondition(Exception):
    """A precondition that failed: never the expected failure of the strict xfail."""


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="B02 reported to the hardening, step 73")
def test_b02_a_click_held_through_a_reading_of_the_retry_still_pins(
        clocked, server, share, tmp_path):  # noqa: F811
    try:
        local = tmp_path / "local"
        local.mkdir()
        fill(server, share.folder, "rapport.pdf")
        fill(server, local, "ici.pdf")
        page = clocked(server)
        expect(date(page, "rapport.pdf")).to_have_text(WAITING)
        pin = row(page, "ici.pdf").locator(".rc-pin")
        expect(pin).to_have_attribute("aria-pressed", "false")
        pin.hover()
        page.mouse.down()
        share.up = True
        forward(page, 6)
        expect(date(page, "rapport.pdf")).to_have_text("aujourd'hui")   # the list was drawn under the press
        page.mouse.up()
        settle(page)
    except AssertionError as e:
        raise Precondition(str(e)) from e
    expect(pin).to_have_attribute("aria-pressed", "true", timeout=2000)
