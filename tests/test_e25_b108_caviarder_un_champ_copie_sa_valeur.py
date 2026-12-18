"""Step 25, security pass of tour 6: redacting a field copies its value into a field of
another tree that only shares a /Kids array with it.

Defect: ``keep_inherited`` of ``app/engine/overlay.py`` walks down the /Kids arrays from
the objects cleared and gives every named field without a value of its own a copy of
the value read above it. A reader (MuPDF, Acrobat) reads an inherited value up the
/Parent chain, not down the /Kids. The field « g » has /Parent « x » (/V « Autre »), and
is also listed in the /Kids of the root « r » (/V secret) of the redacted field « f »:
after the zone over page 1, « g » carries the secret as its own value, so the saved file
keeps the redacted value and page 2 shows it in place of « Autre ».

Expected (rule 3 of recipe 25, B43, B100): the redacted value is nowhere in the saved
file, and a field the zone does not cover keeps the value it read (« Autre »).
"""

from __future__ import annotations

import pymupdf

from app.engine import document, structure

SECRET = "Secret-T6-kids"
ZONE = pymupdf.Rect(90, 110, 310, 150)  # page 1, over the widget at [100 700 300 720] of the file
DR = "/DA(/Helv 0 Tf 0 g)/DR<</Font<</Helv<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>>>>>"


class PreconditionError(Exception):
    """The decor of the test is not the one it needs."""


def _form() -> bytes:
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    doc.new_page(width=595, height=842)
    r, f, g, x = (doc.get_new_xref() for _ in range(4))
    w1, wg = doc.get_new_xref(), doc.get_new_xref()
    for w, n, parent in ((w1, 0, f), (wg, 1, g)):
        doc.update_object(w, f"<</Type/Annot/Subtype/Widget/Rect[100 700 300 720]/P {doc.page_xref(n)} 0 R"
                             f"/F 4/Parent {parent} 0 R/DA(/Helv 12 Tf 0 g)>>")
        doc.xref_set_key(doc.page_xref(n), "Annots", f"[{w} 0 R]")
    doc.update_object(f, f"<</T(f)/Parent {r} 0 R/Kids[{w1} 0 R]>>")
    doc.update_object(g, f"<</T(g)/Parent {x} 0 R/Kids[{wg} 0 R]>>")
    doc.update_object(r, f"<</T(r)/FT/Tx/V({SECRET})/Kids[{f} 0 R {g} 0 R]>>")
    doc.update_object(x, f"<</T(x)/FT/Tx/V(Autre)/Kids[{g} 0 R]>>")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm", f"<</Fields[{r} 0 R {x} 0 R]{DR}>>")
    data = doc.tobytes()
    doc.close()
    return data


def test_redacting_a_field_gives_its_value_to_no_field_of_another_tree(tmp_path):
    document.open_bytes(_form(), name="formulaire.pdf", discard=True)
    with document.locked() as doc:
        read = [(n, w.field_name, w.field_value) for n in (0, 1) for w in doc[n].widgets()]
        if read != [(0, "r.f", SECRET), (1, "x.g", "Autre")]:
            raise PreconditionError(f"the widgets do not read the decor: {read}")
        doc[0].add_redact_annot(ZONE)
    structure.apply_redactions(0, document.info()["revision"])
    target = tmp_path / "caviarde.pdf"
    document.save(str(target))
    out = pymupdf.open(target)
    holders = [(x, out.xref_object(x, compressed=True)) for x in range(1, out.xref_length())
               if SECRET in out.xref_object(x, compressed=True)]
    shown = [w.field_value for w in out[1].widgets()]
    out.close()
    assert not holders and shown == ["Autre"], \
        f"the redacted value stays in the saved file: {holders}; page 2 shows {shown}"
