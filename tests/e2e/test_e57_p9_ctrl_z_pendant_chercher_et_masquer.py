"""Step 57, point 9 (defect B05 of step 51): a Ctrl+Z during « Chercher et masquer » closed the
view and its results without a word.

Defect: a mark posed, « Chercher et masquer », « Chercher » lists the occurrences; Ctrl+Z undoes
the mark, and the panel goes back to Structure: the list found is gone, nothing says so.

Expected: after the Ctrl+Z, either the view stays with its results, or a message says that the
results no longer hold (the search is to be run again).
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures import e51_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences
from test_e51_zone_a_masquer import draw_over, open_doc, panel, start_tool, wait_marks


def test_ctrl_z_during_find_and_mask_keeps_the_view_or_says_the_results_are_gone(page, ui):
    open_doc(page, ui, "motifs.pdf", e51_pdfs.patterns())
    start_tool(page)
    draw_over(page, 0, pymupdf.Rect(60, 60, 160, 90))
    wait_marks(page, 1)
    page.keyboard.press("Escape")
    expect(page.locator("#tool-pill")).to_be_hidden()
    panel(page).get_by_role("button", name="Chercher et masquer").click()
    expect(page.locator(".cav-find")).to_be_visible()
    page.get_by_role("button", name="Chercher", exact=True).click()
    expect(page.locator(".cav-summary")).to_contain_text("trouvée")
    revision = page.evaluate("Editor.state.doc.revision")

    page.locator(".cav-summary").click()  # the focus in the view, out of any field
    page.keyboard.press("Control+z")
    page.wait_for_function("(r) => Editor.state.doc.revision !== r", arg=revision)
    wait_marks(page, 0)  # precondition, read apart: the Ctrl+Z undid the mark

    kept = page.locator(".cav-summary").is_visible()
    said = page.locator("#messages .message", has_text="relancez la recherche").count()
    assert kept or said == 1, "the view of « Chercher et masquer » closed without a word after Ctrl+Z"
