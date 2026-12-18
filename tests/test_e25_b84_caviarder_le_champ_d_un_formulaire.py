"""Step 25, security pass: redacting a field of a hybrid form (AcroForm and XFA) leaves its
value in the XFA data of the saved file.

Defect: a form made by Adobe LiveCycle or AEM Forms (a « static XFA » form, filled in Acrobat)
carries every value twice: in the /V of its AcroForm fields and in the ``datasets`` packet of
``/AcroForm/XFA``, which Acrobat reads back to fill the fields at the opening. Applying a zone
over the widget of the field « nom » erases its /V (rule 3 of recipe 25, ``_forget_value`` of
``app/engine/structure.py``), but nothing touches ``/AcroForm/XFA``: the saved file still holds
the value in its datasets stream.

Expected (rule 3 of recipe 25): redacting a zone that covers a widget of a field erases the
value of that field everywhere; the saved file keeps the value nowhere (every object and every
stream read decompressed), whatever the way the form stores it.
"""

from __future__ import annotations

import pymupdf

from app.engine import document, overlay, structure

SECRET = "Secret-XFA-7731"
ZONE = pymupdf.Rect(90, 110, 310, 150)  # page 1, over the widget at [100 700 300 720] of the file

DATASETS = (
    '<xfa:datasets xmlns:xfa="http://www.xfa.org/schema/xfa-data/1.0/">'
    f"<xfa:data><form1><nom>{SECRET}</nom><ville>Lyon</ville></form1></xfa:data>"
    "</xfa:datasets>"
)
TEMPLATE = (
    '<template xmlns="http://www.xfa.org/schema/xfa-template/3.3/">'
    '<subform name="form1" layout="position"><field name="nom" x="35mm" y="40mm" w="70mm" h="7mm">'
    '<ui><textEdit/></ui></field><field name="ville" x="35mm" y="60mm" w="70mm" h="7mm">'
    "<ui><textEdit/></ui></field></subform></template>"
)


class PreconditionError(Exception):
    """The decor of the test is not the one it needs."""


def _hybrid_form() -> bytes:
    """One page, the text field « nom » (value ``SECRET``) and « ville », and the XFA packets
    of the same form, as LiveCycle writes them (preamble, template, datasets, postamble)."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    widgets = []
    for name, value, y in (("nom", SECRET, 700), ("ville", "Lyon", 400)):
        x = doc.get_new_xref()
        doc.update_object(x, f"<</Type/Annot/Subtype/Widget/Rect[100 {y} 300 {y + 20}]"
                             f"/P {page.xref} 0 R/F 4/FT/Tx/T(form1[0].{name}[0])/V({value})"
                             f"/DA(/Helv 12 Tf 0 g)>>")
        widgets.append(x)
    doc.xref_set_key(page.xref, "Annots", "[" + " ".join(f"{x} 0 R" for x in widgets) + "]")
    packets = []
    for body in ('<xdp:xdp xmlns:xdp="http://ns.adobe.com/xdp/">', TEMPLATE, DATASETS, "</xdp:xdp>"):
        x = doc.get_new_xref()
        doc.update_object(x, "<<>>")
        doc.update_stream(x, body.encode("utf-8"))
        packets.append(x)
    names = ("preamble", "template", "datasets", "postamble")
    xfa = " ".join(f"({n}) {x} 0 R" for n, x in zip(names, packets))
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm",
                     "<</Fields[" + " ".join(f"{x} 0 R" for x in widgets) + "]"
                     "/DA(/Helv 0 Tf 0 g)/DR<</Font<</Helv<</Type/Font/Subtype/Type1"
                     f"/BaseFont/Helvetica>>>>>>/XFA[{xfa}]>>")
    data = doc.tobytes()
    doc.close()
    doc = pymupdf.open(stream=data)  # read again: the page built above lists no widget
    # MuPDF writes the appearance of each widget, the value drawn in it, as a viewer would
    doc.need_appearances(True)
    for widget in doc[0].widgets():
        widget.update()
    doc.need_appearances(False)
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


def test_the_value_of_a_redacted_field_leaves_the_xfa_data_too(tmp_path):
    document.open_bytes(_hybrid_form(), name="cerfa.pdf", discard=True)
    with document.locked() as doc:
        covered = [(w.field_name, w.rect.intersects(ZONE)) for w in doc[0].widgets()]
        if covered != [("form1[0].nom[0]", True), ("form1[0].ville[0]", False)]:
            raise PreconditionError(f"the zone does not cover « nom » alone: {covered}")
        if not overlay.has_xfa(doc) or SECRET not in _everything(doc):
            raise PreconditionError("the form has no XFA data holding the value")
    structure.apply_redactions(0, document.info()["revision"])
    target = tmp_path / "caviarde.pdf"
    document.save(str(target))
    out = pymupdf.open(target)
    if not out[0].widgets() or [w.field_name for w in out[0].widgets()] != ["form1[0].ville[0]"]:
        raise PreconditionError("the redaction did not remove the widget of « nom »")
    assert SECRET not in _everything(out), \
        "the value of the redacted field « nom » is still in the saved file (XFA datasets)"
