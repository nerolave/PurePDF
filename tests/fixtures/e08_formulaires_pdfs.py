"""PDF forms of step 08, lot D1 (recette 08, point 25): one fixture per kind of field.

Built by PyMuPDF, no binary file in git. Every page carries a text that names it.
The fixtures of lot D2 (signature field, push button, JavaScript) are here too.
"""

from __future__ import annotations

import time

import pymupdf

W = pymupdf

TABLE_NAMES = (
    "Investisseur 1 : nom et prénom",
    "Investisseur 1 : date d'entrée en relation",
    "Investisseur 2 : nom et prénom",
    "Investisseur 2 : date d'entrée en relation",
)
NATURE = ("Résidence principale", "Résidence secondaire", "Parts de SCI")
CHOICES = ("Paris", "Lyon", "Marseille")
COLOURS = ("Rouge", "Vert", "Bleu", "Jaune")


_FIELDS_CHECK = (
    "async (pred) => { const fields = (await Editor.api('/api/overlay/fields', {quiet: true})).fields;"
    " return {ok: !!new Function('fields', 'return (' + pred + ')(fields)')(fields), fields}; }")


def wait_fields(page, js_predicate: str, timeout: float = 10.0) -> list:
    """Poll GET /api/overlay/fields until ``js_predicate`` (a JS function of the
    list) is true; return the fields read then, fail past ``timeout`` seconds.

    Not page.wait_for_function: an async predicate returns a promise, truthy at
    once, so that wait returned before any write had arrived (B04 of step 08).
    """
    deadline = time.monotonic() + timeout
    while True:
        reply = page.evaluate(_FIELDS_CHECK, js_predicate)
        if reply["ok"]:
            return reply["fields"]
        if time.monotonic() > deadline:
            raise AssertionError(f"the fields never satisfied {js_predicate} in {timeout} s: {reply['fields']}")
        page.wait_for_timeout(50)


def _save(doc: pymupdf.Document) -> bytes:
    data = doc.tobytes(garbage=1, deflate=True)
    doc.close()
    return data


def _widget(page: pymupdf.Page, kind: int, name: str, rect, **attrs) -> None:
    widget = pymupdf.Widget()
    widget.field_type = kind
    widget.field_name = name
    widget.rect = pymupdf.Rect(rect)
    for key, value in attrs.items():
        setattr(widget, key, value)
    page.add_widget(widget)


def _export_value(doc: pymupdf.Document, page: pymupdf.Page, name: str, state: str) -> None:
    """Rename the on state of check box ``name`` (PyMuPDF writes /Yes) to ``state``."""
    for widget in page.widgets():
        if widget.field_name != name:
            continue
        for key in ("AP/N", "AP/D"):
            kind, value = doc.xref_get_key(widget.xref, key)
            if kind == "dict":
                doc.xref_set_key(widget.xref, key, value.replace("/Yes", "/" + state))
        doc.xref_set_key(widget.xref, "AS", "/Off")
        doc.xref_set_key(widget.xref, "V", "/Off")


def _radios_off(doc: pymupdf.Document) -> None:
    """No radio button on at the start (PyMuPDF writes the state it was given)."""
    for page in doc:
        for widget in page.widgets():
            if widget.field_type == W.PDF_WIDGET_TYPE_RADIOBUTTON:
                doc.xref_set_key(widget.xref, "AS", "/Off")
                kind, parent = doc.xref_get_key(widget.xref, "Parent")
                if kind == "xref":
                    doc.xref_set_key(int(parent.split()[0]), "V", "/Off")


def _pdf_name(text: str) -> str:
    """``text`` as the body of a PDF name: bytes of UTF-8 outside letters and digits as #XX."""
    return "".join(chr(b) if chr(b).isalnum() and b < 128 else "#%02X" % b for b in text.encode("utf-8"))


def _title(page: pymupdf.Page, text: str) -> None:
    page.insert_text((50, 40), text, fontsize=12)


