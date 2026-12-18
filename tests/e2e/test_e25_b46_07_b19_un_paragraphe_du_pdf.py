"""Step 25, B46 (07/B19): a paragraph of the PDF that carries a bidi mark or U+200D opened
editable, but every « Valider » was refused.

U+200E, U+200F, U+202E and U+200D in the text of the PDF are given by the analysis, the
zone took them, the writing answered richtext_control_char (« caractère invisible »), a
character the user did not type. U+202E also turned the rest of the text in the zone.

Expected: one rule of richtext.js for the reading of the paragraph and for the paste
(B49): the invisible marks (direction, zero width, joiners, BOM) are left out of the
zone; the paragraph retouched is then written.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e25_p2_pdfs


def open_zone(page, ui, data, name="marques.pdf"):
    ui.open_bytes(page, name, data)
    ui.wait_open(page, name, 1)
    page.wait_for_function("document.getElementById('page-image').complete")
    a = page.evaluate("Editor.api('/api/richtext/analyze', {json: {page: Editor.state.page}})")
    b = next(x for x in a["blocks"] if x["type"] == "paragraphe" and x.get("editable", True))
    ui.command(page, "Modifier le paragraphe").click()
    box = page.locator("#page-image").bounding_box()
    s = box["width"] / page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    r = b["display_rect"]
    page.locator("#page-image").click(position={"x": (r[0] + r[2]) / 2 * s, "y": (r[1] + r[3]) / 2 * s})
    zone = page.locator(".e07-zone")
    zone.wait_for()
    return zone


def read_back(page):
    a = page.evaluate("Editor.api('/api/richtext/analyze', {json: {page: Editor.state.page}})")
    return " ".join(" ".join(b["text"].split()) for b in a["blocks"])


@pytest.mark.parametrize("mark", ["\u200e", "\u200f", "\u202e", "\u200d"])
def test_paragraph_with_a_mark_is_written_once_retouched(page, ui, mark):
    zone = open_zone(page, ui, e25_p2_pdfs.marked_paragraph_pdf(mark))
    held = page.evaluate("() => document.querySelector('.e07-zone').textContent")
    assert mark not in held, f"U+{ord(mark):04X} entered the zone: {held!r}"
    zone.click()
    page.keyboard.press("Control+End")
    page.keyboard.type(" fin")
    page.get_by_role("button", name="Valider", exact=True).click()
    expect(page.locator(".message.success").last).to_have_text("Paragraphe modifié.")
    assert page.locator(".message.error").all_inner_texts() == []
    assert "ligne ici fin" in read_back(page)
