"""Step 43, fidelity pass of tour 3 (recipe 43, points 5 and 12): change the length of a comb field
in « Préparer ».

Defect: « maxlen » is not among the properties ``formprep.set_props`` redraws (``_DRAWN``), so the
change writes /MaxLen only. On the file as it is the form carries /NeedAppearances true and MuPDF
redraws the comb field at each load, one cell per character of the new /MaxLen. Once settled
(``document._freeze`` at the opening, flag lowered in memory; ``apply`` settles after an operation
only the widgets it added), nothing redraws it: the characters stay spaced for the former length.

Expected (head of recipe 43, « mêmes images de page, mêmes champs », points 5 and 12): the image of
the page after the change is the one the same change gives on the file as it is (code of main,
commit 91b7f71: same image, shown by the probe sonde_main.py of the validator).
"""

from __future__ import annotations

import hashlib

import pymupdf

from app.engine import document, formprep
from fixtures import e43_pdfs


def comb_form() -> bytes:
    """One comb text field « code » valued 12345, /MaxLen 5, the flag raised."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 40), "Champ en peigne", fontsize=11)
    w = pymupdf.Widget()
    w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    w.field_name = "code"
    w.rect = pymupdf.Rect(50, 60, 250, 85)
    w.field_value = "12345"
    w.text_maxlen = 5
    w.field_flags = pymupdf.PDF_TX_FIELD_IS_COMB
    w.border_color = (0, 0, 0)
    page.add_widget(w)
    data = doc.tobytes()
    doc.close()
    return e43_pdfs.flagged(data)


def _md5(png: bytes) -> str:
    # the md5 of the PNG, not its bytes: pytest -v diffs two long bytes for minutes
    return hashlib.md5(png).hexdigest()


def _changed(settled: bool) -> tuple[bool | None, str, str]:
    document.close()
    with e43_pdfs.world(settled):
        document.open_bytes(comb_form(), name="peigne.pdf")
        with document.locked() as doc:
            flag = e43_pdfs.flag_of(doc)
        before = _md5(e43_pdfs.images()[0])
        with document.locked() as doc:
            field = [e for e in formprep.list_fields(doc)["fields"] if e["name"] == "code"][0]
            args = formprep.check_props(doc, field["page"], field["xref"], {"maxlen": 10})
            document.apply("formprep_props", lambda d: formprep.set_props(d, **args), label=args["label"])
        after = _md5(e43_pdfs.images()[0])
    document.close()
    return flag, before, after


def test_a_comb_field_given_another_length_shows_the_image_of_the_file_as_it_is():
    as_it_is_flag, as_it_is_before, as_it_is = _changed(False)
    settled_flag, settled_before, settled = _changed(True)
    # preconditions, read apart: the file as it is carries the flag, the settled one not; both
    # worlds show the same page before the change, and the change shows on the file as it is
    assert as_it_is_flag is True and settled_flag is not True
    assert settled_before == as_it_is_before
    assert as_it_is != as_it_is_before
    assert settled == as_it_is, "the comb field does not show the image of the file as it is"
