"""Step 47 with step 49: the command palette (Ctrl+K) proposes a file of the real list of the recent
files, GET /api/recents of app/routes/recents.py, and opens it.

Point 8 of step 49 was proved against a stand-in route, written before the list existed; this test
holds the same gesture against the real route, the list filled the way the application fills it
(POST /api/recents/open, what opening a file records).
"""

from __future__ import annotations

import httpx
from playwright.sync_api import expect

from fixtures import e49_pdfs as F
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

FIELD = "#palette-input"
OPTIONS = "#palette-list [role=option]"


def test_the_palette_proposes_and_opens_a_file_of_the_real_list(make_page, server, tmp_path):
    folder = tmp_path / "essai"
    folder.mkdir()
    target = folder / "rapport_trimestriel.pdf"
    target.write_bytes(F.mixed())
    got = httpx.post(server.url + "/api/recents/open", json={"path": str(target)}, headers=server.headers(),
                     timeout=20)
    assert got.status_code == 200, got.text
    listed = httpx.get(server.url + "/api/recents", headers=server.headers(), timeout=20).json()["recents"]
    assert [e["path"] for e in listed] == [str(target)]   # precondition: the real list holds the file
    page = make_page(server)
    page.locator("#viewer").focus()
    with page.expect_response(lambda r: r.url.endswith("/api/recents")):
        page.keyboard.press("Control+k")
    expect(page.get_by_role("dialog", name="Palette de commandes")).to_be_visible()
    page.locator(FIELD).fill("trimes")
    option = page.locator(OPTIONS).filter(has_text="rapport_trimestriel.pdf")
    expect(option).to_have_count(1)
    expect(option).to_contain_text("essai")
    page.keyboard.press("Enter")
    expect(page.locator("#doc-name")).to_have_text("rapport_trimestriel.pdf")
