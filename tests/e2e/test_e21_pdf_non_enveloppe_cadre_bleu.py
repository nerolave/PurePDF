"""On a PDF printed by a browser (page content not wrapped in q ... Q), a text validated gets
its blue frame and reopens on a click, as on any other PDF.

The human's trial of 1.04 (2026-11-18): on a web page printed to PDF, « test 2 » validated
showed no blue frame and could not be retouched; the engine read it as « called_twice »
(tests/test_e19_pdf_non_enveloppe.py holds the cause).
"""

from __future__ import annotations

from playwright.sync_api import expect

import test_e19_texte_reeditable as T
import test_e21_cases_multiples as M
from fixtures.pdf_non_enveloppe import unwrapped_pdf


def test_text_validated_on_an_unwrapped_pdf_is_blue_and_reopens(page, ui):
    T._open(page, ui, unwrapped_pdf(2), name="chrome.pdf", pages=2)
    M.arm(page, ui)
    M.lay(page, 0.5, 0.15, "blabla")
    M.lay(page, 0.5, 0.35, "test 2")
    page.locator(T.FORMAT).get_by_role("button", name="Valider", exact=True).click()
    expect(page.locator(M.CASE)).to_have_count(1)
    expect(page.locator(".message.success").last).to_have_text("Texte ajouté.")
    objs = M.editable(page)
    assert [o["settings"]["text"] for o in objs] == ["test 2"], T._objects(page)
    M.frame_matches(page, objs[0])
    assert M.outline(M.frame_of(page, objs[0])) == M.BLUE
    # a click on the blue text reopens it, filled with its content
    page.mouse.click(*T._centre(page, objs[0]))
    expect(page.locator(M.CASE)).to_have_count(2)
    assert sorted(M.shown_cases(page)) == ["blabla", "test 2"]
