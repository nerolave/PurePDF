"""Step 07, point 23: the unstable test of step 03 (Ctrl+Z after a list choice) made certain.

Cause: overlay.js holds the buttons Annuler and Rétablir until the field writes
under way are done, but not the keys Ctrl+Z and Ctrl+Y. A Ctrl+Z pressed while
the write of the last choice is still on its way undoes the change before it
(the write then arrives on a stale revision and is refused): the last choice
stays, the one before is lost. Here the write is held by the test until after
the key, so the race is lost every time without the fix.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e03_pdfs


def test_ctrl_z_waits_for_the_field_write_under_way(page, ui):
    ui.open_bytes(page, "formulaire.pdf", e03_pdfs.form_pdf())
    ui.wait_open(page, "formulaire.pdf", 2)
    ui.open_task(page, "Formulaire")
    panel = page.locator("#panel-form")
    panel.get_by_label("ville").select_option("Lyon")
    page.wait_for_function("Editor.state.doc && Editor.state.doc.can_undo")
    held = []
    page.route("**/api/overlay/field", lambda route: held.append(route))
    panel.get_by_label("couleur").select_option("Vert")
    for _ in range(50):
        if held:
            break
        page.wait_for_timeout(50)
    assert held, "the write of the list choice was not sent"
    page.locator("#page-image").click()
    page.keyboard.press("Control+z")
    page.wait_for_timeout(800)
    for route in held:
        route.continue_()
    page.unroute("**/api/overlay/field")
    expect(panel.get_by_label("couleur")).not_to_have_value("Vert")
    expect(panel.get_by_label("ville")).to_have_value("Lyon")
    page.keyboard.press("Control+y")
    expect(panel.get_by_label("couleur")).to_have_value("Vert")
    expect(panel.get_by_label("ville")).to_have_value("Lyon")


def test_panel_keeps_the_choice_while_its_write_is_under_way(page, ui):
    """Second cause: the panel reloaded after the write of the choice before (a
    new revision) while the write of the last choice was still queued showed the
    older value of the last field; the test of step 03 then saw "not Vert" before
    its Ctrl+Z was done, and its Ctrl+Y came too early."""
    ui.open_bytes(page, "formulaire.pdf", e03_pdfs.form_pdf())
    ui.wait_open(page, "formulaire.pdf", 2)
    ui.open_task(page, "Formulaire")
    panel = page.locator("#panel-form")
    held = []
    page.route("**/api/overlay/field", lambda route: held.append(route))

    def wait_held(n):
        for _ in range(100):
            if len(held) >= n:
                return
            page.wait_for_timeout(50)
        raise AssertionError(f"{n} field writes expected, {len(held)} sent")

    panel.get_by_label("ville").select_option("Lyon")
    wait_held(1)
    panel.get_by_label("couleur").select_option("Vert")
    held[0].continue_()  # Lyon written: new revision, the panel reloads...
    wait_held(2)  # ...while the write of Vert is under way
    page.wait_for_timeout(800)
    expect(panel.get_by_label("couleur")).to_have_value("Vert")
    held[1].continue_()
    page.unroute("**/api/overlay/field")
    expect(panel.get_by_label("couleur")).to_have_value("Vert")
    expect(panel.get_by_label("ville")).to_have_value("Lyon")
