"""Step 55, point 7 of the recipe (close to B19 of step 47, distinct): after the palette closes on the
home screen, the focus goes back to the button that had it, even if the list was read again meanwhile.

Defect: palette.js finds a control drawn anew only by its id. The buttons of a row of the recent
files (« Ouvrir … », « Épingler », « Retirer ») carry no id: when the home screen reads the list again
while the palette is open (here the reading that recents.js asks when the window gets the focus back,
as after Alt+Tab), the row is drawn anew, and Échap leaves the focus on the body of the page.

Expected: the focus comes back to « Ouvrir beta.pdf », the button of the same row drawn anew.

Path exercised: the list filled by POST /api/recents/open, the focus put on the row by the page, the
palette opened by Ctrl+K and closed by Échap. Substituted: the return of the window to the front is
the event ``focus`` of ``window`` dispatched by the test (headless Chromium never sends it), which
runs the real handler of recents.js and its real reading of the list.
"""

from __future__ import annotations

import httpx
from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

ROWS = "#rc-home .rc-row"


def test_escape_gives_the_focus_back_to_a_row_drawn_anew(make_page, server, tmp_path):
    folder = tmp_path / "dossier client"
    folder.mkdir()
    for name in ("alpha.pdf", "beta.pdf"):
        (folder / name).write_bytes(b"%PDF-1.4\n")   # only its presence is asked
        got = httpx.post(server.url + "/api/recents/open", json={"path": str(folder / name)},
                         headers=server.headers(), timeout=20)
        assert got.status_code == 200
    page = make_page(server)
    expect(page.locator(ROWS)).to_have_count(2)   # precondition: the list is shown

    target = page.locator(ROWS + '[data-path$="beta.pdf"] [data-part="open"]')
    target.focus()
    expect(target).to_be_focused()   # precondition: the focus is on « Ouvrir beta.pdf »

    page.evaluate("window.__e55_old = document.querySelector('#rc-home .rc-row[data-path$=\"beta.pdf\"] .rc-open')")
    page.keyboard.press("Control+k")
    expect(page.locator("#palette-input")).to_be_focused()
    page.evaluate("window.dispatchEvent(new Event('focus'))")   # the window comes back to the front
    # precondition: the reading of recents.js drew the row anew while the palette is open
    page.wait_for_function("!window.__e55_old.isConnected && "
                           "!!document.querySelector('#rc-home .rc-row[data-path$=\"beta.pdf\"] .rc-open')",
                           timeout=10000)
    page.keyboard.press("Escape")
    expect(page.locator("#palette")).to_be_hidden()
    try:
        page.wait_for_function("document.activeElement && document.activeElement.classList.contains('rc-open')",
                               timeout=3000)
    except Exception:
        pass
    focused = page.evaluate("""() => {
        const a = document.activeElement;
        if (!a) return 'none';
        const row = a.closest('.rc-row');
        return row ? row.dataset.path.split(/[\\\\/]/).pop() + ':' + (a.dataset.part || a.tagName) : a.tagName;
    }""")
    assert focused == "beta.pdf:open", f"after Échap the focus is on {focused}, not on « Ouvrir beta.pdf »"
