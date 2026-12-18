"""Step 09, style pass of lot B2: the slider « Épaisseur » of the Signature window is the native one.

Gap: the track of « Épaisseur » is the track of the browser, twice as thick as in the mock-up
(8 px) and of another colour: dark grey (59, 59, 59) in Chromium in both themes (in the real
window, in the dark theme, it shows pale grey), where the mock-up draws a discreet track.

Expected, as the mock-up (src/B.html, ``.range``; state #signature, capture B-signature.png): a
track 4 px high in ``--chrome-3`` (#ece9e2 light, #30333a dark), its part left of the thumb in
``--accent``, a round thumb of 16 px in ``--accent``.

Measured on the pixels of a capture, at three quarters of the slider (right of the thumb): the
colour at the middle of the track and the height of the track.
"""

from __future__ import annotations

import pytest

import test_e09_captures_aide as aide

SIZE = (1440, 900)


def _track(page, selector):
    """(colour at the middle, height in px) of what is drawn at 3/4 of the 32 px box of `selector`,
    against the colour of the window just left of the box."""
    box = page.locator(selector).bounding_box()
    clip = {"x": box["x"] - 6, "y": box["y"], "width": box["width"] + 6, "height": box["height"]}
    pix = aide.pixmap(page.screenshot(clip=clip))
    scale = pix.width / clip["width"]
    ground = pix.pixel(1, pix.height // 2)[:3]
    x = int((6 + box["width"] * 0.75) * scale)
    column = [pix.pixel(x, y)[:3] for y in range(pix.height)]
    drawn = [y for y, c in enumerate(column) if max(abs(a - b) for a, b in zip(c, ground)) > 6]
    assert drawn, f"nothing is drawn at three quarters of {selector}"
    middle = column[(drawn[0] + drawn[-1]) // 2]
    return middle, round((drawn[-1] - drawn[0] + 1) / scale, 1)


@pytest.mark.parametrize("theme", ["clair", "sombre"])
def test_thickness_slider_has_the_track_of_the_mockup(page, ui, browser, theme):
    page.set_viewport_size({"width": SIZE[0], "height": SIZE[1]})
    if theme == "sombre":
        page.locator("#btn-theme").click()
    page.wait_for_function("(t) => document.documentElement.dataset.theme === t", arg=theme)
    ui.open_bytes(page, "dossier-inscription-2026.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier-inscription-2026.pdf", 6)
    dialog = ui.signature_tab(page, "Dessiner")
    slider = dialog.get_by_label("Épaisseur")
    assert slider.is_visible(), "set up: no field « Épaisseur » in the window"
    page.mouse.move(1, 300)
    page.wait_for_timeout(200)
    slider.evaluate("(e) => e.setAttribute('data-e09-probe', '1')")
    got_colour, got_height = _track(page, "[data-e09-probe]")

    context = browser.new_context(viewport={"width": SIZE[0], "height": SIZE[1]}, reduced_motion="reduce")
    refused = aide.guard_mockup(context)
    try:
        mock = context.new_page()
        aide.open_mockup(mock, "signature", theme)
        mock.mouse.move(1, 300)
        want_colour, want_height = _track(mock, ".dlg-o .range")
    finally:
        context.close()
    assert not refused, f"the mock-up made requests: {refused}"

    gaps = []
    if not aide.close_enough(got_colour, want_colour):
        gaps.append(f"colour of the track right of the thumb: application {got_colour}, mock-up {want_colour}")
    if abs(got_height - want_height) > 1:
        gaps.append(f"height of the track: application {got_height} px, mock-up {want_height} px")
    assert not gaps, f"slider « Épaisseur » of the Signature window, theme {theme}: " + " ; ".join(gaps)
