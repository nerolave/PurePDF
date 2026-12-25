"""Step 99-remplir, the engine: « Non » of the presentation takes the annotations back and keeps what was
filled meanwhile, and the page is told what the rights of the file allow."""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import annoter, cocher, document, textlayer
from app.routes import remplir
from fixtures import e88_pdfs
from test_e88_moteur import boxes, items, opened, rev
from test_notes_moteur import note, one, passage, reader


def filled() -> None:
    """What « Remplir » does between two annotations: a tick and a text, by their own steps."""
    with document.locked():
        document.apply("tick_boxes", lambda d: cocher.write_marks(d, 0, [{"x": 300, "y": 300, "side": 10, "mark": "coche"}]),
                       label="Cochage")
    textlayer.add({"page": 0, "x": 72, "y": 250, "text": "Camille Durand", "font": "helv", "size": 12, "color": "#000000"})


def shot(*idents) -> list:
    return [{k: v for k, v in one(i).items() if k != "modified"} for i in idents]


def drawn() -> int:
    return len(document._s.doc[0].get_drawings())


@pytest.mark.parametrize("change", ["colour", "removal", "new"])
@pytest.mark.parametrize("inline", [
    "<</Type/Annot/Subtype/Link/Rect[10 10 50 50]/Border[0 0 0]/A<</S/URI/URI(https://exemple.test)>>>>",
    "<</Type/Annot/Subtype/Square/Rect[10 10 50 50]/C[1 0 0]/Contents(carre)>>",
    "<</Type/Annot/Subtype/FooBar/Rect[10 10 50 50]>>"])
def test_no_leaves_what_is_written_in_the_list_of_the_page(inline, change):
    """Review of 2026-12-25: a link or an annotation written in /Annots itself, without a number, was
    lost by « Non », or made it fail."""
    doc = pymupdf.open("pdf", e88_pdfs.lesson_pdf())
    page = doc[0]
    page.add_highlight_annot(page.search_for("ventricule")[0]).set_info(content="Avant", title="Camille")
    page.add_text_annot((300, 300), "Après").set_info(title="Camille")
    doc.xref_set_key(page.xref, "Annots", doc.xref_get_key(page.xref, "Annots")[1][:-1] + " " + inline + "]")
    opened(doc.tobytes())
    mine = next(it for it in items() if it["kind"] == "highlight")
    before, names = shot(mine["id"]), [it["text"] for it in items()]
    mark = annoter.mark()
    if change == "colour":
        annoter.change(mine["id"], rev(), color="green")
    elif change == "removal":
        annoter.remove([mine["id"]], rev())
    else:
        annoter.highlight(boxes("sang"), "green", rev())
    filled()
    annoter.drop(mark, rev())
    file = reader()
    assert inline.split("/Rect")[0].split("/")[-1] in file.xref_get_key(file[0].xref, "Annots")[1]
    assert shot(mine["id"]) == before and [it["text"] for it in items()] == names
    assert "Camille Durand" in file[0].get_text()


def test_no_gives_back_the_comments_and_keeps_what_was_filled():
    opened(e88_pdfs.lesson_pdf(2))
    kept, moved, gone = passage("ventricule", "Nora"), note("À déplacer", "Camille"), note("À supprimer", "Camille", y=200)
    before, marks = shot(kept, moved, gone), drawn()
    mark = annoter.mark()
    annoter.paint("Nora", "fuchsia", rev())
    filled()
    annoter.place(moved, "left", 40, rev())
    annoter.change(moved, rev(), text="Autre texte")
    annoter.level(kept, "important", rev())
    annoter.remove([gone], rev())
    note("Faite pendant", "Nora", y=280)
    annoter.highlight(boxes("sang"), "green", rev())
    assert annoter.since(mark)["changed"] and len(annoter.since(mark)["ids"]) == 2
    annoter.drop(mark, rev())
    assert shot(kept, moved, gone) == before
    assert len(items()) == 3
    file = reader()
    assert "Camille Durand" in file[0].get_text() and drawn() == marks + 1
    # drawn as before too, not only described as before
    assert one(kept)["color"] == before[0]["color"]
    # one step, that « Annuler » takes back
    document.undo()
    assert len(items()) == 4 and one(kept)["level"] == "important"


def test_what_is_put_back_is_drawn_as_before():
    opened(e88_pdfs.lesson_pdf())
    passage("ventricule", "Nora")
    note("Une bulle", "Camille")
    before = document._s.doc[0].get_pixmap(dpi=100).samples
    mark = annoter.mark()
    annoter.paint("Nora", "orange", rev())
    annoter.paint("Camille", "slate", rev())
    with document.locked():   # a step of another kind that draws nothing
        document.apply("tick_boxes", lambda d: d.set_metadata({"title": "x"}), label="Autre")
    assert document._s.doc[0].get_pixmap(dpi=100).samples != before
    annoter.drop(mark, rev())
    assert reader()[0].get_pixmap(dpi=100).samples == before


def test_filled_alone_is_no_annotation():
    opened(e88_pdfs.lesson_pdf())
    note()
    mark = annoter.mark()
    filled()
    assert annoter.since(mark) == {"ids": [], "changed": False, "steps": 2}
    document.undo()
    assert annoter.since(mark)["steps"] == 1
    document.redo()
    revision = rev()
    annoter.drop(mark, revision)
    assert rev() == revision, "nothing to take back, nothing done"


def test_the_fields_and_the_links_of_the_page_are_never_put_back():
    doc = pymupdf.open("pdf", e88_pdfs.lesson_pdf())
    w = pymupdf.Widget()
    w.field_name, w.field_type, w.rect, w.field_value = "nom", pymupdf.PDF_WIDGET_TYPE_TEXT, pymupdf.Rect(72, 600, 300, 620), ""
    doc[0].add_widget(w)
    opened(doc.tobytes())
    ident = note("Avant")
    mark = annoter.mark()
    annoter.level(ident, "done", rev())

    def write(d):
        for widget in d[0].widgets():
            widget.field_value = "Camille"
            widget.update()
    with document.locked():
        document.apply("fill_field", write, label="Remplissage")
    annoter.remove([ident], rev())
    annoter.drop(mark, rev())
    assert one(ident)["level"] == ""
    assert [w.field_value for w in reader()[0].widgets()] == ["Camille"]


@pytest.mark.parametrize("rights,fields,page", [
    (pymupdf.PDF_PERM_PRINT, False, False), (pymupdf.PDF_PERM_FORM, True, False),
    (pymupdf.PDF_PERM_MODIFY, True, True), (pymupdf.PDF_PERM_ANNOTATE, True, False)])
def test_the_rights_of_the_file_are_told(rights, fields, page):
    doc = pymupdf.open("pdf", e88_pdfs.lesson_pdf())
    opened(doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="proprietaire", permissions=rights))
    assert remplir.rights() == {"fields": fields, "page": page}
