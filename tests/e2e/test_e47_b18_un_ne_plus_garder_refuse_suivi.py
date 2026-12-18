"""Step 47, close to B16 but distinct: « Ne plus garder les fichiers récents » is refused (another
program holds ``recents.json`` for the whole ERASE_WAIT, answer 503 ``recents_not_erased``); the
page then says « n'a pas pu être effacée ... fermez-le, puis réessayez » and reads the list again
(call() of app/static/recents.js). When the other program lets the file go just before that
reading, the reading erases the list (the catch-up of B10), the home screen draws « Les fichiers
récents ne sont pas gardés. », and the end of stopKeeping() puts the focus on
``document.getElementById("rc-keep") || document.getElementById("rc-erase")``: on « Garder les
fichiers récents », not on « Réessayer ». The Enter the message asks for (« réessayez ») then takes
the marker away with no question, and the next file opened is written to ``recents.json``.

What distinguishes it from B16: the redraw is the reading the refusal itself asks, not the reading
every 5 s nor the focus of the window, and the focus comes from the end of stopKeeping(), not from
the fallback of focusBack (which the fix of B16 made quiet).

Expected (recette 47, point 9: only « Garder les fichiers récents », chosen by the user, brings the
writing back): after a refusal, a key meant to retry never chooses « Garder » in its place; after it
the list is still not kept and no path is written.
"""

from __future__ import annotations

import os
from urllib.parse import urlparse

import httpx
import pytest
from playwright.sync_api import expect
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

ROWS = "#rc-home .rc-row"
NOT_ERASED = "n'a pas pu être effacée"


@pytest.mark.skipif(os.name != "nt", reason="Windows refuses to delete a file another handle holds")
def test_an_enter_after_a_refused_no_longer_keeping_never_keeps_the_list_again(
        make_page, server, tmp_path, _preferences_file):
    folder = tmp_path / "dossier client"
    folder.mkdir()
    for name in ("alpha.pdf", "beta.pdf"):
        (folder / name).write_bytes(b"%PDF-1.4\n")   # only its presence is asked
        got = httpx.post(server.url + "/api/recents/open", json={"path": str(folder / name)},
                         headers=server.headers(), timeout=20)
        assert got.status_code == 200
    page = make_page(server)
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    expect(page.locator(ROWS)).to_have_count(2)   # precondition: the list is shown
    store = _preferences_file.parent / "recents.json"
    marker = _preferences_file.parent / "recents.off"

    held = {"file": open(store, "rb")}   # another program reads the list (an antivirus, a backup)
    seen = {"refused": 0, "released_before_reading": False}

    def on_response(response):
        if urlparse(response.url).path == "/api/recents/keep" and response.status == 503:
            seen["refused"] += 1

    def reading(route):
        # the other program lets the file go just before the reading the refusal asks
        if route.request.method == "GET" and seen["refused"] and held["file"] is not None:
            held["file"].close()
            held["file"] = None
            seen["released_before_reading"] = True
        route.continue_()

    def is_reading(url):
        return urlparse(url).path == "/api/recents"

    page.on("response", on_response)
    page.route(is_reading, reading)
    try:
        page.once("dialog", lambda d: d.accept())
        page.locator("#rc-forget").click()
        # precondition: the gesture was refused and the page said so, asking to try again
        expect(page.locator("#messages")).to_contain_text(NOT_ERASED)
        expect(page.locator("#rc-home .rc-off")).to_have_text("Les fichiers récents ne sont pas gardés.")
        assert seen["refused"] == 1 and seen["released_before_reading"]
        assert marker.exists() and not store.exists()   # precondition: erased, still not kept
    finally:
        if held["file"] is not None:
            held["file"].close()
    page.unroute(is_reading, reading)
    page.wait_for_timeout(300)   # the end of stopKeeping() runs after the reading
    focused = page.evaluate("document.activeElement ? (document.activeElement.id || document.activeElement.tagName)"
                            " + ' « ' + document.activeElement.textContent.trim() + ' »' : 'none'")

    page.keyboard.press("Enter")   # « fermez-le, puis réessayez »: the user tries again
    page.evaluate("Editor.recents.refresh()")   # every call of the list asked before it has answered
    third = folder / "gamma.pdf"
    third.write_bytes(b"%PDF-1.4\n")
    httpx.post(server.url + "/api/recents/open", json={"path": str(third)}, headers=server.headers(), timeout=20)
    kept = httpx.get(server.url + "/api/recents", headers=server.headers(), timeout=20).json()["kept"]
    written = store.exists() and b"gamma.pdf" in store.read_bytes()
    assert not errors, errors
    assert kept is False and marker.exists() and not written, (
        f"after the refusal, the Enter the message asks for went to {focused}: the list is kept again "
        f"(kept={kept}, marker present={marker.exists()}) and the next file opened is written to "
        f"recents.json ({written})")
