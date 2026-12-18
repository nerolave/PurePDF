"""Step 72, point 3, cocher.js: a mark of « Cocher » pushed by a finger past the edge of the page, then
given up by a second finger, is back where it was before the first finger, and nothing is written.

Recipe: .claude/conv/editeur-pdf/recettes/72.md, point 3: when a second finger lands, the gesture of
one finger in progress stops « sans rien poser, déplacer ni sélectionner de plus ». The rule of the
step: a mouseup marked noTap gives back the place kept at the press, never the replay of the way
back to the press (which, past an edge of the page, lands elsewhere). The fingers are Chromium's.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e02_pdfs as f2
from fixtures import e08_cocher_pdfs as f8
from test_e71_glisser_au_doigt import centre, finger_page, tap  # noqa: F401
from test_e72_b07_un_cadre_de_texte_pousse_au import _one_then_two
from test_e72_pincer import zoom


def _place(page):
    """The mark in fractions of its page, which the zoom does not change."""
    return page.evaluate("""() => {
        const m = document.querySelector('.e08c-mark').getBoundingClientRect();
        const p = document.getElementById('page-image').getBoundingClientRect();
        return [(m.left + m.width / 2 - p.left) / p.width, (m.top + m.height / 2 - p.top) / p.height];
    }""")


def test_a_mark_of_cocher_pushed_past_the_edge_then_given_up_goes_back(finger_page, ui):
    page = finger_page
    f2.open_doc(page, f8.form_pdf(0), "nature.pdf")
    page.wait_for_function("document.getElementById('page-image') && document.getElementById('page-image').complete")
    ui.command(page, "Cocher").click()
    expect(page.get_by_role("group", name="Outil Cocher")).to_be_visible()
    img = page.locator("#page-image").bounding_box()
    tap(page, img["x"] + img["width"] * 0.05, img["y"] + img["height"] * 0.3)
    mark = page.locator(".e08c-mark")
    expect(mark).to_have_count(1)
    label = page.evaluate("Editor.state.doc.undo_label")
    revision = page.evaluate("Editor.state.doc.revision")
    before = _place(page)
    a = centre(mark.bounding_box())
    # precondition, read apart: the push passes the left edge of the page
    assert a[0] - 150 < img["x"], (a, img)
    zoom0 = zoom(page)
    _one_then_two(page, a, (a[0] - 150, a[1] + 10))
    assert zoom(page) > zoom0 * 1.5, (zoom0, zoom(page))
    expect(mark).to_have_count(1)
    after = _place(page)
    assert all(abs(x - y) < 0.005 for x, y in zip(before, after)), (before, after)
    # nothing written in the document
    assert page.evaluate("Editor.state.doc.undo_label") == label
    assert page.evaluate("Editor.state.doc.revision") == revision
