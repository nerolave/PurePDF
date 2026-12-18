"""Step 33, defect B04 (recette, point 6): a page with a font without a Unicode table has no text
layer at all.

`selection.FLAGS` holds TEXT_CID_FOR_UNKNOWN_UNICODE: on `e04_pdfs.no_tounicode_pdf()` the letters
without Unicode come as their CIDs, U+D800 to U+D804 (surrogates), which FastAPI cannot write in
UTF-8 (`PydanticSerializationError: surrogates not allowed`): `/api/selection/page/0` answered
500, the client swallowed it and the page stayed without a layer, even for « Autre mot ».

Expected: every string the engine of the step gives is Unicode that UTF-8 can write. The routes
of the layer and of the text of the document answer 200, « Autre mot » is in the layer and in
the text, and the word without Unicode is there too, in a form JSON and the clipboard accept.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

from app.engine import document
from fixtures import e04_pdfs


def _get(server, path: str):
    req = urllib.request.Request(server.url + path, headers=server.headers())
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_a_font_without_unicode_table_keeps_the_layer_of_its_page(make_server):
    server = make_server()
    document.open_bytes(e04_pdfs.no_tounicode_pdf(), name="sans unicode.pdf")
    rev = document.info()["revision"]

    status, body = _get(server, f"/api/selection/page/0?rev={rev}")
    assert status == 200, body[:300]
    words = [w[5] for w in json.loads(body.decode("utf-8"))["words"]]
    assert "Autre" in words and "mot" in words, words
    # the word without Unicode is in the layer too, rendered at best, and writable in UTF-8
    others = [w for w in words if w not in ("Autre", "mot")]
    assert len(others) == 1 and len(others[0]) == len(e04_pdfs.NO_TOUNICODE_WORD), others
    others[0].encode("utf-8")

    status, body = _get(server, f"/api/selection/text?rev={rev}")
    assert status == 200, body[:300]
    text = json.loads(body.decode("utf-8"))["text"]
    assert "Autre mot" in text, text
    text.encode("utf-8")
