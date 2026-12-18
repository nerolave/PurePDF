"""Step 25, B25 (03/B22): a list box without value shows a blank greyed row above its choices.

Defect: the control of a list box (« couleur » of tests/fixtures/e03_pdfs.form_pdf, page 2) whose
value is none of its choices got a first option, empty, disabled and selected
(app/static/formulaire.js): a blank greyed row above Rouge, Vert, Bleu, that also took one of
the rows of the list, so that Bleu was out of view.

Expected: a list box without value says it plainly: its rows are its choices only, none
selected, all in view; a choice made is still written.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e03_pdfs

_READ = """(sel) => { const s = document.querySelector(sel);
  return {texts: [...s.options].map((o) => o.textContent), index: s.selectedIndex,
          selected: [...s.options].filter((o) => o.selected).length, size: s.size,
          multiple: s.multiple}; }"""


def test_a_list_box_without_value_shows_its_choices_only(page, ui):
    ui.open_bytes(page, "formulaire.pdf", e03_pdfs.form_pdf())
    ui.wait_open(page, "formulaire.pdf", 2)
    page.locator('.thumb[data-page="1"]').click()
    control = page.locator("#form-layer").get_by_label("couleur", exact=True)
    expect(control).to_be_visible()
    sel = '#form-layer select[aria-label="couleur"]'
    got = page.evaluate(_READ, sel)
    if got["multiple"]:
        raise RuntimeError(f"couleur is not a list box with one choice: {got}")
    assert got["texts"] == ["Rouge", "Vert", "Bleu"], got
    assert got["selected"] == 0 and got["index"] == -1, got
    assert got["size"] >= 3, got

    control.select_option("Vert")
    expect(control).to_have_value("Vert")
    expect(page.locator("#doc-modified")).to_be_visible()


def test_the_panel_list_box_without_value_shows_its_choices_only(page, ui):
    """Same rule in the Formulaire panel (app/static/overlay.js): no blank row for a list box."""
    ui.open_bytes(page, "formulaire.pdf", e03_pdfs.form_pdf())
    ui.wait_open(page, "formulaire.pdf", 2)
    ui.open_task(page, "Formulaire")
    panel = page.locator("#panel-form")
    control = panel.get_by_role("listbox", name="couleur")
    expect(control).to_be_visible()
    # the panel labels its controls by a wrapping <label>, not aria-label: read the element
    got = control.evaluate(_READ.replace("(sel) => { const s = document.querySelector(sel);", "(s) => {"))
    if got["multiple"]:
        raise RuntimeError(f"couleur is not a list box with one choice: {got}")
    assert got["texts"] == ["Rouge", "Vert", "Bleu"], got
    assert got["selected"] == 0 and got["index"] == -1, got
    assert got["size"] >= 3, got

    control.select_option("Vert")
    expect(control).to_have_value("Vert")
    expect(page.locator("#doc-modified")).to_be_visible()
