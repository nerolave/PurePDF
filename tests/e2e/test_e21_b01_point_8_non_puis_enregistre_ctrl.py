"""Defect B01 (step 21, turn 1): the proof of recette 21, point 8, that « Non » saves after dropping
the cases in progress, read nothing new.

In test_e21_question_en_attente.py, after Ctrl+S then « Non », the assertion read the last message
(the messages add up, core.js notify), still the one of the first save, and the file read back held
the same texts as before, the document being unchanged: a « Non » that dropped the case without
saving passed as well.

Expected: Ctrl+S with a text validated since the last save (blue, in the document, not yet in the
file) and an orange case in progress asks the question; « Non » drops the orange case, then saves:
one more « Document enregistré », the document no longer modified, and the file read back by PyMuPDF
holds the blue text and not the orange one.
"""

from __future__ import annotations

from playwright.sync_api import expect

import test_e19_texte_reeditable as T
import test_e21_cases_multiples as C
import test_e21_question_en_attente as Q

SAVED = ".message.success:has-text('Document enregistré')"


def saves(page):
    """How many times the document was saved: a repeated message is one line with its count
    (core.js notify, data-count)."""
    line = page.locator(SAVED)
    return int(line.get_attribute("data-count")) if line.count() else 0


def test_non_at_ctrl_s_drops_the_orange_case_then_saves_the_blue_text(page, ui, tmp_path):
    state = C.confirms(page)
    T._open(page, ui)
    out = tmp_path / "e21-b01.pdf"
    T._save_as(page, out)
    assert saves(page) == 1
    assert "Bleu avant Non" not in Q.file_text(out)
    # a text validated after the save: blue, in the document, not yet in the file
    C.arm(page, ui)
    C.lay(page, 0.2, 0.2, "Bleu avant Non").press("Control+Enter")
    expect(page.locator(".message.success").last).to_have_text("Texte ajouté.")
    assert Q.texts(page) == ["Bleu avant Non"]
    assert page.evaluate("Editor.state.doc.modified") is True
    # an orange case in progress, then Ctrl+S: the question without « Annuler »; « Non »
    area = C.lay(page, 0.5, 0.6, "Jeté par Non")
    area.press("Control+s")
    Q.asked(page, "page 1", 1, cancel=False)
    Q.answer(page, "Non")
    expect(page.locator(C.CASE)).to_have_count(0)
    # « Non » saved: « Document enregistré » once more (its count), the document no longer modified
    expect(page.locator(SAVED)).to_have_attribute("data-count", "2")
    page.wait_for_function("Editor.state.doc && Editor.state.doc.modified === false")
    saved = Q.file_text(out)
    assert "Bleu avant Non" in saved, "« Non » dropped the orange case but did not save: " + repr(saved)
    assert "Jeté par Non" not in saved, "the orange case dropped by « Non » is in the file: " + repr(saved)
    assert Q.texts(page) == ["Bleu avant Non"]
    assert state["asked"] == []
