"""Step 43, fidelity pass (recipe 43, points 5 and 12): after « créer un champ » in « Préparer »,
then « annuler » and « rétablir », the fields of a settled form keep the appearance MuPDF drew,
where the file as it is shows again the appearances of its file.

Defect: creating a field goes through PyMuPDF ``Page.add_widget``, which lowers /NeedAppearances
(``need_appearances(False)``). On the file as it is (code of before step 43), every field of the
form then shows from the next load of its page the appearance written in the file; on the settled
document it shows the appearance MuPDF drew at the opening. On the form of the human (ReportLab,
27 pages), 11 pages differ right after the creation, and after undo then redo (probe of the pass).
Not a gap declared: the declared ones are the filled list box and ``Document.select`` (move,
delete, extract), which drops /AcroForm; here /AcroForm stays, PyMuPDF lowers the flag in it.

Expected (point 5): after « créer un champ » and after « annuler puis rétablir », the image of each
page is the one the same gestures give on the file as it is.

« The file as it is » here is MuPDF on the same bytes, the flag left raised, the field created by
the same ``formprep.create`` the route calls, then read back from its bytes as « rétablir » does.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, formprep
from app.routes import formprep as formprep_routes
from app.routes import overlay as overlay_routes
from fixtures import e43_pdfs

RECT = [300, 400, 500, 420]


def _stream(doc: pymupdf.Document, content: bytes) -> int:
    xref = doc.get_new_xref()
    doc.update_object(xref, "<</Type/XObject/Subtype/Form/BBox[0 0 250 20]"
                            "/Resources<</Font<</Helv<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>>>>>>>")
    doc.update_stream(xref, content)
    return xref


def foreign_form() -> bytes:
    """Two pages of text fields whose appearance is not the one MuPDF draws (a red box and the
    word ORIGINE in blue, where MuPDF writes the value), the flag raised: the way another program
    (ReportLab for the form of the human) writes a form that asks to be redrawn."""
    doc = pymupdf.open()
    widgets = []
    for n in range(2):
        page = doc.new_page(width=595, height=842)
        page.insert_text((50, 40), f"Formulaire d'un autre logiciel, page {n + 1}", fontsize=11)
        mine = []
        for i in range(3):
            y0 = 760 - 40 * i
            ap = _stream(doc, b"q 1 0 0 rg 0 0 250 20 re f Q BT /Helv 14 Tf 0 0 1 rg 2 4 Td (ORIGINE) Tj ET")
            xref = doc.get_new_xref()
            doc.update_object(xref, f"<</Type/Annot/Subtype/Widget/Rect[50 {y0} 300 {y0 + 20}]/P {page.xref} 0 R"
                                    f"/F 4/FT/Tx/T(p{n}c{i})/V(Valeur {n} {i})/DA(/Helv 10 Tf 0 g)"
                                    f"/AP<</N {ap} 0 R>>>>")
            mine.append(xref)
        doc.xref_set_key(page.xref, "Annots", "[" + " ".join(f"{x} 0 R" for x in mine) + "]")
        widgets += mine
    helv = doc.get_new_xref()
    doc.update_object(helv, "<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>")
    acro = doc.get_new_xref()
    doc.update_object(acro, "<</Fields[" + " ".join(f"{x} 0 R" for x in widgets) + "]"
                            f"/DR<</Font<</Helv {helv} 0 R>>>>/DA(/Helv 0 Tf 0 g)/NeedAppearances true>>")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm", f"{acro} 0 R")
    data = doc.tobytes()
    doc.close()
    return data


def _images(doc: pymupdf.Document) -> list[bytes]:
    return [doc[i].get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False).samples for i in range(doc.page_count)]


def _as_it_is(data: bytes) -> list[bytes]:
    """The pages of the file as it is after the creation, read back from its bytes (« rétablir »)."""
    with pymupdf.open(stream=data, filetype="pdf") as raw:
        args = formprep.check_create(raw, 0, "text", RECT)
        formprep.create(raw, **args)
        after = raw.tobytes(encryption=pymupdf.PDF_ENCRYPT_KEEP, no_new_id=True)
    with pymupdf.open(stream=after, filetype="pdf") as back:
        return _images(back)


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="B03 écart accepté par le pilote le 2026-11-27, étape 43")
def test_create_a_field_then_undo_and_redo_gives_the_images_of_the_file_as_it_is():
    data = foreign_form()
    # preconditions, read on the bytes: the flag is raised, and MuPDF draws these fields otherwise
    # than their file (lowering the flag changes their image)
    assert e43_pdfs.flag_of_bytes(data) is True
    with pymupdf.open(stream=data, filetype="pdf") as raw:
        redrawn = _images(raw)
        e43_pdfs._mu.pdf_dict_put_bool(e43_pdfs._form(raw), e43_pdfs._mu.pdf_new_name("NeedAppearances"), 0)
        with pymupdf.open(stream=raw.tobytes(), filetype="pdf") as lowered:
            assert _images(lowered) != redrawn, "precondition: the flag changes the image of these fields"

    expected = _as_it_is(data)
    document.open_bytes(data, name="formulaire.pdf")
    token = overlay_routes.fields()["doc_token"]
    formprep_routes.create({"page": 0, "kind": "text", "rect": RECT, "doc_token": token})
    document.undo()
    document.redo()
    shown = [pymupdf.Pixmap(document.render_png(i, 2)).samples for i in range(document.info()["page_count"])]
    assert len(shown) == len(expected) == 2
    differing = [i for i, (a, b) in enumerate(zip(expected, shown)) if a != b]
    assert not differing, f"pages {differing} differ from the file as it is after create, undo, redo"
