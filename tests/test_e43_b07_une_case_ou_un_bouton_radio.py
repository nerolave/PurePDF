"""Step 43, fidelity pass (recipe 43, points 1 and 12; « Rien de ce que l'humain voit ne change :
mêmes champs »): a check box whose /AS names a state its appearance does not have changes its value
and its export value in the list of fields once the form is settled.

Defect: settling asks MuPDF to redraw every widget but the inert buttons. For a check box MuPDF
names the on state of the new appearance after /AS, and keeps no other on state. A box whose /AS
says /Yes while its appearance holds /On (a filler that writes /Yes to any box) comes out with
/Yes and /Off: the editor listed it checked with the on state « On », it lists it unchecked with
« Yes » (a write would then put /Yes in /V, an export value the file never had). A box whose
appearance holds /Oui and whose /AS and /V say /Yes goes the other way (unchecked to checked); one
with two on states /A and /B loses /A. A radio button « Madame » shown /Yes becomes « Yes », an
export value the group never had. The images stay the same: only the list of fields, and the
values written from it, change.

Expected (head of the recipe): the same fields, the same values, the same on states as on the
file as it is; the recipe already refuses an export value « inventée (« Yes ») » for the inert
boxes.

« The file as it is » here is the list ``overlay.list_fields`` (unchanged by the step) gives of
the same bytes opened by MuPDF, the flag left raised: what the code of before step 43 lists.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, overlay
from app.routes import overlay as overlay_routes
from fixtures import e43_pdfs

ON = b"q 0 0 0 rg 4 4 12 12 re f Q"
OFF = b"q 0 0 0 RG 0.5 0.5 19 19 re S Q"


def _stream(doc: pymupdf.Document, content: bytes) -> int:
    xref = doc.get_new_xref()
    doc.update_object(xref, "<</Type/XObject/Subtype/Form/BBox[0 0 20 20]>>")
    doc.update_stream(xref, content)
    return xref


def box(states: tuple[str, ...], v: str, as_: str) -> bytes:
    """One check box whose normal appearance holds ``states`` and /Off, valued /``v``, shown
    /``as_``; the flag raised."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 40), "Case a cocher", fontsize=11)
    entries = "".join(f"/{s} {_stream(doc, ON)} 0 R" for s in states) + f"/Off {_stream(doc, OFF)} 0 R"
    x = doc.get_new_xref()
    doc.update_object(x, f"<</Type/Annot/Subtype/Widget/P {page.xref} 0 R/F 4/Rect[50 700 70 720]/FT/Btn"
                         f"/T(accord)/V/{v}/AS/{as_}/AP<</N<<{entries}>>>>>>")
    doc.xref_set_key(page.xref, "Annots", f"[{x} 0 R]")
    acro = doc.get_new_xref()
    doc.update_object(acro, f"<</Fields[{x} 0 R]/NeedAppearances true>>")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm", f"{acro} 0 R")
    data = doc.tobytes()
    doc.close()
    return data


def radio() -> bytes:
    """Two radio buttons « Madame » and « Monsieur », the first shown /Yes (a state its appearance
    does not have), the field valued /Madame; the flag raised."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 40), "Civilite", fontsize=11)
    parent = doc.get_new_xref()
    kids = []
    for i, (state, as_) in enumerate((("Madame", "Yes"), ("Monsieur", "Off"))):
        x = doc.get_new_xref()
        doc.update_object(x, f"<</Type/Annot/Subtype/Widget/P {page.xref} 0 R/F 4/Rect[{50 + 50 * i} 700 "
                             f"{70 + 50 * i} 720]/Parent {parent} 0 R/AS/{as_}"
                             f"/AP<</N<</{state} {_stream(doc, ON)} 0 R/Off {_stream(doc, OFF)} 0 R>>>>>>")
        kids.append(x)
    doc.update_object(parent, f"<</FT/Btn/Ff {1 << 15}/T(civilite)/V/Madame/Kids[{kids[0]} 0 R {kids[1]} 0 R]>>")
    doc.xref_set_key(page.xref, "Annots", f"[{kids[0]} 0 R {kids[1]} 0 R]")
    acro = doc.get_new_xref()
    doc.update_object(acro, f"<</Fields[{parent} 0 R]/NeedAppearances true>>")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm", f"{acro} 0 R")
    data = doc.tobytes()
    doc.close()
    return data


CASES = {
    "as_yes_apparence_on": lambda: box(("On",), "On", "Yes"),
    "as_yes_apparence_oui": lambda: box(("Oui",), "Yes", "Yes"),
    "deux_etats_coches": lambda: box(("A", "B"), "B", "B"),
    "radio_as_yes_apparence_madame": radio,
}
KEYS = ("name", "kind", "value", "on_state", "readonly", "no_appearance", "options")


def _listed(fields: list[dict]) -> list[dict]:
    return [{k: f.get(k) for k in KEYS} for f in fields]


@pytest.mark.parametrize("name", list(CASES))
def test_a_check_box_keeps_its_value_and_its_on_state_once_settled(name):
    data = CASES[name]()
    assert e43_pdfs.flag_of_bytes(data) is True  # precondition, read on the bytes
    with pymupdf.open(stream=data, filetype="pdf") as raw:
        as_it_is = _listed(overlay.list_fields(raw)["fields"])
    assert as_it_is and all(f["kind"] in ("checkbox", "radio") for f in as_it_is)
    assert not any(f.get("no_appearance") for f in as_it_is), "precondition: buttons with an on state, none inert"

    document.open_bytes(data, name="case.pdf")
    listed = _listed(overlay_routes.fields()["fields"])
    assert listed == as_it_is, f"{name}: the field listed changed with the settling"


def _after_writes(data: bytes, settled: bool) -> list:
    """In one world, after each write of the page into the first button (tick, then untick, then tick
    again): the list of fields, the /V and /AS written, and the image of the page."""
    document.close()
    seen = []
    with e43_pdfs.world(settled):
        document.open_bytes(data, name="case.pdf")
        first = overlay_routes.fields()["fields"][0]
        for value in (not first["value"], first["value"], not first["value"]):
            listed = overlay_routes.fields()
            overlay_routes.set_field({"page": 0, "xref": first["xref"], "value": value,
                                      "doc_token": listed["doc_token"]})
            with document.locked() as doc:
                written = [(doc.xref_get_key(x, "AS"), doc.xref_get_key(x, "V")) for x, *_ in doc[0].annot_xrefs()]
                parents = [doc.xref_get_key(x, "Parent") for x, *_ in doc[0].annot_xrefs()]
                parents = [doc.xref_get_key(int(p[1].split()[0]), "V") for p in parents if p[0] == "xref"]
            seen.append((_listed(overlay_routes.fields()["fields"]), written, parents, e43_pdfs.images()))
    return seen


@pytest.mark.parametrize("name", list(CASES))
def test_a_check_box_shows_and_writes_as_the_file_as_it_is_once_settled(name):
    data = CASES[name]()
    document.close()
    with e43_pdfs.world(False):
        document.open_bytes(data, name="case.pdf")
        images_before = e43_pdfs.images()
    document.close()
    document.open_bytes(data, name="case.pdf")
    assert e43_pdfs.images() == images_before, f"{name}: the page differs from the file as it is"
    before, after = _after_writes(data, False), _after_writes(data, True)
    for n, (b, a) in enumerate(zip(before, after)):
        assert a[0] == b[0], f"{name}, write {n}: the list of fields differs"
        assert a[1] == b[1] and a[2] == b[2], f"{name}, write {n}: the states written differ"
        assert a[3] == b[3], f"{name}, write {n}: the page differs from the file as it is"
