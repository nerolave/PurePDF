"""Step 43, fidelity pass (recipe 43, head and points 3, 5 and 12): pages of another form inserted
into a settled form keep the appearances of their file, where the file as it is redraws them.

Defect: a form that carries /NeedAppearances true is settled at the opening, its flag lowered in
memory. « Insérer » (``pages.insert``, same for « Fusionner ») then copies the pages of another
PDF form into it: the fields brought in keep the appearances written in their own file. On the
file as it is (the code of before step 43), the open document still carries the flag, so MuPDF
redraws these fields too at each load of the page: the page inserted shows another image.

Expected (recipe, head: « Rien de ce que l'humain voit ne change : mêmes images de page »): the
page inserted shows the image the same insertion gives on the file as it is.

« The file as it is » here is MuPDF itself on the same bytes, the flag left raised, and the same
``insert_pdf`` the engine calls: what the code of before step 43 renders, no engine involved.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, pages
from fixtures import e08_formulaires_pdfs, e43_pdfs

TARGET = e43_pdfs.flagged(e08_formulaires_pdfs.kinds_pdf())  # one page, every kind of field


def _stream(doc: pymupdf.Document, content: bytes) -> int:
    xref = doc.get_new_xref()
    doc.update_object(xref, "<</Type/XObject/Subtype/Form/BBox[0 0 250 20]"
                            "/Resources<</Font<</Helv<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>>>>>>>")
    doc.update_stream(xref, content)
    return xref


def other_form() -> bytes:
    """A form of another program, without the flag: three text fields whose appearance is not
    the one MuPDF draws (a red box and the word ORIGINE in blue, where MuPDF writes the value)."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 40), "Formulaire d'un autre logiciel", fontsize=11)
    widgets = []
    for i in range(3):
        y0 = 760 - 40 * i
        ap = _stream(doc, b"q 1 0 0 rg 0 0 250 20 re f Q BT /Helv 14 Tf 0 0 1 rg 2 4 Td (ORIGINE) Tj ET")
        xref = doc.get_new_xref()
        doc.update_object(xref, f"<</Type/Annot/Subtype/Widget/Rect[50 {y0} 300 {y0 + 20}]/P {page.xref} 0 R"
                                f"/F 4/FT/Tx/T(autre{i})/V(Valeur {i})/DA(/Helv 10 Tf 0 g)/AP<</N {ap} 0 R>>>>")
        widgets.append(xref)
    refs = " ".join(f"{x} 0 R" for x in widgets)
    doc.xref_set_key(page.xref, "Annots", f"[{refs}]")
    helv = doc.get_new_xref()
    doc.update_object(helv, "<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>")
    acro = doc.get_new_xref()
    doc.update_object(acro, f"<</Fields[{refs}]/DR<</Font<</Helv {helv} 0 R>>>>/DA(/Helv 0 Tf 0 g)>>")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm", f"{acro} 0 R")
    data = doc.tobytes()
    doc.close()
    return data


def _samples(png: bytes) -> bytes:
    return pymupdf.Pixmap(png).samples


def _as_it_is(source: bytes) -> list[bytes]:
    """The pages of the file as it is after the same insertion after page 0."""
    with pymupdf.open(stream=TARGET, filetype="pdf") as doc, pymupdf.open(stream=source, filetype="pdf") as src:
        doc.insert_pdf(src, start_at=1)
        return [doc[i].get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False).samples for i in range(doc.page_count)]


def test_pages_of_another_form_inserted_into_a_settled_form_show_the_image_of_the_file_as_it_is():
    source = other_form()
    # preconditions, read on the bytes: the target carries the flag, the source does not, and its
    # fields carry an appearance that MuPDF does not draw (the flag would change their image)
    assert e43_pdfs.flag_of_bytes(TARGET) is True
    assert e43_pdfs.flag_of_bytes(source) is None
    with pymupdf.open(stream=source, filetype="pdf") as raw:
        drawn = raw[0].get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False).samples
        e43_pdfs._mu.pdf_dict_put_bool(e43_pdfs._form(raw), e43_pdfs._mu.pdf_new_name("NeedAppearances"), 1)
        reflagged = pymupdf.open(stream=raw.tobytes(), filetype="pdf")
        redrawn = reflagged[0].get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False).samples
        reflagged.close()
    assert drawn != redrawn, "precondition: MuPDF draws these fields otherwise than their file"

    expected = _as_it_is(source)
    document.open_bytes(TARGET, name="formulaire.pdf")
    pages.insert([(source, "autre.pdf")], None, 0)
    shown = [_samples(document.render_png(i, 2)) for i in range(document.info()["page_count"])]
    assert len(shown) == len(expected) == 2
    differing = [i for i, (a, b) in enumerate(zip(expected, shown)) if a != b]
    assert not differing, f"pages {differing} differ from the file as it is after the insertion"


def _as_it_is_after(source: bytes, at: int | None) -> list[bytes]:
    """The pages of the file as it is after the insertion of ``source`` at ``at`` (None: at the end)."""
    with pymupdf.open(stream=TARGET, filetype="pdf") as doc, pymupdf.open(stream=source, filetype="pdf") as src:
        doc.insert_pdf(src, start_at=doc.page_count if at is None else at)
        return [doc[i].get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False).samples for i in range(doc.page_count)]


GESTURES = {
    # the same category (a field that enters the open document without being settled), its other ways in
    "fusionner": (None, lambda source: pages.merge([(source, "autre.pdf")], None), False),
    "inserer_annuler_retablir": (1, lambda source: pages.insert([(source, "autre.pdf")], None, 0), True),
    "inserer_puis_tourner": (1, lambda source: (pages.insert([(source, "autre.pdf")], None, 0),
                                                pages.rotate([1], 90)), False),
}


@pytest.mark.parametrize("gesture", list(GESTURES))
def test_fields_brought_by_another_gesture_show_the_image_of_the_file_as_it_is(gesture):
    at, act, undo_redo = GESTURES[gesture]
    source = other_form()
    expected = _as_it_is_after(source, at)
    if gesture == "inserer_puis_tourner":
        with pymupdf.open(stream=TARGET, filetype="pdf") as doc, pymupdf.open(stream=source, filetype="pdf") as src:
            doc.insert_pdf(src, start_at=1)
            doc[1].set_rotation(90)
            expected = [doc[i].get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False).samples
                        for i in range(doc.page_count)]
    document.open_bytes(TARGET, name="formulaire.pdf")
    act(source)
    if undo_redo:
        document.undo()
        document.redo()
    with document.locked() as doc:
        assert e43_pdfs.flag_of(doc) is False, "the open document is no longer settled"
    shown = [_samples(document.render_png(i, 2)) for i in range(document.info()["page_count"])]
    assert len(shown) == len(expected) == 2
    differing = [i for i, (a, b) in enumerate(zip(expected, shown)) if a != b]
    assert not differing, f"{gesture}: pages {differing} differ from the file as it is"
