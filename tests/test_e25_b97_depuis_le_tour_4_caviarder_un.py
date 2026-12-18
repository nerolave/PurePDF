"""Step 25, security pass of tour 4: redacting a widget whose value lives on an anonymous
middle node of empty /T leaves that value in the saved file, shown on page 2.

Defect: the text field « nom » (/FT/Tx, /T(nom)) has one kid P1, a node with an empty
partial name ``/T()`` and the value ``/V``; P1 has two widgets without /T, page 1 and page 2.
MuPDF reads both as « nom » showing the value of P1 (inherited /V). Since tour 4
(``_field_of`` of ``app/engine/overlay.py`` skips a /T that is empty), the field of the
widgets is « nom », and ``field_xrefs`` returns the field and its widgets only: P1, neither a
widget nor the field, is not among them, so ``_forget_value`` never clears its /V. The zone
over page 1 removes the widget there, the saved file keeps the value on P1 and page 2 shows
it. At caf0d79 (tour 3) the field was P1 itself and the value was erased: regression of the
rule of B43 and B95 (rule 3 of the recipe).

Expected (rule 3 of recipe 25): redacting a zone that covers a widget of a field erases the
value of that field everywhere, on all its widgets and all the pages; the saved file keeps it
nowhere.
"""

from __future__ import annotations

import pymupdf

from app.engine import document, structure

SECRET = "Secret-T4-5521"
ZONE = pymupdf.Rect(90, 110, 310, 150)  # page 1, over the widget at [100 700 300 720] of the file


class PreconditionError(Exception):
    """The decor of the test is not the one it needs."""


def _form() -> bytes:
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    doc.new_page(width=595, height=842)
    middle = doc.get_new_xref()
    field = doc.get_new_xref()
    kids = []
    for n in (0, 1):
        page = doc.page_xref(n)
        x = doc.get_new_xref()
        doc.update_object(x, f"<</Type/Annot/Subtype/Widget/Rect[100 700 300 720]/P {page} 0 R"
                             f"/F 4/Parent {middle} 0 R/DA(/Helv 12 Tf 0 g)>>")
        doc.xref_set_key(page, "Annots", f"[{x} 0 R]")
        kids.append(x)
    doc.update_object(middle, f"<</T()/V({SECRET})/Parent {field} 0 R"
                              f"/Kids[{kids[0]} 0 R {kids[1]} 0 R]>>")
    doc.update_object(field, f"<</FT/Tx/T(nom)/Kids[{middle} 0 R]>>")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm",
                     f"<</Fields[{field} 0 R]/DA(/Helv 0 Tf 0 g)/DR<</Font<</Helv<</Type/Font"
                     "/Subtype/Type1/BaseFont/Helvetica>>>>>>>>")
    data = doc.tobytes()
    doc.close()
    doc = pymupdf.open(stream=data)
    doc[0].add_redact_annot(ZONE)
    data = doc.tobytes()
    doc.close()
    return data


def _everything(doc: pymupdf.Document) -> str:
    parts = []
    for xref in range(1, doc.xref_length()):
        parts.append(doc.xref_object(xref, compressed=True))
        if doc.xref_is_stream(xref):
            parts.append((doc.xref_stream(xref) or b"").decode("latin-1"))
    return "\n".join(parts)


def test_redacting_a_widget_erases_the_value_held_by_its_anonymous_middle_node(tmp_path):
    document.open_bytes(_form(), name="formulaire.pdf", discard=True)
    with document.locked() as doc:
        read = [[(w.field_name, w.field_value) for w in page.widgets()] for page in doc]
        covered = [w.rect.intersects(ZONE) for w in doc[0].widgets()]
        zones = [len(list(page.annots(types=[pymupdf.PDF_ANNOT_REDACT]))) for page in doc]
        if read != [[("nom", SECRET)], [("nom", SECRET)]] or covered != [True] or zones != [1, 0]:
            raise PreconditionError(f"the two widgets are not those of « nom », the zone on"
                                    f" page 1 alone: {read} {covered} {zones}")
    structure.apply_redactions(0, document.info()["revision"])
    target = tmp_path / "caviarde.pdf"
    document.save(str(target))
    out = pymupdf.open(target)
    shown = [[(w.field_name, w.field_value) for w in page.widgets()] for page in out]
    kept = SECRET in _everything(out)
    out.close()
    raw = SECRET.encode() in target.read_bytes()
    assert not kept and not raw, \
        f"the value of « nom » stays in the saved file (objects {kept}, bytes {raw}), shown {shown}"