def table_pdf() -> bytes:
    """A table of text fields, two investors by two columns, tab order by rows (/Tabs /R)."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    _title(page, "Tableau des investisseurs")
    # added column by column, so the order of the annotations is not the order of the rows
    for col, x in enumerate((50, 320)):
        for row, y in enumerate((80, 120)):
            name = TABLE_NAMES[row * 2 + col]
            page.insert_text((x, y - 4), name, fontsize=8)
            _widget(page, W.PDF_WIDGET_TYPE_TEXT, name, (x, y, x + 240, y + 20), field_value="")
    doc.xref_set_key(page.xref, "Tabs", "/R")
    return _save(doc)


def kinds_pdf() -> bytes:
    """Every kind of field on one page, one after the other (order of tabulation = order below).

    nom: text of one line; remarque: multiline, MaxLen 40; accord: check box of
    export value Oui; optin: check box of export value On; nature: radio group of
    three; ville: combo box, not editable; ville_libre: editable combo box;
    couleurs: list of multiple choice; fixe: read only text.
    """
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    _title(page, "Formulaire de tous les types")
    _widget(page, W.PDF_WIDGET_TYPE_TEXT, "nom", (50, 60, 300, 80), field_value="")
    _widget(page, W.PDF_WIDGET_TYPE_TEXT, "remarque", (50, 90, 300, 150), field_value="",
            field_flags=W.PDF_TX_FIELD_IS_MULTILINE, text_maxlen=40)
    _widget(page, W.PDF_WIDGET_TYPE_CHECKBOX, "accord", (50, 160, 66, 176))
    _widget(page, W.PDF_WIDGET_TYPE_CHECKBOX, "optin", (100, 160, 116, 176))
    for i, label in enumerate(NATURE):
        x = 50 + 150 * i
        page.insert_text((x + 20, 200), label, fontsize=9)
        _widget(page, W.PDF_WIDGET_TYPE_RADIOBUTTON, "Nature", (x, 188, x + 16, 204),
                field_value=_pdf_name(label))
    _widget(page, W.PDF_WIDGET_TYPE_COMBOBOX, "ville", (50, 220, 250, 240),
            choice_values=list(CHOICES), field_value="Paris")
    _widget(page, W.PDF_WIDGET_TYPE_COMBOBOX, "ville_libre", (300, 220, 500, 240),
            choice_values=list(CHOICES), field_value="Lyon", field_flags=W.PDF_CH_FIELD_IS_EDIT)
    _widget(page, W.PDF_WIDGET_TYPE_LISTBOX, "couleurs", (50, 260, 250, 330),
            choice_values=list(COLOURS), field_flags=W.PDF_CH_FIELD_IS_MULTI_SELECT)
    _widget(page, W.PDF_WIDGET_TYPE_TEXT, "fixe", (50, 350, 300, 370),
            field_value="Valeur fixe", field_flags=W.PDF_FIELD_IS_READ_ONLY)
    _export_value(doc, page, "accord", "Oui")
    _export_value(doc, page, "optin", "On")
    _radios_off(doc)
    return _save(doc)


def rotated_pdf() -> bytes:
    """Page 1 straight, page 2 rotated by 90 degrees; one text field and one check box on each."""
    doc = pymupdf.open()
    for i, rotation in enumerate((0, 90)):
        page = doc.new_page(width=595, height=842)
        _title(page, f"Page tournée de {rotation} degrés")
        _widget(page, W.PDF_WIDGET_TYPE_TEXT, f"texte{i + 1}", (60, 100, 300, 124), field_value="")
        _widget(page, W.PDF_WIDGET_TYPE_CHECKBOX, f"case{i + 1}", (60, 140, 78, 158))
        page.set_rotation(rotation)
    return _save(doc)


def readonly_pdf() -> bytes:
    """A read only text field and a read only check box beside an editable field."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    _title(page, "Champs en lecture seule")
    _widget(page, W.PDF_WIDGET_TYPE_TEXT, "libre", (50, 60, 300, 80), field_value="")
    _widget(page, W.PDF_WIDGET_TYPE_TEXT, "fixe", (50, 100, 300, 120), field_value="Valeur fixe",
            field_flags=W.PDF_FIELD_IS_READ_ONLY)
    _widget(page, W.PDF_WIDGET_TYPE_CHECKBOX, "case_fixe", (50, 140, 66, 156),
            field_flags=W.PDF_FIELD_IS_READ_ONLY)
    return _save(doc)


