"""Step 23, ergonomics pass of round 8: on a form page with many filled fields, a name typed in
a handwriting font by an annotation (Stamp) over the signature field is again covered by
« Signer ici » when the annotation comes before the fields in /Annots (B83 by another form).

Defect: the fix of B83 (commit f3bffb3) makes ``overlay._uses_handwriting`` look for the fonts of
the annotation appearances, at most ``_AP_OBJECTS`` (256) objects read per page. Every filled
text field costs its share of that budget (one for the annotation, then its appearance, its
/Resources /Font and each font of it, its /XObject), and the appearances are visited from the
last annotation of /Annots to the first. With 80 filled text fields after the stamp, the budget
is spent before the stamp: the page is told without a handwriting font, its letters are never
read, and the field under the typed signature is told empty. Before round 7 (all the text was
read) the same field was told signed; with 10 fields, or with the stamp last, it still is.

Expected: as with fewer fields, the field under a typed signature in a handwriting font says no
« Signer ici », whatever the number of other fields of the page and their order in /Annots.
"""

from __future__ import annotations

import os

import pymupdf
import pytest

from fixtures import e08_formulaires_pdfs as f

FIELD = pymupdf.Rect(50, 120, 250, 180)  # the signature field of e08 signature_pdf
FIELDS = 80  # filled text fields added to the page, a dense form


def _font_file() -> str:
    from app.engine import overlay

    fonts = overlay.handwriting_fonts()
    if not fonts:
        pytest.skip("no handwriting font installed")
    return fonts[0]["file"]


def _dense_form_pdf() -> bytes:
    """signature_pdf with FIELDS filled text fields, and a Stamp over the signature field whose
    appearance writes a name in an embedded handwriting font, placed first in /Annots."""
    src = pymupdf.open()
    sp = src.new_page(width=200, height=60)
    sp.insert_text((10, 40), "Jeanne Martin", fontsize=20, fontname="F9", fontfile=_font_file())
    doc = pymupdf.open(stream=f.signature_pdf(), filetype="pdf")
    page = doc[0]
    for i in range(FIELDS):
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_name = f"champ{i}"
        x, y = 50 + (i % 4) * 130, 220 + (i // 4) * 22
        w.rect = pymupdf.Rect(x, y, x + 120, y + 18)
        w.field_value = f"valeur {i}"
        page.add_widget(w)
    holder = doc.new_page(width=200, height=60)
    holder.show_pdf_page(holder.rect, src, 0)
    res = doc.xref_get_key(holder.xref, "Resources")[1]
    contents = doc.xref_get_key(holder.xref, "Contents")[1]
    form = doc.get_new_xref()
    doc.update_object(form, f"<< /Type /XObject /Subtype /Form /BBox [0 0 200 60] /Resources {res} >>")
    doc.update_stream(form, b"".join(doc.xref_stream(int(x)) for x in contents.strip("[]").split()[::3]))
    page = doc[0]
    annot = page.add_stamp_annot(FIELD)
    doc.xref_set_key(annot.xref, "AP", f"<< /N {form} 0 R >>")
    stamp = annot.xref
    doc.delete_page(doc.page_count - 1)
    page = doc[0]
    order = [x[0] for x in page.annot_xrefs()]
    order.remove(stamp)
    doc.xref_set_key(page.xref, "Annots", "[" + " ".join(f"{x} 0 R" for x in [stamp] + order) + "]")
    data = doc.tobytes()
    doc.close()
    return data


def _precondition(data: bytes) -> None:
    """The decor: one page, the stamp first of /Annots, FIELDS + 2 widgets, and the page text
    reads the name, in a handwriting font, inside the signature field."""
    from app.engine import overlay

    doc = pymupdf.open(stream=data, filetype="pdf")
    try:
        page = doc[0]
        annots = page.annot_xrefs()
        widgets = list(page.widgets())
        if doc.page_count != 1 or annots[0][1] != pymupdf.PDF_ANNOT_STAMP or len(widgets) != FIELDS + 2:
            raise RuntimeError(f"precondition: decor not built: {doc.page_count} pages, "
                               f"{len(widgets)} widgets, first annotation {annots[:1]}")
        spans = [s for b in page.get_text("dict")["blocks"] for ln in b.get("lines", []) for s in ln["spans"]
                 if "Jeanne" in s["text"]]
        if not any(s["font"].replace(" ", "").lower().startswith(overlay._HANDWRITING_KEYS)
                   and FIELD.contains(pymupdf.Rect(s["bbox"])) for s in spans):
            raise RuntimeError(f"precondition: no handwriting name inside the field: {spans}")
    finally:
        doc.close()


def test_a_typed_signature_before_many_fields_does_not_say_signer_ici(page, ui):
    data = _dense_form_pdf()
    _precondition(data)
    ui.open_bytes(page, "formulaire-dense.pdf", data)
    ui.wait_open(page, "formulaire-dense.pdf", 1)
    page.wait_for_function("document.querySelector('#form-layer .e08f-sig')")
    page.wait_for_function("document.getElementById('page-image').complete")
    page.wait_for_timeout(500)
    captions = [c.inner_text().strip() for c in page.locator("#form-layer .e08f-sig").all()]
    shots = os.environ.get("EDITEUR_PDF_CAPTURES")
    if shots:
        page.locator("#form-layer .e08f-sig").first.screenshot(
            path=os.path.join(shots, "signature_formulaire_dense.png"))
    assert captions and "Signer ici" not in captions, (
        f"on a page of {FIELDS} filled fields, the field under a name typed in a handwriting font "
        f"(Stamp first in /Annots) says « Signer ici »: {captions}")
