"""Step 55, point 7 (defect B19 of step 47): after the reading every 5 s, closing the palette (Échap)
left the focus on the whole page instead of « Réessayer d'effacer la liste ».

Defect: palette.js kept the element that had the focus and gave it back at the closing only if it
was still in the page. On the home screen, in the state « liste pas encore effacée » (another
program holds ``recents.json``), recents.js reads the list again every LEFT_MS (5 s) and draws the
button ``rc-erase`` anew: the palette open longer than that found its button gone, and the focus
fell to the body.

Expected: the focus comes back to « Réessayer d'effacer la liste », the button drawn anew, as
before the palette opened.

Path exercised: the real one, the list filled by POST /api/recents/open, ``recents.json`` held open
by the test as another program would, « Ne plus garder » refused by the server, and the redraw by
the timer of recents.js itself (nothing called by hand).
"""

from __future__ import annotations

import os

import httpx
import pytest
from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

ROWS = "#rc-home .rc-row"


@pytest.mark.skipif(os.name != "nt", reason="Windows refuses to delete a file another handle holds")
def test_escape_gives_the_focus_back_to_the_button_drawn_anew(make_page, server, tmp_path, _preferences_file):
    folder = tmp_path / "dossier client"
    folder.mkdir()
    for name in ("alpha.pdf", "beta.pdf"):
        (folder / name).write_bytes(b"%PDF-1.4\n")   # only its presence is asked
        got = httpx.post(server.url + "/api/recents/open", json={"path": str(folder / name)},
                         headers=server.headers(), timeout=20)
        assert got.status_code == 200
    page = make_page(server)
    expect(page.locator(ROWS)).to_have_count(2)   # precondition: the list is shown
    store = _preferences_file.parent / "recents.json"

    held = open(store, "rb")   # another program reads the list (an antivirus, a backup)
    try:
        page.once("dialog", lambda d: d.accept())
        page.locator("#rc-forget").click()
        erase = page.locator("#rc-erase")
        expect(erase).to_have_text("Réessayer d'effacer la liste")
        expect(erase).to_be_focused()   # precondition: the focus is on the button

        page.evaluate("window.__e55_old = document.getElementById('rc-erase')")
        page.keyboard.press("Control+k")
        expect(page.locator("#palette-input")).to_be_focused()
        # the reading every LEFT_MS of recents.js draws the button anew while the palette is open
        page.wait_for_function("!window.__e55_old.isConnected && !!document.getElementById('rc-erase')",
                               timeout=15000)
        page.keyboard.press("Escape")
        expect(page.locator("#palette")).to_be_hidden()
        # the event « close » of the dialog runs after the closing itself: give it time to place the focus
        try:
            page.wait_for_function("document.activeElement && document.activeElement.id === 'rc-erase'", timeout=3000)
        except Exception:
            pass
        focused = page.evaluate("document.activeElement ? (document.activeElement.id || document.activeElement.tagName) : 'none'")
        assert focused == "rc-erase", f"after Échap the focus is on {focused}, not on « Réessayer d'effacer la liste »"
    finally:
        held.close()
