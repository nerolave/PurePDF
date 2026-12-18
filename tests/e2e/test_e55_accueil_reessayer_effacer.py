"""Step 55, point 6 (B17 of step 47), the home screen: « Réessayer d'effacer la liste » sends one
call at a time. A double click and six presses of Entrée while the first call runs send no more
call: nothing piles up behind the lock, and the reading asked after them is not held.

The other program that holds ``recents.json`` open is the test itself, as in
tests/e2e/test_e47_b10_ne_plus_garder_la_liste_tenue_le_dit.py; ``ERASE_WAIT`` of the server (in
the process of the test) is lengthened to two seconds, so that every gesture falls during the
first call (substitution, declared: the patience of the server only).
"""

from __future__ import annotations

import os
import time

import httpx
import pytest
from playwright.sync_api import expect
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

from app.routes import recents

ROWS = "#rc-home .rc-row"


@pytest.mark.skipif(os.name != "nt", reason="Windows refuses to delete a file another handle holds")
def test_retrying_the_erasure_sends_one_call_at_a_time(make_page, server, tmp_path, _preferences_file,
                                                        monkeypatch):
    folder = tmp_path / "dossier client"
    folder.mkdir()
    (folder / "alpha.pdf").write_bytes(b"%PDF-1.4\n")
    got = httpx.post(server.url + "/api/recents/open", json={"path": str(folder / "alpha.pdf")},
                     headers=server.headers(), timeout=20)
    assert got.status_code == 200
    page = make_page(server)
    expect(page.locator(ROWS)).to_have_count(1)
    store = _preferences_file.parent / "recents.json"

    held = open(store, "rb")   # another program reads the list
    try:
        page.once("dialog", lambda d: d.accept())
        page.locator("#rc-forget").click()
        erase = page.locator("#rc-erase")
        expect(erase).to_be_visible()   # precondition: « pas encore effacée »
        monkeypatch.setattr(recents, "ERASE_WAIT", 2.0)
        sent = []
        page.on("request", lambda r: sent.append(r.url) if r.method == "POST" and r.url.endswith("/api/recents/keep") else None)
        erase.dblclick()
        erase.focus()
        for _ in range(6):
            page.keyboard.press("Enter")
        started = time.monotonic()
        page.evaluate("Editor.recents.refresh()")   # waits for every call asked before it
        took = time.monotonic() - started
    finally:
        held.close()
    assert len(sent) == 1, f"{len(sent)} calls of « Réessayer d'effacer la liste » were sent"
    assert took < 4, f"the reading asked after the gestures waited {took:.1f} s"
