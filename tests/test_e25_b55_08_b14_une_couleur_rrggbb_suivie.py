"""Step 25, B55 (08/B14): a colour « #rrggbb » followed by a line break is accepted
by the route of the typed signature.

Defect: POST /api/overlay/signature-text with "color": "#123456\\n" and a valid
name writes the signature (the ``$`` of ``_COLOR`` in ``app/engine/overlay.py``
admits a final line break), same cause as B21 (03/B15).

Expected: refusal ``bad_color``, nothing written. The rule is the one of B21,
tested there for every form; this test holds the route of step 08.
"""

from __future__ import annotations

import pytest

from app.engine import document
from app.engine.document import DocumentError
from app.routes import overlay as routes
from fixtures import e03_pdfs


@pytest.mark.parametrize("color", ["#123456\n", "#123456\r\n", "#123456 "])
def test_the_typed_signature_refuses_a_colour_with_a_line_break(color):
    fonts = routes.signature_fonts()["fonts"]
    if not fonts:
        raise RuntimeError("no handwriting font of the list is installed on this PC")
    document.open_bytes(e03_pdfs.pages_pdf(), name="e25.pdf", discard=True)
    before = document.info()["revision"]
    with pytest.raises(DocumentError) as err:
        routes.add_signature_text({"page": 0, "x": 80, "y": 500, "text": "Jean Dupont",
                                   "font": fonts[0]["id"], "size": 24, "color": color})
    assert err.value.code == "bad_color"
    assert document.info()["revision"] == before
