"""Step 25, security pass of tour 5: redacting a field keeps in the saved file a /DV
equal to the value the field read, when that /DV is not on the object that holds /V.

Defect: ``_forget_value`` of ``app/engine/structure.py`` drops a /DV only when it equals
the /V of the same object. By the rule of storage of tour 5 the value a field reads may
be held elsewhere: on its widget (PyMuPDF writes /V there), or on an object above it
(``_holder`` of ``app/engine/overlay.py``, B100). The field « nom » carries
/DV « Secret-DV », equal to the value its widgets show; the zone over page 1 erases the
/V, but the /DV of « nom » compares to the /V of « nom », absent, and stays: the saved
file keeps the redacted value in the bytes (an « Effacer le formulaire » of another reader
shows it again).

Expected (rule 3 of recipe 25, rule of B43: « /V, /RV, /I and a /DV equal to /V go »): the
field a zone covers keeps its value nowhere in the saved file, its default value equal to
it included.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, structure

SECRET = "Secret-DV-25"
ZONE = pymupdf.Rect(90, 110, 310, 150)  # page 1, over the widget at [100 700 300 720] of the file
DR = ("/DA(/Helv 0 Tf 0 g)/DR<</Font<</Helv<</Type/Font/Subtype/Type1"
      "/BaseFont/Helvetica>>>>>>")


class PreconditionError(Exception):
    """The decor of the test is not the one it needs."""


def _form(held: str) -> bytes:
    """« nom » (/DV secret), two widgets page 1 and 2; /V secret on the root or on the widget of page 1."""
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    doc.new_page(width=595, height=842)
    root, field = doc.get_new_xref(), doc.get_new_xref()
    kids = []
    for n in (0, 1):
        x = doc.get_new_xref()
        own = f"/V({SECRET})" if held == "widget" and n == 0 else ""
        doc.update_object(x, f"<</Type/Annot/Subtype/Widget/Rect[100 700 300 720]/P {doc.page_xref(n)} 0 R"
                             f"/F 4/Parent {field} 0 R/DA(/Helv 12 Tf 0 g){own}>>")
        doc.xref_set_key(doc.page_xref(n), "Annots", f"[{x} 0 R]")
        kids.append(x)
    doc.update_object(field, f"<</T(nom)/Parent {root} 0 R/DV({SECRET})/Kids[{kids[0]} 0 R {kids[1]} 0 R]>>")
    on_root = f"/V({SECRET})" if held == "root" else ""
    doc.update_object(root, f"<</T()/FT/Tx{on_root}/Kids[{field} 0 R]>>")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm", f"<</Fields[{root} 0 R]{DR}>>")
    data = doc.tobytes()
    doc.close()
    return data


@pytest.mark.parametrize("held", ["root", "widget"], ids=["value_on_the_root", "value_on_the_widget"])
def test_redacting_a_field_drops_its_default_value_equal_to_the_value_read(tmp_path, held):
    document.open_bytes(_form(held), name="formulaire.pdf", discard=True)
    with document.locked() as doc:
        read = [w.field_value for w in doc[0].widgets()]
        if read != [SECRET]:
            raise PreconditionError(f"the widget of page 1 does not read the secret: {read}")
        doc[0].add_redact_annot(ZONE)
    structure.apply_redactions(0, document.info()["revision"])
    target = tmp_path / "caviarde.pdf"
    document.save(str(target))
    out = pymupdf.open(target)
    holders = [(x, out.xref_object(x, compressed=True)) for x in range(1, out.xref_length())
               if SECRET in out.xref_object(x, compressed=True)]
    out.close()
    assert not holders and SECRET.encode() not in target.read_bytes(), \
        f"the redacted value stays in the saved file: {holders}"
