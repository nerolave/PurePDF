"""Step 25, B44 (06/B25): the confirmation of « Tout appliquer » did not say that a reply
to a note of the zone, placed far from the zone, goes with the note.

A text note inside a Redact zone, a reply (/IRT) to it far from the zone: « Tout
appliquer », accepted, removes the reply with its note (MuPDF deletes the replies with
the note, documented in _remove_touching of app/engine/structure.py; Ctrl+Z gives it
back). The question only named « les liens, champs et notes qui touchent ces zones ».

Expected: the question says that the replies of a note go with it, even placed outside
the zones; what it says happens (the reply is gone after the answer, back after Ctrl+Z).
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from app.engine import document
from fixtures import e25_p2_pdfs
from test_e06_panneau_structure import answer_dialogs, panel, undo_key, wait_loaded


def _notes() -> list[str]:
    with document.locked() as doc:
        return [a.info.get("content", "") for a in doc[0].annots(types=[pymupdf.PDF_ANNOT_TEXT])]


def test_question_names_the_replies_that_go_with_their_note(page, ui):
    ui.open_bytes(page, "notes.pdf", e25_p2_pdfs.note_with_far_reply_pdf())
    ui.wait_open(page, "notes.pdf", 1)
    wait_loaded(page, ui=ui)
    assert sorted(_notes()) == ["Note dans la zone", "Réponse loin de la zone"]
    seen = answer_dialogs(page, accept=True)
    panel(page).get_by_role("button", name="Tout appliquer", exact=True).click()
    expect(page.locator(".message.success").last).to_have_text("Caviardages appliqués.")
    assert len(seen) == 1
    assert "réponses" in seen[0] and "hors de ces zones" in seen[0], seen[0]
    assert _notes() == []
    undo_key(page, "Control+z")
    page.wait_for_function("Editor.state.doc.can_redo")
    assert sorted(_notes()) == ["Note dans la zone", "Réponse loin de la zone"]
