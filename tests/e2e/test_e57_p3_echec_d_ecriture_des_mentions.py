"""Step 57, point 3 (defect B10 of step 48): a failure to write mentions.json was announced as a
mention too long.

Defect: mentions.js send() showed « une ligne de 200 caractères au plus, sans caractère
invisible » for any refusal other than ``mentions_too_many`` and ``preferences_busy``, the
refusal ``mentions_write_failed`` (the file cannot be written) included.

Expected: a short mention refused because mentions.json cannot be written says that the file of
the mentions could not be written, never that the mention is too long.

Path exercised: the real one, the folder of the preferences of the test replaced by a file, so
that the server itself refuses the write (``mentions_write_failed``).
"""

from __future__ import annotations

import shutil
import time

from playwright.sync_api import expect

from fixtures import e03_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences


def _a_file_in_place_of(folder):
    """The server may hold a file of the folder open for an instant (recent files, a lock): tried again
    for five seconds (same helper as tests/e2e/test_e48_signature_gardee.py)."""
    deadline = time.monotonic() + 5
    while True:
        shutil.rmtree(folder, ignore_errors=True)
        try:
            folder.write_bytes(b"a file where the folder of the preferences should be")
            return
        except OSError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.1)


def test_a_store_that_cannot_be_written_says_so(page, ui, _preferences_file):
    ui.open_bytes(page, "mentions.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "mentions.pdf", 3)
    ui.open_task(page, "Ajouter")
    page.locator("#side").get_by_role("button", name="Mes mentions", exact=True).click()
    drawer = page.locator("#panel-slot")
    _a_file_in_place_of(_preferences_file.parent)

    drawer.get_by_label("Nouvelle mention").fill("Lu et approuvé")
    drawer.get_by_role("button", name="Ajouter", exact=True).click()
    error = page.locator(".message.error").last
    expect(error).to_contain_text("n'a pas pu être écrit")
    expect(error).to_contain_text("mentions.json")
    expect(error).not_to_contain_text("200 caractères")
