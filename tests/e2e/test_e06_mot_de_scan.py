"""Step 06, point 18 in the page: the refusal textedit_scan_word gets a French message.

ocr.js (step 05) sends a scan word to its own correction before the request
leaves, so the code reaches the page only when that check says "not a scan"; the
test makes it say so (route of the page), the server then refusing for real.
"""

from __future__ import annotations

import json

import pymupdf
from playwright.sync_api import expect

from app.engine import document
from fixtures import e06_pdfs
from test_e06_panneau_structure import open_case

MESSAGE = ("Ce mot fait partie d'un scan\u00a0: « Corriger le texte » laisserait l'ancien mot dans "
           "l'image. Corrigez-le avec « Corriger le scan ».")


def test_scan_word_refused_with_a_french_message(page, ui):
    page.route("**/api/ocr/scan-word", lambda route: route.fulfill(
        status=200, content_type="application/json", body=json.dumps({"scan": False, "words": 1})))
    open_case(page, ui, "scan_layer")
    with document.locked() as doc:
        r = next(pymupdf.Rect(w[:4]) for w in doc[0].get_text("words") if w[4] == e06_pdfs.SCAN_WORD)
        width = doc[0].rect.width
        before = doc.tobytes(no_new_id=True)
    revision = document.info()["revision"]
    ui.command(page, "Corriger le texte").click()
    img = page.locator("#page-image")
    scale = img.bounding_box()["width"] / width
    img.click(position={"x": (r.x0 + r.x1) / 2 * scale, "y": (r.y0 + r.y1) / 2 * scale})
    field = page.locator("#textedit-input")
    expect(field).to_have_value(e06_pdfs.SCAN_WORD)
    field.fill("Facture")
    field.press("Enter")
    expect(page.locator(".message.error").last).to_have_text(MESSAGE)
    texts = page.locator(".message").all_inner_texts()
    assert not any("Cette action n'a pas abouti" in t or "/api/" in t for t in texts), texts
    assert document.info()["revision"] == revision
    with document.locked() as doc:
        assert doc.tobytes(no_new_id=True) == before
