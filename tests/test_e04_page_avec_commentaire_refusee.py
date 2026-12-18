"""Defect (security pass, closing of step 04): no word can be corrected on a page that has a comment.

``textedit.replace`` ends its operation with ``if list(p.annots()): raise
RuntimeError("an annotation is left on the page")``. The check is meant for the
redaction annotation of the engine (recipe 12), but it counts every annotation of
the page: a page that already carries a comment, a highlight or a stamp of the
user, far from the word, makes every correction fail with ``operation_failed``.

Expected (recipe 5): the word is replaced; the comment of the user, which the
step did not write, stays on the page.
"""

from __future__ import annotations

import pymupdf

from app.engine import document, textedit
from fixtures import e04_pdfs


def test_a_comment_of_the_user_does_not_block_the_correction():
    doc = pymupdf.open("pdf", e04_pdfs.base14_pdf())
    doc[0].add_text_annot((400, 600), "Commentaire du lecteur")
    data = doc.tobytes()
    # Precondition, read apart: one comment, far from the word.
    check = pymupdf.open("pdf", data)
    annots = [(a.type[1], a.rect) for a in check[0].annots()]
    word = pymupdf.Rect([w for w in check[0].get_text("words") if w[4] == "Facture"][0][:4])
    assert len(annots) == 1 and not annots[0][1].intersects(word + (-50, -50, 50, 50)), annots

    document.open_bytes(data, name="commentaire.pdf")
    pt = [(word.x0 + word.x1) / 2, (word.y0 + word.y1) / 2]
    textedit.replace(0, [pt], "Avoir", document.info()["revision"])

    with document.locked() as d:
        page = d[0]
        assert page.get_text().count("Facture") == 0 and "Avoir" in page.get_text()
        assert [a.type[1] for a in page.annots()] == ["Text"]
