"""Step 43, fidelity pass (recipe 43, points 2, 3 and 12): an inert button that carries an appearance
keeps it once the form is settled, where the file as it is redraws it.

Defect: « un bouton inerte » (no on state in its normal appearance, step 08 B16) is left out of the
settling (``document._inert``), then the flag is lowered. When such a button carries an appearance
all the same (a single stream as /AP /N, or a dictionary with /Off alone, the on state kept in /D),
the file as it is, flag raised, has MuPDF redraw it at each load (a check mark for a box whose /V
is /Yes, nothing for one that is off); the settled document shows the stream of the file instead.
A box drawn unchecked in its file and valued /Yes then shows checked on the file as it is and
unchecked once settled. The five cases of ``test_e08_b16`` have no appearance at all, which MuPDF
draws the same with or without the flag: this case is not among them.

Expected (point 2): « Les boutons inertes ne sont pas figés : ils restent listés inertes,
l'écriture y reste refusée, et leur image ne change pas » ; point 3, the image of each page is the
one of the file as it is, to the pixel.

« The file as it is » here is MuPDF on the same bytes, the flag left raised: what the code of
before step 43 renders.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, overlay
from app.routes import overlay as overlay_routes
from fixtures import e43_pdfs

UNCHECKED = b"q 0 0 0 RG 1 w 0.5 0.5 19 19 re S Q"  # an empty square, the look of a box left off
BLUE = b"q 0 0 1 rg 0 0 20 20 re f Q"


def _stream(doc: pymupdf.Document, content: bytes) -> int:
    xref = doc.get_new_xref()
    doc.update_object(xref, "<</Type/XObject/Subtype/Form/BBox[0 0 20 20]>>")
    doc.update_stream(xref, content)
    return xref


def _form(kids) -> bytes:
    """One page; ``kids(doc, page)`` gives (widgets of the page, fields); the flag raised."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 40), "Boutons sans etat coche", fontsize=11)
    widgets, fields = kids(doc, page)
    doc.xref_set_key(page.xref, "Annots", "[" + " ".join(f"{x} 0 R" for x in widgets) + "]")
    acro = doc.get_new_xref()
    doc.update_object(acro, "<</Fields[" + " ".join(f"{x} 0 R" for x in fields) + "]/NeedAppearances true>>")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm", f"{acro} 0 R")
    data = doc.tobytes()
    doc.close()
    return data


def box_with_one_stream() -> bytes:
    """A check box valued /Yes whose /AP /N is a single stream, drawn unchecked."""
    def kids(doc, page):
        ap = _stream(doc, UNCHECKED)
        x = doc.get_new_xref()
        doc.update_object(x, f"<</Type/Annot/Subtype/Widget/P {page.xref} 0 R/F 4/Rect[50 700 70 720]/FT/Btn"
                             f"/T(accord)/V/Yes/AS/Yes/AP<</N {ap} 0 R>>>>")
        return [x], [x]
    return _form(kids)


def box_off_only() -> bytes:
    """A check box off whose /AP /N holds /Off alone (a blue square), its on state in /D only."""
    def kids(doc, page):
        off = _stream(doc, BLUE)
        down = _stream(doc, UNCHECKED)
        x = doc.get_new_xref()
        doc.update_object(x, f"<</Type/Annot/Subtype/Widget/P {page.xref} 0 R/F 4/Rect[50 700 70 720]/FT/Btn"
                             f"/T(accord)/V/Off/AS/Off/AP<</N<</Off {off} 0 R>>/D<</Oui {down} 0 R/Off {off} 0 R>>>>>>")
        return [x], [x]
    return _form(kids)