# ---- lot D2 ------------------------------------------------------------------------

def signature_pdf() -> bytes:
    """A signature field (lot D2) beside a text field."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    _title(page, "Champ de signature")
    _widget(page, W.PDF_WIDGET_TYPE_TEXT, "nom", (50, 60, 300, 80), field_value="")
    _widget(page, W.PDF_WIDGET_TYPE_SIGNATURE, "signature", (50, 120, 250, 180))
    return _save(doc)


def button_pdf() -> bytes:
    """A push button (lot D2: shown inert) beside a text field."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    _title(page, "Bouton poussoir")
    _widget(page, W.PDF_WIDGET_TYPE_TEXT, "nom", (50, 60, 300, 80), field_value="")
    _widget(page, W.PDF_WIDGET_TYPE_BUTTON, "envoyer", (50, 120, 150, 140), button_caption="Envoyer")
    return _save(doc)


def javascript_pdf() -> bytes:
    """A text field with a JavaScript format action and a document open action (lot D2)."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    _title(page, "Champ avec JavaScript")
    _widget(page, W.PDF_WIDGET_TYPE_TEXT, "montant", (50, 60, 300, 80), field_value="",
            script_format='AFNumber_Format(2, 0, 0, 0, "", true);',
            script_change='app.alert("changement");')
    js = doc.get_new_xref()
    doc.update_object(js, "<< /S /JavaScript /JS (app.alert\\('ouverture'\\);) >>")
    doc.xref_set_key(doc.pdf_catalog(), "OpenAction", f"{js} 0 R")
    return _save(doc)


def javascript_calc_pdf() -> bytes:
    """Two text fields, ``total`` computed by a JavaScript calculation from ``montant``.

    If any script ran, ``total`` would take a value and ``montant`` a format (3.00).
    """
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    _title(page, "Calcul en JavaScript")
    _widget(page, W.PDF_WIDGET_TYPE_TEXT, "montant", (50, 60, 300, 80), field_value="",
            script_format='AFNumber_Format(2, 0, 0, 0, "", true);',
            script_stroke='AFNumber_Keystroke(2, 0, 0, 0, "", true);')
    _widget(page, W.PDF_WIDGET_TYPE_TEXT, "total", (50, 100, 300, 120), field_value="",
            script_calc='event.value = this.getField("montant").value * 2;')
    return _save(doc)


def javascript_page_pdf() -> bytes:
    """JavaScript only in the additional actions of the page (open action of the page), no field script."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    _title(page, "JavaScript de la page")
    _widget(page, W.PDF_WIDGET_TYPE_TEXT, "nom", (50, 60, 300, 80), field_value="")
    doc.xref_set_key(page.xref, "AA", "<< /O << /S /JavaScript /JS (app.beep\\(0\\);) >> >>")
    return _save(doc)


def javascript_names_pdf() -> bytes:
    """JavaScript only in the name tree of the document (Names/JavaScript), no field script."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    _title(page, "JavaScript du document")
    _widget(page, W.PDF_WIDGET_TYPE_TEXT, "nom", (50, 60, 300, 80), field_value="")
    action = doc.get_new_xref()
    doc.update_object(action, "<< /S /JavaScript /JS (var x = 1;) >>")
    doc.xref_set_key(doc.pdf_catalog(), "Names", f"<< /JavaScript << /Names [ (init) {action} 0 R ] >> >>")
    return _save(doc)
