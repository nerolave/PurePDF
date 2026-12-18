"""Step 33, B26: a long reading in the background never says that the document does not answer.

The text of a scan is read by the OCR without a gesture (recette 6 bis), in a child process of
the server, the document free meanwhile: a big page can take more than the 5 s after which the
banner of step 31 says « Le document ne répond plus ». The page answers all the while, so the
banner must stay hidden; a call of the human still shows it when it is late (step 31, its own
tests). Here the reading of the page is made 9 s long.
"""

from __future__ import annotations

import time

import pytest
from playwright.sync_api import expect

from fixtures import e05_pdfs
from fixtures import e33_pdfs as F

SLOW_S = 9


def test_a_reading_of_a_scan_longer_than_5_s_shows_no_banner(make_page, server, monkeypatch):
    from app.engine import ocr, selection

    folder = e05_pdfs.tessdata_dir()
    if folder is None:
        pytest.skip("no tessdata folder with fra and eng above tests/")
    monkeypatch.setenv(ocr.ENV, str(folder))
    real = selection._read_apart

    def slow(*args):
        time.sleep(SLOW_S)
        return real(*args)

    monkeypatch.setattr(selection, "_read_apart", slow)
    page = make_page(server)
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="Ouvrir", exact=True).click()
    chooser.value.set_files(files=[{"name": "scan.pdf", "mimeType": "application/pdf", "buffer": F.scan_pdf(1)}])
    expect(page.locator("#doc-name")).to_have_text("scan.pdf")
    note = page.locator("#sel-reading")
    expect(note).to_be_visible(timeout=20000)
    seen = []
    for _ in range(int(SLOW_S - 1)):  # the reading runs: a look every second, past the 5 s
        page.wait_for_timeout(1000)
        seen.append((note.is_visible(), page.locator("#stuck-banner").is_visible()))
    if not any(reading for reading, _ in seen[5:]):
        raise RuntimeError(f"precondition: the reading ended before 6 s, nothing is proved: {seen}")
    shown = [i + 1 for i, (_, banner) in enumerate(seen) if banner]
    assert not shown, f"the banner « Le document ne répond plus » showed at {shown} s of a reading: {seen}"
    # the reading ends with the words of the page
    expect(F.words(page)).not_to_have_count(0, timeout=60000)
