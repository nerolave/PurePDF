"""Step 23, security pass of round 8: an annotation written inline in the /Annots of a page
(a direct dictionary, not an indirect object) makes ``GET /api/overlay/fields`` answer 500 when
the page holds a signature field.

Defect: the fix of B83 (commit f3bffb3) makes ``overlay._uses_handwriting`` walk
``page.annot_xrefs()`` and read ``doc.xref_get_key(xref, "AP/N")`` for each annotation, outside
of its ``try``. PyMuPDF gives an inline annotation the xref 0, and ``xref_get_key(0, ...)``
raises ``ValueError: bad xref``. ``other_widgets`` calls ``_uses_handwriting`` for each page with
a signature field and no handwriting font in its content, so the exception leaves
``GET /api/overlay/fields``: the server answers 500 and the page gets no field of the document.
On 84f4f00 (before round 8), ``_uses_handwriting`` read ``page.get_fonts`` only and the same PDF
listed its fields.

Expected: the reply is 200, the text field and the signature field are listed, the signature
field told unsigned (an inline annotation holds no appearance the walk can read, or is read
without raising).
"""

from __future__ import annotations

import httpx
import pymupdf
import pytest

from app.engine import document
from fixtures import e08_formulaires_pdfs as f


class Precondition(Exception):
    """The forged PDF is not what the test needs: no defect is claimed."""


INLINE = {
    "link": "<< /Type /Annot /Subtype /Link /Rect [300 300 400 320] /Border [0 0 0] "
            "/A << /S /URI /URI (https://example.org) >> >>",
    "square": "<< /Type /Annot /Subtype /Square /Rect [300 300 400 320] /C [1 0 0] >>",
}


def _forged(kind: str) -> bytes:
    """signature_pdf of step 08 (a text field ``nom``, a signature field ``signature``) with one
    more annotation written inline at the end of the /Annots of its page."""
    doc = pymupdf.open(stream=f.signature_pdf(), filetype="pdf")
    page = doc[0]
    found, annots = doc.xref_get_key(page.xref, "Annots")
    if found != "array":
        raise Precondition(f"/Annots of signature_pdf is {found} {annots!r}, not an array")
    doc.xref_set_key(page.xref, "Annots", annots.strip()[:-1] + " " + INLINE[kind] + "]")
    data = doc.tobytes()
    doc.close()
    return data


@pytest.mark.parametrize("kind", sorted(INLINE))
def test_fields_answer_200_when_an_annotation_is_written_inline(make_server, tmp_path, kind):
    path = tmp_path / f"en-ligne-{kind}.pdf"
    path.write_bytes(_forged(kind))
    # precondition, read apart: the page has its two fields and one inline annotation (xref 0),
    # and no handwriting font in its content
    with pymupdf.open(path) as doc:
        page = doc[0]
        names = sorted(w.field_name for w in page.widgets())
        xrefs = [x for x, _t, _i in page.annot_xrefs()]
        fonts = [ft[3] for ft in page.get_fonts(full=True)]
    if names != ["nom", "signature"] or xrefs.count(0) != 1 or len(xrefs) != 3:
        raise Precondition(f"fields {names!r}, annotation xrefs {xrefs!r}")
    if any("script" in (n or "").lower() for n in fonts):
        raise Precondition(f"a handwriting font in the page content: {fonts!r}")
    server = make_server()
    document.open_path(str(path), discard=True)

    r = httpx.get(f"{server.url}/api/overlay/fields", headers=server.headers(), timeout=60)

    assert r.status_code == 200, f"inline {kind} annotation: {r.status_code} {r.text[:160]}"
    body = r.json()
    assert [x["name"] for x in body["fields"]] == ["nom"]
    assert [(o["kind"], o["signed"]) for o in body["others"]] == [("signature", False)]
