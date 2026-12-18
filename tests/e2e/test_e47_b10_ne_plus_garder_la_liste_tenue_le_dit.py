"""Step 47, B10, the home screen: « Ne plus garder les fichiers récents » while another program
holds ``recents.json`` open (an antivirus, a backup) says that the list could not be erased, never
says « Les fichiers récents ne sont pas gardés » while the file stays on the disk, and names no
path; once the other program lets the file go, the next reading erases it and the home screen says
the list is not kept.

The other program is the test itself: it opens ``recents.json`` for reading (Python asks Windows
for no sharing of the deletion, as such programs do), while the server runs in its process.
The engine side is held by tests/test_e47_b10_ne_plus_garder_les_fichiers_recents.py.
"""

from __future__ import annotations

import os

import httpx
import pytest
from playwright.sync_api import expect
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

ROWS = "#rc-home .rc-row"
SAID = "La liste des fichiers récents n'a pas pu être effacée"
OFF = "Les fichiers récents ne sont pas gardés."


@pytest.mark.skipif(os.name != "nt", reason="Windows refuses to delete a file another handle holds")
def test_no_longer_keeping_a_list_another_program_holds_says_so_then_erases_it(make_page, server, tmp_path,
                                                                                _preferences_file):
    folder = tmp_path / "dossier client"
    folder.mkdir()
    for name in ("alpha.pdf", "beta.pdf"):
        (folder / name).write_bytes(b"%PDF-1.4\n")   # only its presence is asked
        got = httpx.post(server.url + "/api/recents/open", json={"path": str(folder / name)},
                         headers=server.headers(), timeout=20)
        assert got.status_code == 200
    page = make_page(server)
    expect(page.locator(ROWS)).to_have_count(2)  # precondition: the list is shown
    store = _preferences_file.parent / "recents.json"
    assert b"dossier client" in store.read_bytes()   # precondition: the file names the paths

    held = open(store, "rb")   # another program reads the list
    try:
        page.once("dialog", lambda d: d.accept())
        page.locator("#rc-forget").click()
        said = page.locator(".message.error").filter(has_text=SAID)
        expect(said).to_have_count(1)
        text = said.inner_text()
        assert "dossier client" not in text and "alpha" not in text and "beta" not in text, text
        foot = page.locator("#rc-home .rc-off")
        expect(foot).to_contain_text("pas encore effacée")
        expect(page.locator("#rc-home")).not_to_contain_text(OFF)
        expect(page.locator(ROWS)).to_have_count(0)
        assert store.exists()
    finally:
        held.close()   # the other program lets the file go

    page.evaluate("Editor.recents.refresh()")
    expect(page.locator("#rc-home .rc-off")).to_have_text(OFF)
    left = [p.name for p in _preferences_file.parent.iterdir() if p.is_file() and b"dossier client" in p.read_bytes()]
    assert left == [], f"files of the folder of the preferences still hold paths: {left}"
