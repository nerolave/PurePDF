"""Step 43, fidelity pass of tour 4 (recipe 43, points 5 and 12): two text fields share one
indirect /MK dictionary, and « Préparer » changes the fill colour of one of them.

Defect: ``formprep.set_props`` writes /MK /BG into the /MK object of the widget « nom »
(``_dict_of`` resolves the indirect reference and writes in place). The widget « prenom » points to
that very object. On the file as it is the form carries /NeedAppearances true and MuPDF redraws
both fields at each load: « prenom » takes the new fill colour too. Once settled, the rule of the
step (``document._touched``) compares the dictionary of each widget and of its parents, where /MK
is only a reference that did not change: « prenom » is not touched, nobody redraws it, and it keeps
its former grey fill while « nom » turns green.

Expected (head of recipe 43, « mêmes images de page », points 5 and 12): after the change, the image
of the page is the one the same change gives on the file as it is (code of main, commit 91b7f71:
the same image as the world of reference, md5 abd10c1f; the settled world gives 83124690, probe
sonde_main.py of the validator).
"""

from __future__ import annotations

import hashlib

import pymupdf

from app.engine import document, formprep
from fixtures import e43_pdfs


def shared_mk_form() -> bytes:
    """Text fields « nom » and « prenom », filled, grey fill; one indirect /MK object for both;
    the flag raised."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 40), "MK partage", fontsize=11)
    for name, rect in (("nom", (50, 60, 300, 85)), ("prenom", (50, 100, 300, 125))):
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_name = name
        w.rect = pymupdf.Rect(rect)
        w.field_value = name.upper()
        w.border_color = (0, 0, 0)
        w.fill_color = (0.9, 0.9, 0.9)
        page.add_widget(w)
    widgets = {w.field_name: w.xref for w in page.widgets()}
    mk = doc.get_new_xref()
    doc.update_object(mk, doc.xref_get_key(widgets["nom"], "MK")[1])
    for xref in widgets.values():
        doc.xref_set_key(xref, "MK", f"{mk} 0 R")
    data = doc.tobytes()
    doc.close()
    return e43_pdfs.flagged(data)


def _md5(png: bytes) -> str:
    # the md5 of the PNG, not its bytes: pytest -v diffs two long bytes for minutes
    return hashlib.md5(png).hexdigest()


def _changed(settled: bool) -> tuple[bool | None, bool, str, str]:
    document.close()
    with e43_pdfs.world(settled):
        document.open_bytes(shared_mk_form(), name="mk_partage.pdf")
        with document.locked() as doc:
            flag = e43_pdfs.flag_of(doc)
            refs = {w.field_name: doc.xref_get_key(w.xref, "MK") for w in doc[0].widgets()}
        shared = refs["nom"][0] == "xref" and refs["nom"] == refs["prenom"]
        before = _md5(e43_pdfs.images()[0])
        with document.locked() as doc:
            field = [e for e in formprep.list_fields(doc)["fields"] if e["name"] == "nom"][0]
            args = formprep.check_props(doc, field["page"], field["xref"], {"fill_color": "#00ff00"})
            document.apply("formprep_props", lambda d: formprep.set_props(d, **args), label=args["label"])
        after = _md5(e43_pdfs.images()[0])
    document.close()
    return flag, shared, before, after


def test_a_fill_colour_written_in_a_shared_mk_shows_the_image_of_the_file_as_it_is():
    as_it_is_flag, as_it_is_shared, as_it_is_before, as_it_is = _changed(False)
    settled_flag, settled_shared, settled_before, settled = _changed(True)
    # preconditions, read apart: the file as it is carries the flag, the settled one not; the two
    # widgets point to one /MK object; both worlds show the same page before the change, and the
    # change shows on the file as it is
    assert as_it_is_flag is True and settled_flag is not True
    assert as_it_is_shared and settled_shared
    assert settled_before == as_it_is_before
    assert as_it_is != as_it_is_before
    assert settled == as_it_is, "the field « prenom » does not show the image of the file as it is"
