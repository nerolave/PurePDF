"""Step 53, security pass of round 2: a font that is not a text gives a 500 on the stamp routes.

Defect: ``tampons.check`` tests ``font not in FONTS`` where FONTS is a dict; a list or an object
sent as ``font`` raises ``TypeError: unhashable type`` and the routes ``POST /api/tampons/stamp``
and ``POST /api/tampons/preview`` answer 500 « Internal Server Error », in plain text, without a
code. Expected (every input from outside refused properly): a 4xx with a JSON code
(``stamp_bad_font``), as for ``font: 1`` or ``font: null``.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

from fixtures import e02_pdfs as f


def _post(server, route, body):
    req = urllib.request.Request(server.url + route, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "X-Editor-Token": server.token})
    try:
        with urllib.request.urlopen(req, timeout=30) as reply:
            return reply.status, reply.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode("utf-8", "replace")


def test_a_font_sent_as_a_list_or_an_object_is_refused_with_a_code(page, server):
    f.open_doc(page, f.words_pdf())
    good = {"kind": "text", "text": "Copie", "font": "sans"}
    # precondition: the route works on this document, and a font of a wrong scalar type is a 422
    status, _ = _post(server, "/api/tampons/preview", {"stamp": good, "page": 0, "zoom": 0.5})
    assert status == 200
    status, text = _post(server, "/api/tampons/stamp", {"stamp": {**good, "font": 1}, "pages": [0]})
    assert status == 422 and json.loads(text)["error"] == "stamp_bad_font"

    seen = []
    for route, body in [("/api/tampons/stamp", {"stamp": {**good, "font": ["sans"]}, "pages": [0]}),
                        ("/api/tampons/preview", {"stamp": {**good, "font": {}}, "page": 0, "zoom": 0.5})]:
        status, text = _post(server, route, body)
        seen.append((route, status, text[:80]))
    # the server still answers after them (what follows is the defect itself)
    with urllib.request.urlopen(urllib.request.Request(server.url + "/api/document",
                                                       headers={"X-Editor-Token": server.token}), timeout=30) as r:
        assert r.status == 200
    assert all(400 <= s < 500 for _, s, _ in seen), seen
    assert all(json.loads(t).get("error") == "stamp_bad_font" for _, _, t in seen), seen
