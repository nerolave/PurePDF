"""B01 (step 73): « Rouvrir les onglets de la dernière session » is offered once per launch, also
while the retry of a late share runs: its click takes it off the home screen, though the reading it
asks brings the very same list (such a reading of the retry draws nothing)."""

from __future__ import annotations

from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences
from test_e73_recents_reessai import WAITING, call, clocked, date, fill, forward, settle, share  # noqa: F401 - fixtures


def test_b01_the_button_of_the_last_session_leaves_at_its_click_during_the_retry(
        clocked, server, share):  # noqa: F811
    fill(server, share.folder, "rapport.pdf")
    call(server, "/session", {"paths": [str(share.folder / "rapport.pdf")]})
    page = clocked(server)
    button = page.locator("#rc-session")
    expect(button).to_be_visible()
    button.click()
    settle(page)
    expect(page.locator(".message.warning")).to_have_count(1)     # the click was taken, its reading over
    expect(date(page, "rapport.pdf")).to_have_text(WAITING)       # the retry still runs
    expect(button).to_have_count(0, timeout=2000)
    forward(page, 6)
    expect(date(page, "rapport.pdf")).to_have_text(WAITING)
    expect(button).to_have_count(0)                               # no reading of the retry brings it back