def radio_with_one_stream_kid() -> bytes:
    """A radio group of two buttons: the first with its states (/A on), the second off, whose
    /AP /N is a single stream (a blue square)."""
    def kids(doc, page):
        on = _stream(doc, b"q 0 0 0 rg 10 10 5 0 360 re f Q")
        off = _stream(doc, UNCHECKED)
        single = _stream(doc, BLUE)
        parent, k1, k2 = doc.get_new_xref(), doc.get_new_xref(), doc.get_new_xref()
        doc.update_object(k1, f"<</Type/Annot/Subtype/Widget/P {page.xref} 0 R/F 4/Rect[50 700 70 720]"
                              f"/Parent {parent} 0 R/AS/A/AP<</N<</A {on} 0 R/Off {off} 0 R>>>>>>")
        doc.update_object(k2, f"<</Type/Annot/Subtype/Widget/P {page.xref} 0 R/F 4/Rect[100 700 120 720]"
                              f"/Parent {parent} 0 R/AS/Off/AP<</N {single} 0 R>>>>")
        doc.update_object(parent, f"<</FT/Btn/Ff {1 << 15}/T(choix)/V/A/Kids[{k1} 0 R {k2} 0 R]>>")
        return [k1, k2], [parent]
    return _form(kids)


CASES = {"case_un_seul_flux": box_with_one_stream, "case_off_seul": box_off_only,
         "radio_un_bouton_a_un_seul_flux": radio_with_one_stream_kid}


def _pixels(doc: pymupdf.Document) -> bytes:
    return doc[0].get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False).samples


@pytest.mark.parametrize("name", list(CASES))
def test_an_inert_button_with_an_appearance_shows_the_image_of_the_file_as_it_is(name):
    data = CASES[name]()
    # preconditions, read on the bytes: the flag is raised, and it changes the image of the page
    # (MuPDF redraws the button, which the stream of the file draws otherwise)
    assert e43_pdfs.flag_of_bytes(data) is True
    with pymupdf.open(stream=data, filetype="pdf") as raw:
        as_it_is = _pixels(raw)
        e43_pdfs._mu.pdf_dict_put_bool(e43_pdfs._form(raw), e43_pdfs._mu.pdf_new_name("NeedAppearances"), 0)
        with pymupdf.open(stream=raw.tobytes(), filetype="pdf") as lowered:
            assert _pixels(lowered) != as_it_is, "precondition: the flag changes the image of the button"

    document.open_bytes(data, name="boutons.pdf")
    listed = overlay_routes.fields()["fields"]
    assert any(f.get("no_appearance") and f["readonly"] for f in listed), "precondition: an inert button"
    shown = pymupdf.Pixmap(document.render_png(0, 2)).samples
    same = shown == as_it_is
    assert same, f"{name}: the page differs from the file as it is"


def _read(data: bytes, settled: bool) -> dict:
    """In one world, what the editor reads of the buttons: the list of fields, the refusal of a write
    into each inert one, the image of the page, and the states written in each widget."""
    document.close()
    with e43_pdfs.world(settled):
        document.open_bytes(data, name="boutons.pdf")
        listed = overlay_routes.fields()
        refused = []
        for f in listed["fields"]:
            if f.get("no_appearance"):
                with pytest.raises(document.DocumentError) as err:
                    overlay_routes.set_field({"page": 0, "xref": f["xref"], "value": True,
                                              "doc_token": listed["doc_token"]})
                refused.append(err.value.code)
        with document.locked() as doc:
            states = [(doc.xref_get_key(x, "AS"), doc.xref_get_key(x, "V"),
                       overlay._on_states(pymupdf.mupdf.pdf_new_indirect(pymupdf._as_pdf_document(doc), x, 0)) != [])
                      for x, *_ in doc[0].annot_xrefs()]
        return {"fields": listed["fields"], "refused": refused, "states": states, "images": e43_pdfs.images()}


@pytest.mark.parametrize("name", list(CASES))
def test_an_inert_button_with_an_appearance_stays_inert_once_settled(name):
    data = CASES[name]()
    before, after = _read(data, False), _read(data, True)
    assert before["refused"] and set(before["refused"]) == {"field_no_appearance"}, "precondition: inert"
    for key in ("fields", "refused", "states", "images"):
        assert after[key] == before[key], f"{name}: {key} changed with the settling"
