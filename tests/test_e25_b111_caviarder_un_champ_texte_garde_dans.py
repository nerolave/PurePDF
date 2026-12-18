"""Step 25, security pass of tour 6: redacting a text field keeps, on a widget of page 2
that carries an /AS, the appearance stream that draws the value.

Defect: ``_forget_value`` of ``app/engine/structure.py`` chooses by the presence of /AS:
a widget with /AS is set to /Off and keeps its /AP, one without loses its /AP. A text
widget of « nom » on page 2 carries /AS /N and an /AP sub dictionary /N /N whose stream
draws the secret. After the zone over page 1 the widget shows /Off, but its stream stays
in the saved file: the redacted value is still in the bytes of the file (deflated), and
any reader that ignores /AS on a text widget draws it.

Expected (rule 3 of recipe 25, B43: « the saved file keeps the value nowhere »): no
object or stream of the saved file holds the redacted value.
"""

from __future__ import annotations

import pymupdf

from app.engine import document, structure

SECRET = "Secret-T6-as"
ZONE = pymupdf.Rect(90, 110, 310, 150)  # page 1, over the widget at [100 700 300 720] of the file
HELV = "<</Font<</Helv<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>>>>>"
DR = f"/DA(/Helv 0 Tf 0 g)/DR{HELV}"


class PreconditionError(Exception):
    """The decor of the test is not the one it needs."""


def _form() -> bytes:
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    doc.new_page(width=595, height=842)
    field, stream = doc.get_new_xref(), doc.get_new_xref()
    doc.update_object(stream, f"<</Type/XObject/Subtype/Form/BBox[0 0 200 20]/Resources{HELV}>>")
    doc.update_stream(stream, f"/Tx BMC BT /Helv 12 Tf 2 5 Td ({SECRET}) Tj ET EMC".encode())
    kids = []
    for n, extra in ((0, ""), (1, f"/AS/N/AP<</N<</N {stream} 0 R>>>>")):
        w = doc.get_new_xref()
        doc.update_object(w, f"<</Type/Annot/Subtype/Widget/Rect[100 700 300 720]/P {doc.page_xref(n)} 0 R"
                             f"/F 4/Parent {field} 0 R/DA(/Helv 12 Tf 0 g){extra}>>")
        doc.xref_set_key(doc.page_xref(n), "Annots", f"[{w} 0 R]")
        kids.append(f"{w} 0 R")
    doc.update_object(field, f"<</T(nom)/FT/Tx/V({SECRET})/Kids[{' '.join(kids)}]>>")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm", f"<</Fields[{field} 0 R]{DR}>>")
    data = doc.tobytes()
    doc.close()
    return data


def test_redacting_a_text_field_drops_the_appearance_of_a_widget_with_as(tmp_path):
    document.open_bytes(_form(), name="formulaire.pdf", discard=True)
    with document.locked() as doc:
        read = [(n, w.field_type_string, w.field_value) for n in (0, 1) for w in doc[n].widgets()]
        if read != [(0, "Text", SECRET), (1, "Text", SECRET)]:
            raise PreconditionError(f"the widgets are not text widgets reading the secret: {read}")
        doc[0].add_redact_annot(ZONE)
    structure.apply_redactions(0, document.info()["revision"])
    target = tmp_path / "caviarde.pdf"
    document.save(str(target))
    out = pymupdf.open(target)
    holders = [x for x in range(1, out.xref_length())
               if SECRET in out.xref_object(x, compressed=True)
               or (out.xref_is_stream(x) and SECRET.encode() in (out.xref_stream(x) or b""))]
    out.close()
    assert not holders, f"the redacted value stays in the saved file, objects {holders}"
