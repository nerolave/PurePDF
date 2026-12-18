"""Step 51, validator t1 (ergonomics): a mark of an occurrence cut by a line break is shown
on the page as the union of its zones.

Defect: « Chercher et masquer » finds an IBAN cut by a line break and « Marquer la
sélection » poses one mark of two zones (/QuadPoints, one per line). The layer of the marks
(caviarder.js, draw()) draws that mark on its /Rect, the union of the two zones: the box
shown covers also « Virement vers » at the left of the first line and « le mardi. » at the
right of the second one. « Appliquer » only erases the two zones, so these words, shown
covered, stay in the page and in the file.

Expected: what the page shows covered by a mark is what « Appliquer » erases (recette
points 3 and 6): the words outside the zones of the mark are not shown under a mark.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from app.engine import document
from fixtures import e51_pdfs
from test_e51_zone_a_masquer import open_doc, panel, screen_point, wait_marks

# an element of the layer of the marks that paints something at a point: a background or a border
SHOWN_COVERED = """([x, y]) => document.elementsFromPoint(x, y).some((e) => {
  const layer = document.querySelector('.cav-layer');
  if (!layer || !layer.contains(e) || e === layer) return false;
  const s = getComputedStyle(e);
  const paints = !/rgba\\(0, 0, 0, 0\\)|transparent/.test(s.backgroundColor)
    || parseFloat(s.borderTopWidth) > 0;
  return paints && s.visibility !== 'hidden';
})"""


def centre(page, n: int, word) -> tuple[float, float]:
    x0, y0 = screen_point(page, n, word[0], word[1])
    x1, y1 = screen_point(page, n, word[2], word[3])
    return (x0 + x1) / 2, (y0 + y1) / 2


def test_words_outside_the_zones_of_a_cut_occurrence_are_not_shown_covered(page, ui):
    open_doc(page, ui, "motifs.pdf", e51_pdfs.patterns())
    panel(page).get_by_role("button", name="Chercher et masquer").click()
    for name in ("Numéro de sécurité sociale", "Adresse de courriel", "Numéro de téléphone"):
        page.get_by_label(name).uncheck()
    page.get_by_role("button", name="Chercher", exact=True).click()
    expect(page.locator(".cav-summary")).to_be_visible()
    revision = page.evaluate("Editor.state.doc.revision")
    page.get_by_role("button", name="Marquer la sélection").click()
    page.wait_for_function("(r) => Editor.state.doc.revision !== r", arg=revision)
    wait_marks(page, 2)
    page.locator(".page-slot[data-page='2']").scroll_into_view_if_needed()
    page.wait_for_timeout(300)

    # precondition, read apart: the mark of page 3 holds two zones, and the words of the IBAN
    # are inside them while « Virement » and « mardi. » are outside
    with document.locked() as doc:
        p = doc[2]
        annot = next(p.annots(types=[pymupdf.PDF_ANNOT_REDACT]))
        assert annot.vertices and len(annot.vertices) == 8, annot.vertices
        words = {w[4]: w for w in p.get_text("words")}
    assert {"Virement", "mardi.", "DE89", "0130"} <= set(words), sorted(words)
    # the check sees a mark where there is one
    assert page.evaluate(SHOWN_COVERED, list(centre(page, 2, words["DE89"])))

    shown_covered = [w for w in ("Virement", "vers", "mardi.")
                     if page.evaluate(SHOWN_COVERED, list(centre(page, 2, words[w])))]
    assert shown_covered == [], (
        f"the page shows {shown_covered} under the mark, but « Appliquer » erases only its two zones")
