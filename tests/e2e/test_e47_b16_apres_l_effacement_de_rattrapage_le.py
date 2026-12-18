"""Step 47, the B10 fix on the home screen: once « Ne plus garder les fichiers récents » could not
erase the list (another program holds ``recents.json``), the keyboard focus is on « Réessayer
d'effacer la liste », and the message asks to close that program, then to try again. When the
other program lets the file go, the reading the home screen makes by itself (every 5 s, or the
focus of the window) erases the list and draws the home screen again; the focus then falls back on
« Garder les fichiers récents » (the fallback ``.rc-open, #rc-keep, #rc-erase`` of focusBack in
app/static/recents.js). The Enter the user presses to try again, as the message asked, takes the
marker away with no question: the list is kept again, the home screen hides itself (an empty list
shows nothing), and the next file opened is written to ``recents.json``.

Expected (recette 47, point 9: the button stops the writing of the list; only « Garder les fichiers
récents », chosen by the user, brings the writing back): a key meant for « Réessayer » never
chooses « Garder les fichiers récents » in its place; after it the list is still not kept and no
path is written.
"""

from __future__ import annotations

import os

import httpx
import pytest
from playwright.sync_api import expect
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

ROWS = "#rc-home .rc-row"
OFF = "Les fichiers récents ne sont pas gardés."


@pytest.mark.skipif(os.name != "nt", reason="Windows refuses to delete a file another handle holds")
def test_an_enter_meant_for_retry_never_keeps_the_list_again(make_page, server, tmp_path, _preferences_file):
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
    marker = _preferences_file.parent / "recents.off"

    held = open(store, "rb")   # another program reads the list (an antivirus, a backup)
    try:
        page.once("dialog", lambda d: d.accept())
        page.locator("#rc-forget").click()
        expect(page.locator("#rc-home .rc-off")).to_contain_text("pas encore effacée")
        # precondition: the keyboard is on « Réessayer d'effacer la liste », the list not kept
        expect(page.locator("#rc-erase")).to_be_focused()
        assert marker.exists() and store.exists()
    finally:
        held.close()   # the user closes the other program, as the message asks

    # the home screen reads the list again by itself and erases it (the fix of B10)
    expect(page.locator("#rc-home .rc-off")).to_have_text(OFF, timeout=8000)
    assert not store.exists() and marker.exists()   # precondition: erased, still not kept
    focused = page.evaluate("document.activeElement ? (document.activeElement.id || document.activeElement.tagName)"
                            " + ' « ' + document.activeElement.textContent.trim() + ' »' : 'none'")

    page.keyboard.press("Enter")   # « fermez-le, puis réessayez »: the user tries again
    page.evaluate("Editor.recents.refresh()")   # every call of the list asked before it has answered
    third = folder / "gamma.pdf"
    third.write_bytes(b"%PDF-1.4\n")
    httpx.post(server.url + "/api/recents/open", json={"path": str(third)}, headers=server.headers(), timeout=20)
    kept = httpx.get(server.url + "/api/recents", headers=server.headers(), timeout=20).json()["kept"]
    written = store.exists() and b"gamma.pdf" in store.read_bytes()
    assert kept is False and marker.exists() and not written, (
        f"the Enter pressed after the list was erased went to {focused}: the list is kept again "
        f"(kept={kept}, marker present={marker.exists()}) and the next file opened is written to "
        f"recents.json ({written})")
