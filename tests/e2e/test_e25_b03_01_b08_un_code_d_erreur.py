"""Step 25, B03 (01/B08): an error code unknown to MESSAGES shows the English detail of the server.

Defect: messageFor() of app/static/core.js ended with « Erreur inattendue : » + the message of the
error, that is the ``detail`` of the server (in English, convention 1) or « HTTP 500 » for a reply
without a body.

Expected: one French sentence for every code the page does not translate, without the detail of
the server (which may stay in the console); the known codes keep their own sentence.
"""

from __future__ import annotations

import json

import pytest
from playwright.sync_api import expect

ENGLISH = "Unexpected failure in module xyz: KeyError 'pages'"
GENERIC = "Cette action n'a pas abouti. Réessayez."


@pytest.mark.parametrize("status, body", [
    (500, {"error": "brand_new_code", "detail": ENGLISH}),
    (422, {"detail": ENGLISH}),
    (500, None),
    (404, "<html>not found</html>"),
], ids=["unknown-code", "no-code", "no-body", "not-json"])
def test_an_unknown_error_shows_a_french_sentence_without_the_detail(page, status, body):
    if body is None:
        page.route("**/api/e25-probe", lambda route: route.fulfill(status=status, body=""))
    else:
        text = body if isinstance(body, str) else json.dumps(body)
        page.route("**/api/e25-probe", lambda route: route.fulfill(
            status=status, body=text, content_type="application/json"))
    page.evaluate("Editor.api('/api/e25-probe').catch(() => {})")
    last = page.locator("#messages .message").last
    expect(last).to_have_text(GENERIC)
    shown = page.locator("#messages").inner_text()
    assert ENGLISH not in shown and "HTTP" not in shown and "KeyError" not in shown, shown


def test_messagefor_of_any_unknown_error_is_french(page):
    got = page.evaluate("""() => [
        Editor.messageFor(new Editor.ApiError(500, {error: 'x_new', detail: 'Boom in English'})),
        Editor.messageFor(new Error('TypeError: cannot read properties of undefined')),
        Editor.messageFor(undefined),
        Editor.messageFor(new Editor.ApiError(0, {error: 'network', detail: 'TypeError: Failed to fetch'})),
    ]""")
    assert got[:3] == [GENERIC] * 3, got
    # a known code keeps its own sentence
    assert got[3] == "PurePDF ne répond plus. Fermez-le puis relancez-le.", got
