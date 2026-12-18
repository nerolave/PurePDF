"""Step 25, B53 (08/B01): the refusal of a drawn signature too heavy said the bound of the
images (20 Mo) instead of the bound of the drawing (4 Mo, MAX_DRAWING_BYTES of
app/engine/overlay.py).

The page cannot draw so heavy a signature (a drawing of 1.73 million characters is
accepted): the request of a real drawing is made heavier on its way, the server refuses
it for real with image_too_large.

Expected: a refusal that says the bound of the drawing; the block of the signature stays.
"""

from __future__ import annotations

import json

from playwright.sync_api import expect

from app.engine import overlay
from test_e08_signature import _draw, _open


def test_drawing_too_heavy_is_refused_with_the_bound_of_the_drawing(page, ui):
    _open(page, ui)
    _draw(page, ui=ui)

    def heavier(route):
        body = json.loads(route.request.post_data)
        body["png"] = "data:image/png;base64," + "A" * ((overlay.MAX_DRAWING_BYTES * 4) // 3 + 400)
        route.continue_(post_data=json.dumps(body))

    page.route("**/api/overlay/signature-drawing", heavier)
    page.locator(".e03-image").get_by_role("button", name="Valider").click()
    message = page.locator(".message.error").last
    expect(message).to_contain_text("4 Mo")
    expect(message).not_to_contain_text("20 Mo")
    expect(page.get_by_alt_text("Signature à poser")).to_be_visible()
    assert page.evaluate("Editor.state.doc.can_undo") is False
