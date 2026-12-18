"""An editable combo box whose choices are pairs (export "1", label "Cristalliance Avenir").

Bug seen by the human on 2026-12-03 (form « FC AV Arbitrage »): the field on the page showed
the export value « 1 » and its list showed « 1 » above each label. The page now shows the
label, the list proposes the labels only, and a label chosen writes its export value.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures import e08_formulaires_pdfs as f

PAIRS = [("0", "Choix du contrat"), ("1", "Cristalliance Avenir"), ("10", "Fipavie Premium")]


def _pairs_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 40), "Formulaire des paires", fontsize=12)
    widget = pymupdf.Widget()
    widget.field_type = pymupdf.PDF_WIDGET_TYPE_COMBOBOX
    widget.field_name = "contrat"
    widget.rect = pymupdf.Rect(50, 60, 300, 80)
    widget.choice_values = [list(p) for p in PAIRS]
    widget.field_value = "1"
    widget.field_flags = pymupdf.PDF_CH_FIELD_IS_EDIT
    page.add_widget(widget)
    data = doc.tobytes(garbage=1, deflate=True)
    doc.close()
    return data


def _open(page, ui):
    ui.open_bytes(page, "paires.pdf", _pairs_pdf())
    ui.wait_open(page, "paires.pdf", 1)
    page.wait_for_function("document.querySelectorAll('#form-layer .e08f-field').length > 0")
    return page.locator("#form-layer").get_by_label("contrat")


def _value(page):
    return f.wait_fields(page, "(fs) => true")[0]["value"]


def test_the_field_shows_the_label_and_the_list_proposes_labels_only(page, ui):
    field = _open(page, ui)
    expect(field).to_have_value("Cristalliance Avenir")
    shown = page.evaluate("""() => [...document.querySelectorAll('#form-layer datalist option')]
        .map((o) => [o.value, o.textContent])""")
    assert shown == [[label, ""] for _, label in PAIRS]


def test_a_label_chosen_writes_its_export_value_and_free_text_stays(page, ui):
    field = _open(page, ui)
    field.fill("Fipavie Premium")
    field.press("Enter")
    f.wait_fields(page, "(fs) => fs[0].value === '10'")
    expect(field).to_have_value("Fipavie Premium")
    field.fill("Autre contrat")
    field.press("Enter")
    f.wait_fields(page, "(fs) => fs[0].value === 'Autre contrat'")
    assert _value(page) == "Autre contrat"
