"""Step 73, point 5: a file gone from a folder that answers is never tried again by itself.

Outside the negative control (test_e73_recents_reessai.py): the code before the step holds it too.
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences
from test_e73_recents_reessai import clocked, date, fill, forward, reads  # noqa: F401 - clocked is a fixture


def test_point_5_a_missing_file_alone_starts_no_retry(clocked, server, tmp_path):  # noqa: F811
    folder = tmp_path / "local"
    folder.mkdir()
    fill(server, folder, "ici.pdf", "parti.pdf")
    (folder / "parti.pdf").unlink()
    page = clocked(server)
    expect(date(page, "parti.pdf")).to_have_text("introuvable")
    page.wait_for_load_state("networkidle")
    asked = reads(page)
    forward(page, 35)
    assert reads(page) == asked
    expect(date(page, "parti.pdf")).to_have_text("introuvable")
