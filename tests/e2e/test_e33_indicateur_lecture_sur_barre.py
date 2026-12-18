"""Step 33, defect of the ergonomics pass (recette 6 bis and Z1): in a window of 1280 x 800,
the side panel open as at the start, the note « Lecture du texte de la page N… » shown while a
scan is read covers the left end of the zoom pill (« Page 1 / 3 »).

The note is capped at `calc(50% - 175px)` of the page area (app.css), a width taken before
« Réinitialiser le zoom » widened the pill; the pill, centred, now starts further left.

Expected: 6 bis asks for a discreet note, and Z1 a pill that nothing gets in the way of; the
box of the note and the box of the pill do not meet.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e05_pdfs
from fixtures import e33_pdfs as F


def test_the_reading_note_leaves_the_zoom_pill_free(make_page, server, monkeypatch):
    from app.engine import ocr

    folder = e05_pdfs.tessdata_dir()
    if folder is None:
        pytest.skip("no tessdata folder with fra and eng above tests/")
    monkeypatch.setenv(ocr.ENV, str(folder))
    page = make_page(server)
    page.set_viewport_size({"width": 1280, "height": 800})
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="Ouvrir", exact=True).click()
    chooser.value.set_files(files=[{"name": "scan.pdf", "mimeType": "application/pdf", "buffer": F.scan_pdf(3)}])
    expect(page.locator("#doc-name")).to_have_text("scan.pdf")
    note = page.locator("#sel-reading")
    expect(note).to_be_visible(timeout=20000)
    expect(note).to_contain_text("Lecture du texte de la page")
    a = note.bounding_box()
    b = page.locator("#zoom-pill").bounding_box()
    apart = (a["x"] + a["width"] <= b["x"] or b["x"] + b["width"] <= a["x"]
             or a["y"] + a["height"] <= b["y"] or b["y"] + b["height"] <= a["y"])
    assert apart, f"the note {a} lies over the zoom pill {b}"
