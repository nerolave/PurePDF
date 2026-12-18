"""Defect B40 of step 25 (06/B12): the refusal of a scan word misses a text layer in
render mode 7 (clip) and a text drawn under the image that covers it.

``ocr.scan_word`` counted as hidden only the spans of ``get_texttrace`` in mode 3 or of
opacity 0: a mode 7 text has no trace at all, and a text drawn before the image is in
mode 0, opacity 1. ``/api/textedit/replace`` then wrote the new word over the image and
left the old one in its pixels.

Expected: a word whose letters have no ink of their own over an image (mode 3, opacity
0, mode 7, or covered by an image drawn after it) is a scan word, refused by
``/api/textedit/replace`` with ``textedit_scan_word``, on a page turned or not. Visible
text drawn over an image keeps its own ink and stays with step 04.
"""

from __future__ import annotations

import httpx
import pymupdf
import pytest

from app.engine import document, ocr, structure
from fixtures import e25_m1_pdfs


def _point():
    with document.locked() as doc:
        rect = next(pymupdf.Rect(w[:4]) for w in doc[0].get_text("words") if w[4] == "Facture")
    centre = (rect.tl + rect.br) / 2
    return [[centre.x, centre.y]]


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
@pytest.mark.parametrize("mode,under", [(7, False), (0, True), (3, False)],
                         ids=["clip_mode_7", "covered_by_the_image", "invisible_mode_3"])
def test_a_text_without_ink_over_an_image_is_a_scan_word(make_server, mode, under, rotation):
    document.open_bytes(e25_m1_pdfs.image_text_pdf(mode, under, rotation), name="scan.pdf")
    points = _point()
    assert ocr.scan_word(0, points)["scan"] is True
    server = make_server()
    before = document.info()
    r = httpx.post(f"{server.url}/api/textedit/replace", timeout=30, headers=server.headers(),
                   json={"page": 0, "points": points, "text": "Avoir", "revision": before["revision"]})
    assert r.status_code == 409, (r.status_code, r.text)
    assert r.json()["error"] == structure.SCAN_WORD_REFUSAL, r.text
    after = document.info()
    assert (after["revision"], after["modified"]) == (before["revision"], before["modified"])


@pytest.mark.parametrize("rotation", [0, 90])
def test_a_visible_text_over_an_image_stays_with_step_04(rotation):
    document.open_bytes(e25_m1_pdfs.image_text_pdf(0, False, rotation), name="visible.pdf")
    assert ocr.scan_word(0, _point())["scan"] is False
