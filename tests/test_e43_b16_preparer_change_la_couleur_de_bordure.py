"""Step 43, fidelity pass of tour 4 (recipe 43, points 5 and 12): « Préparer » changes the border
colour of a filled list box whose /AP and /MK are indirect objects.

Defect: ``formprep.set_props`` writes /MK /BC into the /MK object (in place, the reference in the
widget does not change), then ``formprep._redraw`` has MuPDF redraw the list and paints its lines
and the chosen one (``overlay._mark_list_selection``), the new /N written into the /AP object (in
place too). The dictionary of the widget is unchanged, so the rule of the step
(``document._touched``, a comparison of the widget and parent dictionaries where /AP and /MK are only
references) sees nothing touched and nobody redraws the list after the operation. On the file as it
is the form carries /NeedAppearances true and MuPDF redraws the list box at each load, empty once it
has a value (the symptom of B12, here reached through another gesture): the settled document shows
« Rouge », « Vert » on a blue band, « Bleu ».

Expected (head of recipe 43, « mêmes images de page », points 5 and 12): after the change, the image
of the page is the one the same change gives on the file as it is (code of main, commit 91b7f71:
the image of the world of reference, probe sonde_main.py of the validator).
"""

from __future__ import annotations

import hashlib

import pymupdf

from app.engine import document, formprep
from fixtures import e43_pdfs


def list_form() -> bytes:
    """A list box « couleur » (Rouge, Vert, Bleu) valued Vert, its /AP and /MK written as indirect
    objects; the flag raised."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 40), "Liste, AP et MK indirects", fontsize=11)
    w = pymupdf.Widget()
    w.field_type = pymupdf.PDF_WIDGET_TYPE_LISTBOX
    w.field_name = "couleur"
    w.rect = pymupdf.Rect(50, 150, 250, 210)
    w.choice_values = ["Rouge", "Vert", "Bleu"]
    w.field_value = "Vert"
    w.border_color = (0, 0, 0)
    page.add_widget(w)
    (xref,) = [w.xref for w in page.widgets()]
    for key in ("MK", "AP"):
        x = doc.get_new_xref()
        doc.update_object(x, doc.xref_get_key(xref, key)[1])
        doc.xref_set_key(xref, key, f"{x} 0 R")
    data = doc.tobytes()
    doc.close()
    return e43_pdfs.flagged(data)


def _md5(png: bytes) -> str:
    # the md5 of the PNG, not its bytes: pytest -v diffs two long bytes for minutes
    return hashlib.md5(png).hexdigest()


def _changed(settled: bool) -> tuple[bool | None, bool, str, str]:
    document.close()
    with e43_pdfs.world(settled):
        document.open_bytes(list_form(), name="liste_indirecte.pdf")
        with document.locked() as doc:
            flag = e43_pdfs.flag_of(doc)
            (w,) = [w for w in doc[0].widgets() if w.field_name == "couleur"]
            indirect = doc.xref_get_key(w.xref, "AP")[0] == "xref" and doc.xref_get_key(w.xref, "MK")[0] == "xref"
        before = _md5(e43_pdfs.images()[0])
        with document.locked() as doc:
            field = [e for e in formprep.list_fields(doc)["fields"] if e["name"] == "couleur"][0]
            args = formprep.check_props(doc, field["page"], field["xref"], {"border_color": "#ff0000"})
            document.apply("formprep_props", lambda d: formprep.set_props(d, **args), label=args["label"])
        after = _md5(e43_pdfs.images()[0])
    document.close()
    return flag, indirect, before, after


def test_a_list_box_given_a_border_colour_shows_the_image_of_the_file_as_it_is():
    as_it_is_flag, as_it_is_indirect, as_it_is_before, as_it_is = _changed(False)
    settled_flag, settled_indirect, settled_before, settled = _changed(True)
    # preconditions, read apart: the file as it is carries the flag, the settled one not; /AP and
    # /MK are indirect; both worlds show the same page before the change
    assert as_it_is_flag is True and settled_flag is not True
    assert as_it_is_indirect and settled_indirect
    assert settled_before == as_it_is_before
    assert settled == as_it_is, "the list box does not show the image of the file as it is"
