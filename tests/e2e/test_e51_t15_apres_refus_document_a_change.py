"""Step 51, ergonomics pass t15: after a refused « Tout appliquer », the next gesture of the
panel is refused as « Le document a changé entre-temps ».

Defect: a document of three pages, one zone per page, the second page paints a logo through a
tiling pattern. « Tout appliquer » is refused by the rule of B19 (wanted), the message names
page 2 and says the zones stay pending. The user then does what the message leads to: he
applies page 1 alone (clean). The server answers 409 ``structure_stale`` and the page says
« Le document a changé entre-temps : le panneau Structure est à jour, recommencez. », though
the user changed nothing: the failed application gave the document a new revision
(``document.apply``) and the panel kept the old one. Only a second click applies the page.

Expected: after a refused application, the first « Appliquer » of a clean page (or « Retirer »
of the refused one) is done at once, without a message that the document changed.
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e51_t15_refus_b19_page_nommee import APPLY, _marked, _pending, _refuse
from test_e51_zone_a_masquer import panel


def test_after_a_refusal_by_b19_applying_page_1_is_done_at_the_first_click(page, ui):
    _marked(page, ui)
    text, body = _refuse(page, panel(page).get_by_role("button", name="Tout appliquer"), "t15_refus_puis")
    # precondition, read apart: the refusal named page 2 and kept every zone (its own exception)
    if not (body.get("page") == 2 and "la page 2 " in text and _pending() == [1, 1, 1]):
        raise RuntimeError(f"precondition: refusal of page 2 with every zone pending expected: {body} {text}")
    row1 = panel(page).locator("li.red[data-page='0']")
    row1.scroll_into_view_if_needed()
    with page.expect_response(lambda r: r.url.endswith(APPLY)) as answer:
        row1.get_by_role("button", name="Appliquer", exact=True).click()
    page.locator("#messages").screenshot(
        path="tmp/boucle/editeur-pdf-51/t15-ergonomie/t15_document_a_change.png")
    assert answer.value.status == 200, (answer.value.status, answer.value.text(),
                                        page.locator("#messages .message").last.inner_text())
    expect(page.locator("#messages .message.success").last).to_contain_text("Caviardages appliqués")
    assert _pending() == [0, 1, 1]
