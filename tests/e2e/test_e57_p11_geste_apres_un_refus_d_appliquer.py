"""Step 57, point 11 (defect B29 of step 51): after a refused « Appliquer les caviardages », the
next gesture of the panel was refused by « Le document a changé entre-temps ».

Defect: three pages, one zone each, page 2 paints a logo by a tiling pattern. « Tout appliquer »
is refused (wanted, rule of B19) and the zones stay pending. « Appliquer » of page 1 then got a
409 ``structure_stale``: the refused application gave the document a new revision, and the panel
kept the old one. Only a second click applied page 1. Same path for « Retirer ».

Expected: after the refusal, the first « Appliquer » of page 1 is done at once, and so is the
first « Retirer » of page 2, without a message that the document changed.
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences
from test_e51_t15_refus_b19_page_nommee import APPLY, _marked, _pending, _refuse
from test_e51_zone_a_masquer import panel

STALE = "Le document a changé entre-temps"


def _refused_first(page, ui):
    _marked(page, ui)
    text, body = _refuse(page, panel(page).get_by_role("button", name="Tout appliquer"), "e57_p11")
    # precondition, read apart: the refusal named page 2 and kept every zone
    assert body.get("page") == 2 and "la page 2 " in text, (body, text)
    assert _pending() == [1, 1, 1]


def test_after_a_refusal_applying_page_1_is_done_at_the_first_click(page, ui):
    _refused_first(page, ui)
    row1 = panel(page).locator("li.red[data-page='0']")
    row1.scroll_into_view_if_needed()
    with page.expect_response(lambda r: r.url.endswith(APPLY)) as answer:
        row1.get_by_role("button", name="Appliquer", exact=True).click()
    assert answer.value.status == 200, (answer.value.status, answer.value.text())
    expect(page.locator("#messages .message.success").last).to_contain_text("Caviardages appliqués")
    assert _pending() == [0, 1, 1]
    expect(page.locator("#messages .message", has_text=STALE)).to_have_count(0)


def test_after_a_refusal_removing_page_2_is_done_at_the_first_click(page, ui):
    _refused_first(page, ui)
    row2 = panel(page).locator("li.red[data-page='1']")
    row2.scroll_into_view_if_needed()
    with page.expect_response(lambda r: r.url.endswith("/api/structure/redactions/remove")) as answer:
        row2.get_by_role("button", name="Retirer", exact=True).click()
    assert answer.value.status == 200, (answer.value.status, answer.value.text())
    expect(page.locator("#messages .message.success").last).to_contain_text("Caviardages retirés")
    assert _pending() == [1, 0, 1]
    expect(page.locator("#messages .message", has_text=STALE)).to_have_count(0)
