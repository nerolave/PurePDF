"""Step 57, point 26 (seen by the lead on 2026-12-01, tests/e2e/test_e45_b17_ctrl_z_presse_palette_des_teintes.py,
whose precondition pressed Ctrl+Z up to three times): a Ctrl+Z pressed right after « Valider » of a
case of « Texte » is now and then lost.

Cause, in the application: each case validated sends its style to the PC (PUT /api/mentions/style,
app/static/mentions.js, step 48) through Editor.api, which counts every call that is not a GET as a
change of the document still running; a Ctrl+Z pressed before that answer came was refused, « Une
opération est en cours : attendez qu'elle finisse pour annuler. », while the document had nothing
running. The write of a style or of a mention is a file of the PC, never the document.

Expected: the write of the style held, one Ctrl+Z pressed once undoes the text just validated.
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e27_pinceau_texte import CASE, arm, lay, objects, open_doc
from test_e45_barre_surligne import button
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences


def test_ctrl_z_right_after_valider_undoes_while_the_style_is_written(page, ui):
    open_doc(page, ui)
    arm(page, ui)
    held = []
    page.route("**/api/mentions/style", lambda route: held.append(route) if route.request.method == "PUT"
               else route.continue_())
    lay(page, 0.2, 0.2, "Premier")
    button(page, "Valider").click()
    expect(page.locator(CASE)).to_have_count(0)
    page.wait_for_function("() => Editor.state.doc && Editor.state.doc.can_undo")
    # precondition: the text is written, and the write of its style still has no answer
    texts = [o["settings"]["text"] for o in objects(page)]
    if texts != ["Premier"] or len(held) != 1:
        raise RuntimeError(f"precondition: texts {texts}, style writes held {len(held)}")
    try:
        page.keyboard.press("Control+z")
        expect(page.locator("#btn-redo")).to_be_enabled(timeout=5000)
        assert [o["settings"]["text"] for o in objects(page)] == []
        refused = page.locator(".message", has_text="Une opération est en cours").count()
        assert refused == 0, "Ctrl+Z refused while only the style was written"
    finally:
        for route in held:
            route.continue_()
