"""Step 51, B12: when « Appliquer les caviardages » fails, the message does not say that
nothing was erased and that the text stays readable in the file.

Defect: ``POST /api/structure/redactions/apply`` answered ``operation_failed`` and the page
showed only the message of the base, « L'opération « Application des caviardages » a
échoué. »

Expected (lead, 2026-11-29): one message in French, no internal name, saying that nothing was
applied, that the text under the zones stays readable in the file, and that the zones stay
pending; not the message of the base as well; the marks stay in place.

The answer of the server is given by ``page.route`` (status and body noted on 2026-11-29 from
the real case of B11, a word under an /ActualText of another text). Step 64 fixed B11, so the
real case now applies and no longer fails: its test was removed then.
"""

from __future__ import annotations

import json

from playwright.sync_api import expect

from fixtures import e51_pdfs
from test_e51_zone_a_masquer import answer_dialogs, open_doc, panel, redacts, start_tool, wait_marks, draw_over

import pymupdf

APPLY = "/api/structure/redactions/apply"
# the answer of the server in the real case of B11 (status 422), noted on 2026-11-29
REAL_STATUS = 422
REAL_BODY = {
    "error": "operation_failed",
    "detail": "operation 'redactions-apply' failed: RuntimeError: the rest of the line cannot be found after the redaction",
    "operation": "redactions-apply",
    "label": "Application des caviardages",
}


def _mark_and_apply(page, ui, data: bytes) -> None:
    open_doc(page, ui, "actualtext.pdf", data)
    start_tool(page)
    draw_over(page, 0, pymupdf.Rect(*e51_pdfs.VISIBLE_RECT), margin=0)
    wait_marks(page, 1)
    page.keyboard.press("Escape")
    expect(page.locator("#tool-pill")).to_be_hidden()
    answer_dialogs(page)
    panel(page).get_by_role("button", name="Tout appliquer").click()


def _expect_one_clear_message(page) -> None:
    errors = page.locator("#messages .message.error")
    expect(errors).to_have_count(1)
    text = errors.first.inner_text()
    assert "Rien n'a été appliqué" in text, text
    assert "reste lisible dans le fichier" in text, text
    assert "restent en attente" in text, text
    for internal in ("a échoué", "redactions", "operation", "RuntimeError", "Application des caviardages"):
        assert internal not in text, (internal, text)
    # nothing applied: the mark is still there, the panel still lists it
    assert len(redacts()[0]) == 1
    expect(panel(page)).not_to_contain_text("Aucun caviardage en attente.")
    wait_marks(page, 1)


def test_an_operation_failed_answer_says_nothing_was_applied(page, ui):
    # a document B11 does not touch: only the answer of the route says the failure
    page.route("**" + APPLY, lambda route: route.fulfill(
        status=REAL_STATUS, content_type="application/json", body=json.dumps(REAL_BODY)))
    _mark_and_apply(page, ui, e51_pdfs.text_page())
    _expect_one_clear_message(page)
