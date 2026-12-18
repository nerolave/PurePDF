"""Step 47, defect B01: « Désépingler un fichier après vingt ouvertures l'efface de la liste au lieu de le rendre aux récents ».

Recipe point 3: « Une ligne s'épingle et se désépingle ; les épinglés restent en tête, hors de la
borne des vingt. » The button of a pinned row says « Ne plus épingler : le fichier retourne parmi
les récents ». Observed: when twenty other files were opened since the pin, a click on « Épinglé »
does not bring the file back among the recents, it takes it off the list and off recents.json,
without a question; the user loses the entry he had pinned. Expected: after the unpin the file is
still in the list (among the recents), the bound of twenty applied to the others if need be.
"""

from __future__ import annotations

import json

import httpx
from playwright.sync_api import expect

from fixtures import e01_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

ROWS = "#rc-home .rc-row"


def call(server, route, body):
    reply = httpx.post(server.url + "/api/recents" + route, json=body, timeout=20, headers=server.headers())
    assert reply.status_code == 200, reply.text
    return reply.json()


def test_unpinning_after_twenty_openings_keeps_the_file_in_the_list(page, server, tmp_path, _preferences_file):
    folder = tmp_path / "dossier"
    folder.mkdir()
    made = []
    for i in range(21):
        target = folder / f"doc {i:02d}.pdf"
        target.write_bytes(e01_pdfs.simple_pdf())
        made.append(target)
    kept = made[0]
    call(server, "/open", {"path": str(kept)})
    call(server, "/pin", {"path": str(kept), "pinned": True})
    for path in made[1:]:  # twenty other files opened since the pin
        call(server, "/open", {"path": str(path)})
    page.evaluate("Editor.recents.refresh()")

    # precondition: the file is pinned, at the top, and twenty recents are listed under it
    expect(page.get_by_role("list", name="Épinglés").locator(".rc-name")).to_have_text([kept.name])
    expect(page.get_by_role("list", name="Récents").locator(".rc-row")).to_have_count(20)
    pin = page.get_by_role("button", name="Épingler " + kept.name)
    expect(pin).to_have_attribute("aria-pressed", "true")

    pin.click()  # « Ne plus épingler : le fichier retourne parmi les récents »
    expect(page.locator("#rc-title-pinned")).to_have_count(0)  # the click was taken

    names = page.locator(ROWS + " .rc-name").all_text_contents()
    stored = [e["path"] for e in json.loads((_preferences_file.parent / "recents.json").read_text("utf-8"))["recents"]]
    assert kept.name in names, f"unpinned file gone from the list on screen: {names}"
    assert str(kept) in stored, "unpinned file gone from recents.json"
    # back at its date (the oldest), the bound of twenty true: the oldest of the others left, said
    assert names[-1] == kept.name and len(names) == 20 and "doc 01.pdf" not in names, names
    expect(page.locator("#messages .message, #toast-slot .toast", has_text="doc 01.pdf")).to_have_count(1)
