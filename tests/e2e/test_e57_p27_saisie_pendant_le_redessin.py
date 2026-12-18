"""Step 57, point 27 (seen by the lead on 2026-12-01, tests/e2e/test_e30_types_formats.py, whose
test typed the width of the border up to three times): the panel of the properties of a form field
(« Préparer ») is drawn again once a tooltip is saved, and a value typed at that moment in another
control of the panel is lost.

Cause, in the application (app/static/formprep.js, renderProps): the panel drawn again gives the
focus back to the same control, and its value when it was being typed, but not its selection. The
human who selected the width « 1 » to replace it types « 2 » into the new control, caret at an end:
« 12 » or « 21 » is written, not « 2 » (the probe of the lead's case read 12).

Expected: the panel drawn again while the text of a control is selected keeps that selection, so a
key typed then replaces it.
"""

from __future__ import annotations

from fixtures import e29_pdfs
from test_e30_types_formats import PROPS, _create, _mode, _one, _open, _until
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

WIDTH = "Épaisseur de la bordure (points)"


def test_a_selection_in_the_panel_survives_the_redraw_after_the_tooltip(page, ui):
    _open(page, ui, e29_pdfs.no_field_pdf())
    _mode(page, "Préparer").click()
    _create(page, "Signature", 100, 200)
    if _one(page, "Signature1")["props"]["border_width"] != 1:
        raise RuntimeError("precondition: the border of a new signature field is 1 point wide")

    held = []
    page.route("**/api/formprep/props", lambda route: held.append(route))
    tip = page.locator(PROPS).get_by_label("Info-bulle", exact=True)
    tip.fill("Signature du titulaire")
    tip.press("Enter")
    width = page.locator(PROPS).get_by_label(WIDTH, exact=True)
    width.click()
    width.press("Control+a")
    # precondition: the tooltip write held, the focus in the width « 1 », all of it selected by Ctrl+A
    # (a box of numbers tells no selection to the page)
    state = page.evaluate("(() => { const a = document.activeElement; return [a.getAttribute('aria-label'), a.value]; })()")
    if len(held) != 1 or state != [WIDTH, "1"]:
        raise RuntimeError(f"precondition: one tooltip write held ({len(held)}), the focus in the width « 1 » ({state})")
    page.evaluate("(p) => { document.querySelector(p + ' h3').e57old = true; }", PROPS)
    held[0].continue_()
    page.unroute("**/api/formprep/props")
    # the panel drawn again (its first heading is a new one), the focus in the width
    page.wait_for_function("(a) => { const h = document.querySelector(a[0] + ' h3'); const f = document.activeElement;"
                           " return h && !h.e57old && f && f.getAttribute('aria-label') === a[1]; }", arg=[PROPS, WIDTH])
    page.keyboard.press("2")
    page.keyboard.press("Enter")
    _until(page, "Editor.api('/api/formprep/fields').then(d => d.fields.some("
                 "f => f.name === 'Signature1' && f.props.tooltip === 'Signature du titulaire'))")
    _until(page, "Editor.api('/api/formprep/fields').then(d => d.fields.some("
                 "f => f.name === 'Signature1' && f.props.border_width !== 1))")
    assert _one(page, "Signature1")["props"]["border_width"] == 2, page.locator(PROPS).get_by_label(WIDTH, exact=True).input_value()
