"""Step 04, defect found by the ergonomics pass: two visible buttons named "Annuler".

While the panel "Corriger le texte" is open after a first correction, the page shows two
enabled buttons whose accessible name is exactly "Annuler": the one of the panel, which
closes the panel without changing anything (recipe 5), and the one of the toolbar, which
undoes the last correction of the document. Clicking the toolbar one to leave the panel
closes the panel just as the panel one does, with no message, and silently undoes the
previous correction; the next correction then empties the redo stack and the undone
correction is lost.

Expected: while the panel is open, a single visible button is named "Annuler", so that
"Annuler" in the panel cannot be taken for the undo of the document (for example the
panel button labelled "Annuler la correction", or any other distinct name).
"""

from __future__ import annotations

import contextlib

import pytest
from playwright.sync_api import expect

from fixtures import e04_pdfs
from test_e04_selection import activate, click_word, open_pdf


class PreconditionFailed(Exception):
    """A step before the checked assertion failed: not the reported defect, so the
    strict xfail (raises=AssertionError) does not take it for the defect."""


@contextlib.contextmanager
def precondition(what: str):
    try:
        yield
    except AssertionError as exc:
        raise PreconditionFailed(f"{what}: {exc}") from exc


def test_open_panel_shows_a_single_button_named_annuler(page, ui):
    with precondition("decor of the panel open after a first correction"):
        _open_panel_after_a_correction(page, ui)
    named = page.get_by_role("button", name="Annuler", exact=True)
    assert named.count() == 1, (
        f"{named.count()} visible buttons are named exactly 'Annuler' while the panel is open: "
        + repr(named.evaluate_all("els => els.map(e => (e.id || e.closest('[id]').id) + ':' + e.textContent)")))
    # the undo of the toolbar keeps its gesture under its longer name, and gets its short
    # name back once the panel is closed (step 23)
    undo = page.locator("#btn-undo")
    expect(undo).to_have_accessible_name("Annuler la dernière modification")
    expect(undo).to_be_enabled()
    named.click()
    expect(page.locator("#panel-textedit").get_by_label("Nouveau texte")).to_be_hidden()
    expect(undo).to_have_accessible_name("Annuler")
    expect(undo).to_have_attribute("title", "Annuler\u00a0: correction du texte (Ctrl+Z)")


def _open_panel_after_a_correction(page, ui):
    data = e04_pdfs.base14_pdf()
    open_pdf(page, ui, "b.pdf", data)
    activate(page, ui=ui)
    click_word(page, data, "Facture")
    field = page.get_by_label("Nouveau texte")
    expect(field).to_have_value("Facture")
    field.fill("Avoir")
    field.press("Enter")
    expect(page.locator(".message.success").last).to_have_text("Texte remplacé.")
    click_word(page, data, "mois")
    expect(field).to_have_value("mois")
    # Preconditions, read on the decor: the panel is open with its closing button, and the
    # undo button of the toolbar is visible and enabled (there is a correction to undo).
    panel = page.locator("#panel-textedit")
    expect(panel).to_be_visible()
    expect(panel.get_by_role("button").last).to_be_visible()
    expect(page.locator("#btn-undo")).to_be_visible()
    expect(page.locator("#btn-undo")).to_be_enabled()
