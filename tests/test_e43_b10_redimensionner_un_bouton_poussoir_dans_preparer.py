"""Step 43, fidelity pass of tour 3 (recipe 43, points 5 and 12): resize a push button in « Préparer ».

Defect: a push button is « limited » in « Préparer » (``formprep.check_rect`` gives ``redraw``
False), so a resize only writes its /Rect. On the file as it is the form carries
/NeedAppearances true and MuPDF redraws the button at each load at its new size (frame and
caption « Envoyer » drawn anew). Once settled (``document._freeze`` at the opening, flag lowered
in memory, and ``apply`` settles after an operation only the widgets it added), nothing redraws
it: the appearance drawn at the opening is stretched into the new rectangle.

Expected (point 5, « redimensionner un champ dans Préparer »): the image of the page after the
resize is the one the same resize gives on the file as it is (code of main, commit 91b7f71: same
image, shown by the probe sonde_main.py of the validator).
"""

from __future__ import annotations

import hashlib

from app.engine import document, formprep
from fixtures import e08_formulaires_pdfs, e43_pdfs

FORM = e43_pdfs.flagged(e08_formulaires_pdfs.button_pdf())


def _resized(settled: bool) -> tuple[bool | None, bool, str]:
    document.close()
    with e43_pdfs.world(settled):
        document.open_bytes(FORM, name="bouton.pdf")
        with document.locked() as doc:
            flag = e43_pdfs.flag_of(doc)
            button = [e for e in formprep.list_fields(doc)["fields"] if e["kind"] == "button"][0]
            args = formprep.check_rect(doc, button["page"], button["xref"], [50, 120, 250, 180])
            document.apply("formprep_rect", lambda d: formprep.set_rect(d, **args),
                           label=formprep.sizes_label(args["name"], args["resized"]))
        # the md5 of the PNG, not its bytes: pytest -v diffs two long bytes for minutes
        image = hashlib.md5(e43_pdfs.images()[0]).hexdigest()
    document.close()
    return flag, args["redraw"], image


def test_a_push_button_resized_shows_the_image_of_the_file_as_it_is():
    as_it_is_flag, as_it_is_redraw, as_it_is = _resized(False)
    settled_flag, settled_redraw, settled = _resized(True)
    # preconditions, read apart: the file as it is carries the flag, the settled one not; the
    # resize of a push button is the one Préparer does without redrawing it, in both worlds
    assert as_it_is_flag is True and settled_flag is not True
    assert as_it_is_redraw is False and settled_redraw is False
    assert settled == as_it_is, "the push button resized does not show the image of the file as it is"
