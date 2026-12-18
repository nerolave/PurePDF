"""Step 23, ergonomics pass of round 7: a name typed in a handwriting font by an annotation
(Stamp or FreeText, as other PDF tools pose a typed signature) over a signature field is again
covered by « Signer ici » (regression of 08/B07, B08 of step 23, by the fix of B78).

Defect: since commit 489e51d, ``overlay.other_widgets`` reads the handwriting letters of a page
only when ``_uses_handwriting(page)`` finds a handwriting font in ``page.get_fonts(full=True)``.
That list holds the fonts of the page content and its form XObjects, never those of the
appearance streams of its annotations, while ``page.get_text`` (read by ``_handwriting``) does
read the text of those appearances. A field under such a typed signature was told signed on the
tree of round 6 (6310e26) and is told empty now: the page shows the signature and, over it, the
button « Signer ici », which opens the signature menu to sign a second time.

Expected: as on round 6, the field under a typed signature in a handwriting font says no
« Signer ici », whether the letters are in the page content or in an annotation appearance.
"""

from __future__ import annotations

import os

import pymupdf
import pytest

from fixtures import e08_formulaires_pdfs as f

FIELD = pymupdf.Rect(50, 120, 250, 180)  # the signature field of e08 signature_pdf


def _font_file() -> str:
    from app.engine import overlay

    fonts = overlay.handwriting_fonts()
    if not fonts:
        pytest.skip("no handwriting font installed")
    return fonts[0]["file"]


def _annotated_pdf(kind: str) -> bytes:
    """signature_pdf with an annotation over its field whose appearance writes a name in a
    handwriting font (a form XObject with its own embedded font, as a FreeText or a Stamp)."""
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
    if kind == "freetext":
        annot = page.add_freetext_annot(FIELD, "Jeanne Martin", fontsize=16)
    else:
        annot = page.add_stamp_annot(FIELD)
    doc.xref_set_key(annot.xref, "AP", f"<< /N {form} 0 R >>")
    doc.delete_page(doc.page_count - 1)
    data = doc.tobytes()
    doc.close()
    return data


def _precondition(data: bytes) -> None:
    """The page text reads the name, in a handwriting font, inside the field."""
    from app.engine import overlay

    doc = pymupdf.open(stream=data, filetype="pdf")
    try:
        spans = [s for b in doc[0].get_text("dict")["blocks"] for ln in b.get("lines", []) for s in ln["spans"]
                 if "Jeanne" in s["text"]]
        if not spans or not any(s["font"].replace(" ", "").lower().startswith(overlay._HANDWRITING_KEYS)
                                and FIELD.contains(pymupdf.Rect(s["bbox"])) for s in spans):
            raise RuntimeError(f"precondition: no handwriting name inside the field: {spans}")
        if doc.page_count != 1:
            raise RuntimeError("precondition: the PDF made by the test has one page")
    finally:
        doc.close()


@pytest.mark.parametrize("kind", ["stamp", "freetext"])
def test_a_name_typed_by_an_annotation_over_the_field_does_not_say_signer_ici(page, ui, kind):
    data = _annotated_pdf(kind)
    _precondition(data)
    ui.open_bytes(page, "signe-ailleurs.pdf", data)
    ui.wait_open(page, "signe-ailleurs.pdf", 1)
    page.wait_for_function("document.querySelector('#form-layer .e08f-sig')")
    page.wait_for_function("document.getElementById('page-image').complete")
    page.wait_for_timeout(500)
    captions = [c.inner_text().strip() for c in page.locator("#form-layer .e08f-sig").all()]
    shots = os.environ.get("EDITEUR_PDF_CAPTURES")
    if shots:
        page.screenshot(path=os.path.join(shots, f"signature_annotation_{kind}.png"))
    assert captions and "Signer ici" not in captions, (
        f"a field under a name typed in a handwriting font ({kind} annotation) says « Signer ici »: {captions}")
