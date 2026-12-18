"""Step 25, B103 (review of tour 5, refused): a grandchild field that inherits its value
through the redacted field keeps it.

Claim of the review: a root A (/T(a), /V the secret) has the field B (/T(b), no /V) as kid; B has its
own widget on page 1 and a named kid C (/T(c), no /V) with a widget on page 2. MuPDF reads
B and C as showing the value of A. The zone over page 1 covers the widget of B only. The
value is erased from A (B100), and ``keep_inherited`` of ``app/engine/overlay.py`` copies it
onto the other named fields of the subtree of A that inherited it, but would skip the whole
subtree of B, so that C, a field the zone does not touch, would lose its value.

Expected (B100, rule 3 of recipe 25): a field the zone does not touch that read the same
value keeps it as its own. This test passes on the code of round 5: the claim does not
hold, B103 is refused and the test stays as a guard of B100.
"""

from __future__ import annotations

import pymupdf

from app.engine import document, structure

SECRET = "Secret-Petit-Fils-31"
ZONE = pymupdf.Rect(90, 110, 310, 150)  # page 1, over the widget at [100 700 300 720] of the file
DR = ("/DA(/Helv 0 Tf 0 g)/DR<</Font<</Helv<</Type/Font/Subtype/Type1"
      "/BaseFont/Helvetica>>>>>>")


class PreconditionError(Exception):
    """The decor of the test is not the one it needs."""


def _form() -> bytes:
    """A (/T(a), /V secret) -> B (/T(b), widget page 1) -> C (/T(c), widget page 2)."""
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    doc.new_page(width=595, height=842)
    a, b, c = doc.get_new_xref(), doc.get_new_xref(), doc.get_new_xref()
    wb, wc = doc.get_new_xref(), doc.get_new_xref()
    doc.update_object(wb, f"<</Type/Annot/Subtype/Widget/Rect[100 700 300 720]"
                          f"/P {doc.page_xref(0)} 0 R/F 4/Parent {b} 0 R/DA(/Helv 12 Tf 0 g)>>")
    doc.update_object(wc, f"<</Type/Annot/Subtype/Widget/Rect[100 500 300 520]"
                          f"/P {doc.page_xref(1)} 0 R/F 4/Parent {c} 0 R/DA(/Helv 12 Tf 0 g)>>")
    doc.update_object(c, f"<</T(c)/Parent {b} 0 R/Kids[{wc} 0 R]>>")
    doc.update_object(b, f"<</T(b)/Parent {a} 0 R/Kids[{wb} 0 R {c} 0 R]>>")
    doc.update_object(a, f"<</T(a)/FT/Tx/V({SECRET})/Kids[{b} 0 R]>>")
    doc.xref_set_key(doc.page_xref(0), "Annots", f"[{wb} 0 R]")
    doc.xref_set_key(doc.page_xref(1), "Annots", f"[{wc} 0 R]")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm", f"<</Fields[{a} 0 R]{DR}>>")
    data = doc.tobytes()
    doc.close()
    doc = pymupdf.open(stream=data)
    doc[0].add_redact_annot(ZONE)
    data = doc.tobytes()
    doc.close()
    return data


def test_a_grandchild_field_untouched_by_the_zone_keeps_its_value(tmp_path):
    document.open_bytes(_form(), name="formulaire.pdf", discard=True)
    with document.locked() as doc:
        read = [[(w.field_name, w.field_value) for w in page.widgets()] for page in doc]
        if read != [[("a.b", SECRET)], [("a.b.c", SECRET)]]:
            raise PreconditionError(f"the widgets do not read the value of the root: {read}")
    structure.apply_redactions(0, document.info()["revision"])
    target = tmp_path / "caviarde.pdf"
    document.save(str(target))
    out = pymupdf.open(target)
    shown = [[(w.field_name, w.field_value) for w in page.widgets()] for page in out]
    out.close()
    assert shown[0] == [], f"the zone did not remove the widget of « a.b »: {shown}"
    assert shown[1] == [("a.b.c", SECRET)], f"« a.b.c », out of the zone, lost its value: {shown}"
