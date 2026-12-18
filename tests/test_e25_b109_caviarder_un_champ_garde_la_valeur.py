"""Step 25, security pass of tour 6: redacting a field keeps the value held by an
anonymous node of the /Parent chain of its widgets that the /Kids of the field skip.

Defect: ``field_xrefs`` of ``app/engine/overlay.py`` clears the subtree of the field
(``_field_nodes``, walked down its /Kids) and the chain above the field (``_chain``),
never the /Parent chain of each widget up to the field. The widgets of « nom » (pages 1
and 2) have /Parent the anonymous node M, which holds /V secret and has /Parent « nom »;
the /Kids of « nom » list the widgets directly. A reader reads the value up the /Parent
chain, so both widgets show the secret. After the zone over page 1, M keeps its /V: the
saved file keeps the redacted value and the widget of page 2 shows it.

Expected (rule 3 of recipe 25, B43, B97, B100): a field a zone covers keeps its value
nowhere in the saved file, on no widget and no page.
"""

from __future__ import annotations

import pymupdf

from app.engine import document, structure

SECRET = "Secret-T6-noeud"
ZONE = pymupdf.Rect(90, 110, 310, 150)  # page 1, over the widget at [100 700 300 720] of the file
DR = "/DA(/Helv 0 Tf 0 g)/DR<</Font<</Helv<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>>>>>"


class PreconditionError(Exception):
    """The decor of the test is not the one it needs."""


def _form() -> bytes:
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    doc.new_page(width=595, height=842)
    field, middle = doc.get_new_xref(), doc.get_new_xref()
    kids = []
    for n in (0, 1):
        w = doc.get_new_xref()
        doc.update_object(w, f"<</Type/Annot/Subtype/Widget/Rect[100 700 300 720]/P {doc.page_xref(n)} 0 R"
                             f"/F 4/Parent {middle} 0 R/DA(/Helv 12 Tf 0 g)>>")
        doc.xref_set_key(doc.page_xref(n), "Annots", f"[{w} 0 R]")
        kids.append(f"{w} 0 R")
    doc.update_object(middle, f"<</Parent {field} 0 R/V({SECRET})/Kids[{' '.join(kids)}]>>")
    doc.update_object(field, f"<</T(nom)/FT/Tx/Kids[{' '.join(kids)}]>>")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm", f"<</Fields[{field} 0 R]{DR}>>")
    data = doc.tobytes()
    doc.close()
    return data


def test_redacting_a_field_clears_the_value_of_the_parent_node_of_its_widgets(tmp_path):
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
    holders = [(x, out.xref_object(x, compressed=True)) for x in range(1, out.xref_length())
               if SECRET in out.xref_object(x, compressed=True)]
    shown = [w.field_value for w in out[1].widgets()]
    out.close()
    assert not holders and SECRET not in shown, \
        f"the redacted value stays in the saved file: {holders}; page 2 shows {shown}"
