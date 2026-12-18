"""Step 57, point 8 (defect B04 of step 51): posing, moving or deleting a mark with the mouse
said nothing.

Defect: « Zone à masquer », a rectangle drawn, dragged or deleted by « Supprimer la zone »:
only the list of the section « Caviardages en attente » changed, the zone « Messages » stayed
silent (where « Marquer la sélection » says how many zones it posed).

Expected: each of these gestures leaves a short message in the zone of the messages.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e51_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences
from test_e51_gestes_des_marques import labelled
from test_e51_zone_a_masquer import draw_over, drag, open_doc, screen_point, start_tool, wait_marks, word_rect


def _said(page, text: str) -> None:
    expect(page.locator("#messages .message.success", has_text=text)).to_have_count(1)


def test_pose_move_and_delete_by_the_mouse_each_leave_a_message(page, ui):
    open_doc(page, ui, "texte.pdf", e51_pdfs.text_page())
    start_tool(page)
    draw_over(page, 0, word_rect(0, e51_pdfs.SECRET))
    wait_marks(page, 1)
    _said(page, "Zone à masquer posée")
    page.keyboard.press("Escape")
    expect(page.locator("#tool-pill")).to_be_hidden()

    box = page.locator(".cav-mark").bounding_box()
    centre = (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    down = screen_point(page, 0, 0, 30)[1] - screen_point(page, 0, 0, 0)[1]
    drag(page, centre, (centre[0], centre[1] + down))
    labelled(page, "Déplacement d'une zone à masquer")
    _said(page, "Zone à masquer déplacée")

    page.locator(".cav-mark").click()
    page.get_by_role("button", name="Supprimer la zone").click()
    wait_marks(page, 0)
    _said(page, "Zone à masquer supprimée")
