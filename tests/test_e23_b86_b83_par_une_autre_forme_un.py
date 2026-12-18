"""Step 23, security pass of round 9: B83 by another form. A name typed in a handwriting font
by a text field (a Widget annotation, as a form filled in another PDF tool holds a typed
signature) laid over a signature field is again told unsigned, so the page covers it with
« Signer ici ».

Defect: since commit b8aed69, ``overlay._uses_handwriting`` reads the page for handwriting only
when a font of ``page.get_fonts`` is a handwriting one or when the page holds an annotation
whose kind is not ``PDF_ANNOT_WIDGET``. A widget appearance is read by ``page.get_text`` (so
``_handwriting`` would find the name inside the field) but is no longer looked into: the page
of a form, whose annotations are all widgets, is never read. On 2811378 (round 8) the walk of
``_uses_handwriting`` went through the appearance of every annotation, widgets included, and
the same PDF listed the signature field as signed.

Expected: as on round 8 and as for a Stamp or FreeText (B83, B85), ``GET /api/overlay/fields``
says the signature field under the typed name is signed (``others[...]["signed"]`` true).
"""

from __future__ import annotations

import httpx
import pymupdf
import pytest

from app.engine import document, overlay
from fixtures import e08_formulaires_pdfs as f

FIELD = pymupdf.Rect(50, 120, 250, 180)  # the signature field of e08 signature_pdf


class Precondition(Exception):
    """The forged PDF is not what the test needs: no defect is claimed."""


def _font_file() -> str:
    fonts = overlay.handwriting_fonts()
    if not fonts:
        pytest.skip("no handwriting font installed")
    return fonts[0]["file"]


def _forged() -> bytes:
    """signature_pdf of step 08 with one more text field over the signature field, its value
    « Jeanne Martin » and its appearance the name written in a handwriting font (a form
    XObject with its own embedded font)."""
    src = pymupdf.open()
    sp = src.new_page(width=200, height=60)
    sp.insert_text((10, 40), "Jeanne Martin", fontsize=20, fontname="F9", fontfile=_font_file())
    doc = pymupdf.open(stream=f.signature_pdf(), filetype="pdf")
    holder = doc.new_page(width=200, height=60)
    holder.show_pdf_page(holder.rect, src, 0)
    res = doc.xref_get_key(holder.xref, "Resources")[1]
    contents = doc.xref_get_key(holder.xref, "Contents")[1]
    form = doc.get_new_xref()
    doc.update_object(form, f"<< /Type /XObject /Subtype /Form /BBox [0 0 200 60] /Resources {res} >>")
    doc.update_stream(form, b"".join(doc.xref_stream(int(x)) for x in contents.strip("[]").split()[::3]))
    page = doc[0]
    w = pymupdf.Widget()
    w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    w.field_name = "signataire"
    w.rect = FIELD
    w.field_value = "Jeanne Martin"
    annot = page.add_widget(w)
    doc.xref_set_key(annot.xref, "AP", f"<< /N {form} 0 R >>")
    doc.delete_page(doc.page_count - 1)
    data = doc.tobytes()
    doc.close()
    return data


def test_a_name_typed_by_a_text_field_over_a_signature_field_says_signed(make_server, tmp_path):
    path = tmp_path / "nom-tape-champ-texte.pdf"
    path.write_bytes(_forged())
    # precondition, read apart: the page text reads the name in a handwriting font inside the
    # signature field; all annotations of the page are widgets; no handwriting font in the
    # font list of the page
    with pymupdf.open(path) as doc:
        page = doc[0]
        spans = [s for b in page.get_text("dict")["blocks"] for ln in b.get("lines", [])
                 for s in ln["spans"] if "Jeanne" in s["text"]]
        kinds = [t for _x, t, _i in page.annot_xrefs()]
        fonts = [ft[3] for ft in page.get_fonts(full=True)]
        names = sorted(w.field_name for w in page.widgets())
    if not any(s["font"].replace(" ", "").lower().startswith(overlay._HANDWRITING_KEYS)
               and FIELD.contains(pymupdf.Rect(s["bbox"])) for s in spans):
        raise Precondition(f"no handwriting name inside the field: {spans!r}")
    if names != ["nom", "signataire", "signature"] or set(kinds) != {pymupdf.PDF_ANNOT_WIDGET}:
        raise Precondition(f"fields {names!r}, annotation kinds {kinds!r}")
    if any((n or "").split("+")[-1].lower().startswith(overlay._HANDWRITING_KEYS) for n in fonts):
        raise Precondition(f"a handwriting font in the page font list: {fonts!r}")
    server = make_server()
    document.open_path(str(path), discard=True)

    r = httpx.get(f"{server.url}/api/overlay/fields", headers=server.headers(), timeout=60)

    if r.status_code != 200:
        raise Precondition(f"GET /api/overlay/fields: {r.status_code} {r.text[:160]}")
    signed = [(o["name"], o["signed"]) for o in r.json()["others"] if o["kind"] == "signature"]
    assert signed == [("signature", True)], (
        f"the signature field under a name typed in a handwriting font by a text field is told "
        f"{signed!r}: the page covers it with « Signer ici »")
