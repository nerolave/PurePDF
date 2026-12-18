"""Step 57, point 10 (defect B06 of step 51): a mark of several lines does not move, and nothing
said so, neither on the screen nor in the guide.

Defect: « Chercher et masquer » marks an IBAN cut by a line break (one mark of two zones). The
mark chosen and dragged does not move, without any explanation; the guide says that a zone
moves and is resized.

Expected: dragging such a mark says on the screen that it does not move (a message), the mark
itself says it to the pointer (its tooltip), and docs/e57_guide.md says it.
"""

from __future__ import annotations

import pathlib

from playwright.sync_api import expect

from fixtures import e51_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences
from test_e51_zone_a_masquer import drag, open_doc, panel, redacts, wait_marks

GUIDE = pathlib.Path(__file__).resolve().parents[2] / "docs" / "e57_guide.md"


def test_a_mark_of_several_lines_says_it_does_not_move(page, ui):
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
    fixed = page.locator(".cav-mark.cav-fixed")
    expect(fixed).to_have_count(1)  # precondition, read apart: one mark of several lines
    before = redacts()

    zone = fixed.locator(".cav-zone").first
    zone.scroll_into_view_if_needed()
    box = zone.bounding_box()
    at = (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    drag(page, at, (at[0] + 40, at[1] + 40))
    expect(page.locator("#messages .message", has_text="plusieurs lignes")).to_have_count(1)
    assert redacts() == before  # nothing moved
    assert "plusieurs lignes" in (fixed.get_attribute("title") or ""), fixed.get_attribute("title")

    guide = GUIDE.read_text(encoding="utf-8") if GUIDE.exists() else ""
    assert "plusieurs lignes" in guide and "ne se déplace pas" in guide, "docs/e57_guide.md says nothing of it"
