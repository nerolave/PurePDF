"""Step 49, recette point 8, found by the ergonomics pass of turn 2.

Defect: in the palette (Ctrl+K), a query made of digits only never proposes a recent file,
even when the name of a recent file starts with them: with « 2024.pdf » and « 12 mars.pdf » in
the recent files, typing « 2024 » or « 12 » shows only « Aller à la page 2024 » (greyed with no
document, « aucun document ouvert ») or « Aller à la page 12 », and no « Ouvrir 2024.pdf ». Typing
« 12 m » or « mars » does propose « Ouvrir 12 mars.pdf ». palette.js, render: the recent files are
read only when the query is not a number (`if (q && !/^\\d+$/.test(q))`).

Expected (point 8): « Un nombre seul propose Aller à la page N ; un nom de fichier récent propose
de l'ouvrir quand la liste des récents existe ». A file named by a number (a year, an invoice
number) is a name of a recent file like any other. Any fix that proposes « Ouvrir 2024.pdf »
for « 2024 », beside « Aller à la page 2024 » or not, holds this test.

The recent files come from the real list of step 47 (app/routes/recents.py), filled the way the
application fills it (POST /api/recents/open) with files of the folder of the test, in the folder of
preferences of the test, never the real one. It was a fake route before step 47 existed; the real
route, found first, hid it once step 47 was merged.
"""

from __future__ import annotations

import httpx
import pytest
from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

OPTIONS = "#palette-list [role=option]"


@pytest.fixture
def recents_server(server, tmp_path):
    folder = tmp_path / "dossier"
    folder.mkdir()
    for name in ("2024.pdf", "12 mars.pdf"):   # the list leaves out a file it cannot find
        (folder / name).write_bytes(b"%PDF-1.4\n")
        got = httpx.post(server.url + "/api/recents/open", json={"path": str(folder / name)},
                         headers=server.headers(), timeout=20)
        assert got.status_code == 200, got.text
    return server


def _names(page, query):
    page.keyboard.press("Control+k")
    expect(page.get_by_role("dialog", name="Palette de commandes")).to_be_visible()
    page.locator("#palette-input").fill(query)
    return page.locator(OPTIONS)


def test_a_recent_file_named_by_digits_is_proposed_for_its_digits(recents_server, make_page):
    page = make_page(recents_server)

    # precondition, read apart: the recent files are there, and a query with letters finds them
    rows = _names(page, "mars")
    expect(rows.filter(has_text="Ouvrir 12 mars.pdf")).to_have_count(1)
    page.keyboard.press("Escape")
    rows = _names(page, "2024.p")
    expect(rows.filter(has_text="Ouvrir 2024.pdf")).to_have_count(1)
    page.keyboard.press("Escape")

    rows = _names(page, "2024")
    page.wait_for_timeout(500)   # the recent files are asked at each opening
    shown = rows.all_text_contents()
    assert any(s.startswith("Ouvrir 2024.pdf") for s in shown), (
        f"« 2024 » does not propose the recent file 2024.pdf: {shown}")
