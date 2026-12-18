"""Step 43, the category of B10 to B16 (tour 5): an operation writes, in place, an object a widget
reaches (an indirect /DA, /BS, /V or /Opt, an /MK shared by two fields, a /DA of a field above the
widget, the common /DA of /AcroForm), the dictionary of the widget left as it was.

On the file as it is the form carries /NeedAppearances true and MuPDF redraws every widget at each
load from what it reads then: the change shows. Once settled, the rule of ``document._touched`` must
see it too: what it compares for a widget is every object MuPDF reads to redraw it, resolved, and an
object shared by several widgets, or the common entries of /AcroForm, have all of them redrawn.

Each case plays the same gesture in both worlds (``e43_pdfs.world``) and compares the image of the
page with the one of the file as it is; the preconditions say the change shows on the file as it is.
"""

from __future__ import annotations

import hashlib

import pymupdf
import pytest

from app.engine import document
from fixtures import e43_pdfs


def _text_field(page, name: str, rect, value: str):
    w = pymupdf.Widget()
    w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    w.field_name = name
    w.rect = pymupdf.Rect(rect)
    w.field_value = value
    w.border_color = (0, 0, 0)
    w.fill_color = (0.9, 0.9, 0.9)
    page.add_widget(w)


def _indirect(doc, xref: int, key: str, text: str | None = None) -> int:
    """Move the entry ``key`` of the object ``xref`` (or ``text``) into an object of its own."""
    x = doc.get_new_xref()
    doc.update_object(x, text if text is not None else doc.xref_get_key(xref, key)[1])
    doc.xref_set_key(xref, key, f"{x} 0 R")
    return x


def _form(build) -> tuple[bytes, dict]:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 40), "Objets atteints", fontsize=11)
    _text_field(page, "nom", (50, 60, 300, 85), "NOM")
    _text_field(page, "prenom", (50, 100, 300, 125), "PRENOM")
    widgets = {w.field_name: w.xref for w in page.widgets()}
    found = build(doc, widgets)
    data = doc.tobytes()
    doc.close()
    return e43_pdfs.flagged(data), found


def _da_indirect(doc, widgets):
    return {"obj": _indirect(doc, widgets["nom"], "DA")}


def _bs_indirect(doc, widgets):
    doc.xref_set_key(widgets["nom"], "BS", "<</W 1/S/S>>")
    return {"obj": _indirect(doc, widgets["nom"], "BS")}


def _v_indirect(doc, widgets):
    return {"obj": _indirect(doc, widgets["nom"], "V", "(NOM)")}


def _mk_shared(doc, widgets):
    mk = _indirect(doc, widgets["nom"], "MK")
    doc.xref_set_key(widgets["prenom"], "MK", f"{mk} 0 R")
    return {"obj": mk}


def _parent(doc, xref: int) -> int:
    """The field above the widget ``xref`` (PyMuPDF writes /T, /FT, /DA and /V there)."""
    kind, value = doc.xref_get_key(xref, "Parent")
    assert kind == "xref", "PyMuPDF wrote the widget without a field above it"
    return int(value.split()[0])


def _da_of_parent(doc, widgets):
    """The /DA of the field « nom » (above its widget) written as an object."""
    return {"obj": _indirect(doc, _parent(doc, widgets["nom"]), "DA")}


def _da_of_form(doc, widgets):
    """Both fields inherit the /DA of /AcroForm (theirs taken out)."""
    parents = [_parent(doc, x) for x in widgets.values()]
    da = doc.xref_get_key(parents[0], "DA")[1]
    for p in parents:
        doc.xref_set_key(p, "DA", "null")
    _set_form_da(doc, da.strip("()"))
    assert doc.xref_get_key(doc.pdf_catalog(), "AcroForm/DA")[0] == "string"
    return {}


def _set_form_da(doc, text: str) -> None:
    """Write the common /DA of /AcroForm (a direct dictionary of the catalog here)."""
    mu = pymupdf.mupdf
    form = mu.pdf_dict_getp(mu.pdf_trailer(pymupdf._as_pdf_document(doc)), "Root/AcroForm")
    mu.pdf_dict_put(form, mu.pdf_new_name("DA"), mu.pdf_new_text_string(text))


def _change_obj(text: str):
    def change(doc, found):
        doc.update_object(found["obj"], text)
    return change


def _change_form_da(doc, found):
    _set_form_da(doc, "/Helv 14 Tf 1 0 0 rg")


CASES = {
    "da_indirect": (_da_indirect, _change_obj("(/Helv 14 Tf 1 0 0 rg)")),
    "bs_indirect": (_bs_indirect, _change_obj("<</W 4/S/D/D[3 2]>>")),
    "v_indirect": (_v_indirect, _change_obj("(DUPONT)")),
    "mk_partage_bordure": (_mk_shared, _change_obj("<</BC[1 0 0]/BG[0 1 0]>>")),
    "da_du_parent": (_da_of_parent, _change_obj("(/Helv 14 Tf 1 0 0 rg)")),
    "da_de_l_acroform": (_da_of_form, _change_form_da),
}


def _md5(png: bytes) -> str:
    return hashlib.md5(png).hexdigest()


def _played(settled: bool, data: bytes, found: dict, change) -> tuple[bool | None, str, str]:
    document.close()
    with e43_pdfs.world(settled):
        document.open_bytes(data, name="objets_atteints.pdf")
        with document.locked() as doc:
            flag = e43_pdfs.flag_of(doc)
        before = _md5(e43_pdfs.images()[0])
        document.apply("change", lambda d: change(d, found))
        after = _md5(e43_pdfs.images()[0])
    document.close()
    return flag, before, after


@pytest.mark.parametrize("case", sorted(CASES))
def test_an_object_a_widget_reaches_written_in_place_shows_the_image_of_the_file_as_it_is(case):
    build, change = CASES[case]
    data, found = _form(build)
    as_it_is_flag, as_it_is_before, as_it_is = _played(False, data, found, change)
    settled_flag, settled_before, settled = _played(True, data, found, change)
    # preconditions, read apart: the flag in each world, the same page before, a change that shows
    assert as_it_is_flag is True and settled_flag is not True
    assert settled_before == as_it_is_before
    assert as_it_is != as_it_is_before, "the change does not show on the file as it is"
    assert settled == as_it_is, f"{case}: the page does not show the image of the file as it is"


def test_a_shared_object_written_twice_shows_the_image_of_the_file_as_it_is_each_time():
    """The second operation reads what the first one left watched (``_retake``): the shared /MK
    written again, then the /DA of /AcroForm, each time both fields show the file as it is."""
    changes = [_change_obj("<</BC[1 0 0]/BG[0 1 0]>>"), _change_obj("<</BC[0 0 1]/BG[1 1 0]>>"),
               _change_form_da]
    data, found = _form(lambda doc, widgets: {**_da_of_form(doc, widgets), **_mk_shared(doc, widgets)})
    seen = {}
    for settled in (False, True):
        document.close()
        with e43_pdfs.world(settled):
            document.open_bytes(data, name="objets_atteints.pdf")
            shown = []
            for change in changes:
                document.apply("change", lambda d, c=change: c(d, found))
                shown.append(_md5(e43_pdfs.images()[0]))
        document.close()
        seen[settled] = shown
    assert len(set(seen[False])) == len(changes), "each change shows on the file as it is"
    assert seen[True] == seen[False]
