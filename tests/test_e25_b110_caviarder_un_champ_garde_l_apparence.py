"""Step 25, security pass of tour 6: redacting a field keeps the appearance that draws
its value on a widget of the field that its /Kids do not list.

Defect: the widgets of a field are found down its /Kids (``_members``,
``_tree_widgets`` of ``app/engine/overlay.py``), while a reader binds a widget to its
field by its /Parent. The widget of page 2 has /Parent « nom » (/V secret) and is in the
/Annots of page 2, but the /Kids of « nom » list only the widget of page 1. After the
zone over page 1 it keeps its /AP stream, which draws the secret: the saved file keeps
the redacted value (in the stream) and page 2 draws it.

Expected (rule 3 of recipe 25, B43: the value goes on every widget left, on every page):
the redacted value is nowhere in the saved file, streams included.
"""

from __future__ import annotations

import pymupdf

from app.engine import document, structure

SECRET = "Secret-T6-hors-kids"
ZONE = pymupdf.Rect(90, 110, 310, 150)  # page 1, over the widget at [100 700 300 720] of the file
HELV = "<</Font<</Helv<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>>>>>"
DR = f"/DA(/Helv 0 Tf 0 g)/DR{HELV}"


class PreconditionError(Exception):
    """The decor of the test is not the one it needs."""


def _form() -> bytes:
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    doc.new_page(width=595, height=842)
    field = doc.get_new_xref()
    widgets = []
    for n in (0, 1):
        stream = doc.get_new_xref()
        doc.update_object(stream, f"<</Type/XObject/Subtype/Form/BBox[0 0 200 20]/Resources{HELV}>>")
        doc.update_stream(stream, f"/Tx BMC BT /Helv 12 Tf 2 5 Td ({SECRET}) Tj ET EMC".encode())
        w = doc.get_new_xref()
        doc.update_object(w, f"<</Type/Annot/Subtype/Widget/Rect[100 700 300 720]/P {doc.page_xref(n)} 0 R"
                             f"/F 4/Parent {field} 0 R/DA(/Helv 12 Tf 0 g)/AP<</N {stream} 0 R>>>>")
        doc.xref_set_key(doc.page_xref(n), "Annots", f"[{w} 0 R]")
        widgets.append(w)
    doc.update_object(field, f"<</T(nom)/FT/Tx/V({SECRET})/Kids[{widgets[0]} 0 R]>>")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm", f"<</Fields[{field} 0 R]{DR}>>")
    data = doc.tobytes()
    doc.close()
    return data


def test_redacting_a_field_drops_the_appearance_of_its_widget_out_of_its_kids(tmp_path):
    document.open_bytes(_form(), name="formulaire.pdf", discard=True)
    with document.locked() as doc:
        read = [(n, w.field_name, w.field_value) for n in (0, 1) for w in doc[n].widgets()]
        if read != [(0, "nom", SECRET), (1, "nom", SECRET)]:
            raise PreconditionError(f"the widgets do not read the secret: {read}")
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
