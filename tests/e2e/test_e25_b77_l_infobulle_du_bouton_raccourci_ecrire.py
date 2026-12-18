"""Step 25, ergonomics pass of tour 1: the tooltip of « Écrire » in the pill of « Cocher » is the instruction.

Defect: at 1024 px the pill of « Cocher » shortens « Écrire les marques » to « Écrire » and drops
« Dans un carré » (core.js fitToolPill, B70). The shortened button has no title of its own; the
fix gives the whole pill the title « Cliquez sur une case dessinée » (the instruction it hides).
A title is inherited: hovering « Écrire » (and the list « Coche ») shows « Cliquez sur une case
dessinée », a tooltip that does not say what the button does and does not give its whole label.

Expected (the short labels must stay understood, their tooltip says the whole text): the tooltip
shown over the shortened « Écrire » names its whole action, « Écrire les marques ».
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e08_cocher_pdfs


class Precondition(Exception):
    """A step before the assertion failed: not the reported defect."""


# the title the browser shows over an element: its own, else the one of its nearest ancestor
TOOLTIP = """(b) => { for (let e = b; e; e = e.parentElement) { const t = e.getAttribute('title'); if (t !== null) return t; } return null; }"""


def test_the_tooltip_of_the_short_ecrire_says_its_whole_label(page, ui):
    page.set_viewport_size({"width": 1024, "height": 760})
    ui.open_bytes(page, "form.pdf", e08_cocher_pdfs.form_pdf())
    ui.wait_open(page, "form.pdf", 3)
    ui.command(page, "Cocher").click()
    group = page.get_by_role("group", name="Outil Cocher")
    try:
        expect(group).to_be_visible()
    except AssertionError as exc:
        raise Precondition(f"the pill of Cocher does not show: {exc}") from None
    page.wait_for_timeout(300)
    write = group.get_by_role("button", name="Écrire les marques", exact=True)
    shown = write.inner_text().strip()
    if shown != "Écrire":
        raise Precondition(f"the label is not shortened at 1024 px: {shown!r}")

    tip = write.evaluate(TOOLTIP)
    assert tip and "les marques" in tip, (
        f"the tooltip over the shortened « Écrire » is {tip!r}, not its whole label « Écrire les marques »")
