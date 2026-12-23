"""PDFs of step 88: a page of a lesson, and annotations made by another software."""

from __future__ import annotations

import pymupdf

LINES = ("Le ventricule gauche envoie le sang dans l'aorte.",
         "La systole est la contraction du coeur.",
         "La valve mitrale separe l'oreillette et le ventricule.")


def lesson_pdf(pages: int = 1, rotation: int = 0, crop: bool = False, **save) -> bytes:
    doc = pymupdf.open()
    for n in range(pages):
        page = doc.new_page(width=420, height=320)
        page.insert_text((50, 50), f"Page {n + 1}", fontsize=14)
        for i, line in enumerate(LINES):
            page.insert_text((50, 90 + 24 * i), line, fontsize=11)
        if crop:
            page.set_cropbox(pymupdf.Rect(20, 20, 400, 300))
        page.set_rotation(rotation)
    data = doc.tobytes(**save)
    doc.close()
    return data


def foreign_pdf() -> bytes:
    """What Acrobat and others leave: names numbered per page, a rich text that copies the
    comment, an answer, a state of review, a locked mark, a square with a comment, one without."""
    doc = pymupdf.open("pdf", lesson_pdf(2))
    page = doc[0]
    a = page.add_highlight_annot(page.search_for("ventricule gauche", quads=True))
    a.set_colors(stroke=(1, 0.82, 0))
    a.set_info(content="Vu ailleurs", title="Alice", creationDate="D:20240305101500+01'00'")
    a.update()
    doc.xref_set_key(a.xref, "RC", "(<body><p>Vu ailleurs</p></body>)")
    note = page.add_text_annot((300, 30), "Note d'Alice")
    note.set_info(title="Alice")
    note.update()
    answer = page.add_text_annot((300, 30), "Reponse de Bob")
    doc.xref_set_key(answer.xref, "IRT", f"{note.xref} 0 R")
    state = page.add_text_annot((300, 30), "Accepted set by Bob")
    doc.xref_set_key(state.xref, "StateModel", "(Review)")
    doc.xref_set_key(state.xref, "IRT", f"{note.xref} 0 R")
    page.add_rect_annot((50, 200, 100, 230))
    square = page.add_rect_annot((120, 200, 170, 230))
    square.set_info(content="Un cadre commente")
    square.update()
    page = doc[1]
    page.add_underline_annot(page.search_for("systole", quads=True))
    locked = page.add_highlight_annot(page.search_for("valve", quads=True))
    locked.set_flags(4 | 128)
    locked.update()
    data = doc.tobytes()
    doc.close()
    return data
