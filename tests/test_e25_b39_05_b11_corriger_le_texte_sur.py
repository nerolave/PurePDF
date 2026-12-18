"""Defect B39 of step 25 (05/B11): « Corriger le texte » on a scan word shows a size the
correction of the scan does not take.

On the recognised grey scan, a click on « Facture » with « Corriger le texte » filled the
panel from the invisible text layer (ArialMT 12.75 pt), while the correction, sent to
``/api/ocr/fix`` (B01 of step 05), writes at the size of the ink (16.44 pt) in its own
font, and its refusal said « taille d'origine 16,4 pt ».

Expected: ``/api/textedit/locate`` on a scan word describes what the correction writes:
the font, the original size and the ink colour that ``/api/ocr/fix`` uses. A word of a
born digital PDF is described as before.
"""

from __future__ import annotations

import httpx
import pymupdf
import pytest

from app.engine import document, ocr
from fixtures import e04_pdfs, e05_pdfs


@pytest.fixture(autouse=True)
def _languages(monkeypatch):
    folder = e05_pdfs.tessdata_dir()
    assert folder is not None, "no tessdata folder with fra and eng above tests/"
    monkeypatch.setenv(ocr.ENV, str(folder))


def _centre(word: str):
    with document.locked() as doc:
        rect = next(pymupdf.Rect(w[:4]) for w in doc[0].get_text("words") if w[4] == word)
    c = (rect.tl + rect.br) / 2
    return [c.x, c.y]


def _post(server, route, body):
    r = httpx.post(f"{server.url}{route}", json=body, headers=server.headers(), timeout=60)
    assert r.status_code == 200, (route, r.status_code, r.text)
    return r.json()


@pytest.mark.parametrize("word", ["Facture", "Montant"])
def test_the_panel_of_a_scan_word_shows_what_the_correction_writes(make_server, word):
    document.open_bytes(e05_pdfs.gray_png_pdf(), name="scan.pdf")
    ocr.recognise()
    server = make_server()
    point = _centre(word)
    shown = _post(server, "/api/textedit/locate", {"page": 0, "points": [point]})
    fixed = _post(server, "/api/ocr/fix", {"page": 0, "point": point, "text": word,
                                           "revision": document.info()["revision"]})
    assert shown["size"] == fixed["original_size"], (shown, fixed)
    assert shown["font"] == fixed["font"], (shown, fixed)
    assert shown["color"] == fixed["ink"], (shown, fixed)


def test_a_born_digital_word_is_described_as_before(make_server):
    document.open_bytes(e04_pdfs.base14_pdf(), name="base14.pdf")
    server = make_server()
    shown = _post(server, "/api/textedit/locate", {"page": 0, "points": [[100, 95]]})
    with document.locked() as doc:
        span = doc[0].get_text("dict")["blocks"][0]["lines"][0]["spans"][0]
    assert shown["size"] == round(span["size"], 2), shown
