"""Fix of 2026-11-29 (lead): two quick clicks on « Tourner à droite » turn the page twice.

Since the page operations carry the revision the page shows (finding 12 of the review of the
engine), the second of two quick clicks was sent with the revision of before the first rotation
and refused as asked on an older view. A double click on « Tourner » is a usual gesture for a half
turn: each rotation now waits for the one before it.
"""

from __future__ import annotations

import pymupdf


def _pdf() -> bytes:
    doc = pymupdf.open()
    for _ in range(2):
        doc.new_page(width=595, height=842)
    data = doc.tobytes()
    doc.close()
    return data


def test_two_quick_clicks_on_turn_right_give_a_half_turn_and_no_refusal(page, ui):
    ui.open_bytes(page, "fix.pdf", _pdf())
    ui.wait_open(page, "fix.pdf", 2)
    ui.open_task(page, "Pages")
    button = page.get_by_role("button", name="Tourner à droite", exact=True).first
    button.wait_for(state="visible")
    # both clicks land before the first reply is used: no wait between them
    button.evaluate("b => { b.click(); b.click(); }")
    page.wait_for_function("Editor.state.doc.pages[0].rotation === 180")
    page.wait_for_timeout(500)
    assert page.evaluate("Editor.state.doc.pages[0].rotation") == 180
    refused = page.evaluate(
        "() => [...document.querySelectorAll('#toast-slot *')].map((e) => e.textContent)"
        ".filter((t) => t.includes('entre-temps'))")
    assert refused == [], refused
