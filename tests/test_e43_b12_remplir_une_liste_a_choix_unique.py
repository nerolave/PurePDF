"""Step 43, fidelity pass of tour 3 (recipe 43, points 5 and 12): fill a list box of a single choice.

Defect: a list box whose /Ff has no multiple choice bit is filled by one string (``overlay.set_field``,
path of a plain value: ``Widget.update`` then ``_mark_list_selection``). On the file as it is the form
carries /NeedAppearances true and MuPDF redraws the list box at each load: it shows empty, no line
chosen painted. Once settled (flag lowered in memory, ``apply`` settles after an operation only the
widgets it added), the appearance painted by the fill stays: its three choices, « Vert » on blue.

Neighbour of the gap declared for a list of several choices (« liste à choix multiples », strict
xfail of ``tests/test_e43_gestes.py``), but distinct: here the list box takes a single choice, its
/Ff is 0, and the value goes by the path of a string, not of a list.

Expected (point 5, « remplir ... une liste »): the image of the page after the fill is the one the
same fill gives on the file as it is (code of main, commit 91b7f71: same image as the world of
reference, shown by the probe sonde_liste.py of the validator).
"""

from __future__ import annotations

import hashlib

from app.engine import document, overlay
from fixtures import e03_pdfs, e43_pdfs

FORM = e43_pdfs.flagged(e03_pdfs.form_pdf())  # « couleur » on page 1: Rouge, Vert, Bleu, /Ff 0


def _filled(settled: bool) -> tuple[bool | None, bool, str]:
    document.close()
    with e43_pdfs.world(settled):
        document.open_bytes(FORM, name="formulaire.pdf")
        with document.locked() as doc:
            flag = e43_pdfs.flag_of(doc)
            field = [f for f in overlay.list_fields(doc)["fields"] if f["name"] == "couleur"][0]
            widget = [w for w in doc[field["page"]].widgets() if w.xref == field["xref"]][0]
            single = field["kind"] == "listbox" and not widget.field_flags & (1 << 21)
            args = overlay.check_field(doc, field["page"], field["xref"], "Vert")
            document.apply("set_field", lambda d: overlay.set_field(d, **args), label="Remplissage d'un champ")
        # the md5 of the PNG, not its bytes: pytest -v diffs two long bytes for minutes
        image = hashlib.md5(e43_pdfs.images()[field["page"]]).hexdigest()
    document.close()
    return flag, single, image


def test_a_single_choice_list_box_filled_shows_the_image_of_the_file_as_it_is():
    as_it_is_flag, as_it_is_single, as_it_is = _filled(False)
    settled_flag, settled_single, settled = _filled(True)
    # preconditions, read apart: the file as it is carries the flag, the settled one not; the
    # field is a list box of a single choice in both worlds
    assert as_it_is_flag is True and settled_flag is not True
    assert as_it_is_single and settled_single
    assert settled == as_it_is, "the list box filled does not show the image of the file as it is"
