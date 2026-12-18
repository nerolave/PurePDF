"""Step 20, validator (ergonomics, round 1): a page operation started from the column of thumbnails
drops the typed text of « Corriger le scan » without the question.

Defect: a scan of two pages after the OCR, « Corriger le scan » armed, the word « Contrat »
chosen, « Corrigé » typed and not replaced. Then, from the column of thumbnails: « Tourner à
droite » of the menu « … » of the thumbnail, the key Suppr on a thumbnail, or a thumbnail dragged
to another place. The operation is done at once (« Rotation à droite de 1 page. », « 1 page
supprimée. », « 1 page déplacée en position 2. »), and the word, its frame and the typed text are
gone, no question. Recette 20 point 7: « Corriger le scan » asks the same question before it drops
an input in progress.

Expected: the question « Abandonner le texte en cours de modification ? » first; refused, the
document does not change (same revision), the word, its frame and « Corrigé » stay.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from test_e20_b07_10_ocr_corriger_le_scan_perd import QUESTION, TYPED, _typed, scan_page, two_pages  # noqa: F401
from test_e20_b24_une_operation_de_page_lancee_des import GESTURES


@pytest.mark.parametrize("gesture", list(GESTURES))
def test_a_page_operation_of_the_thumbnails_asks_before_dropping_the_scan_text(scan_page, ui, two_pages, gesture):
    page = scan_page
    questions = []
    field = _typed(page, ui, two_pages, questions, accept=False)  # preconditions read inside
    revision = page.evaluate("Editor.state.doc.revision")
    GESTURES[gesture](page)
    page.wait_for_timeout(1000)
    assert questions == [QUESTION], f"{gesture}: questions asked {questions}"
    assert page.evaluate("Editor.state.doc.revision") == revision, f"{gesture}: the document changed"
    expect(field).to_be_visible()
    expect(field).to_have_value(TYPED)
    expect(page.locator("#ocr-frame")).to_be_visible()
