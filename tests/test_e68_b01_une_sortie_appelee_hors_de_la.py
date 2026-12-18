"""Step 68, defect B01: an output called outside the shim is neither refused nor said.

``this`` in a script run through the shim is a copy of the document, so
``Object.getPrototypeOf(this).mailDoc()`` reached MuPDF's own document; ``this.app`` and the global
object reached MuPDF's own ``app``; and a format script is run by MuPDF itself when it draws a
field, with MuPDF's ``app``. Recette 68, point 4: an output never runs and a message says it was
refused, whatever the path. Every output of MuPDF goes through the document event callback
(``pdf_event_issue_*``), so the Editor refuses them there, and the outputs MuPDF lacks are
defined as refusals on its real objects.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import javascript
from fixtures import e68_pdfs as f

_CALC_PATHS = {
    "prototype of this, mailDoc": ("Object.getPrototypeOf(this).mailDoc();", "mail"),
    "prototype of app, launchURL": ("Object.getPrototypeOf(app).launchURL('http://x');", "adresse web"),
    "this.app, launchURL": ("this.app.launchURL('http://x');", "adresse web"),
    "global object, launchURL": ("(function(){return this;})().app.launchURL('http://x');", "adresse web"),
    "global object, print": ("(function(){return this;})().print();", "impression"),
    "prototype of app, execMenuItem": ("Object.getPrototypeOf(app).execMenuItem('Save');", "commande de menu"),
    "global object, submitForm": ("(function(){return this;})().submitForm('http://x');", "envoi du formulaire"),
}

_FORMAT_PATHS = {
    "format, app.launchURL": ("app.launchURL('http://x');", "adresse web"),
    "format, this.mailDoc": ("this.mailDoc();", "mail"),
    "format, app.execMenuItem": ("app.execMenuItem('Save');", "commande de menu"),
    "format, this.submitForm": ("this.submitForm('http://x');", "envoi du formulaire"),
    "format, global object": ("(function(){return this;})().app.launchURL('http://x');", "adresse web"),
}


def _xref(doc, name):
    return next(w.xref for w in doc[0].widgets() if w.field_name == name)


def _change(doc, name, value):
    pdf = pymupdf._as_pdf_document(doc)
    xref = _xref(doc, name)
    obj = pymupdf.mupdf.pdf_new_indirect(pdf, xref, 0)
    previous = javascript.field_value(doc, xref)
    pymupdf.mupdf.pdf_set_field_value(pdf, obj, value, 1)
    javascript.run_change(doc, xref, previous)
    return javascript.take_messages()


def _refused(messages):
    return [m["text"] for m in messages if m["kind"] == "refused"]


@pytest.mark.parametrize("path", list(_CALC_PATHS))
def test_an_output_reached_from_a_calculation_outside_the_shim_is_refused_and_said(path):
    code, what = _CALC_PATHS[path]
    doc = pymupdf.open("pdf", f._form({"produit_b4_l4": code + "event.value='done';"}))
    javascript.take_messages()
    javascript.activate(doc)
    messages = _change(doc, "produit_b4_l1", "2")
    assert what in _refused(messages), messages
    # the script went on after the refusal: nothing threw
    assert javascript.field_value(doc, _xref(doc, "produit_b4_l4")) == "done", messages


@pytest.mark.parametrize("path", list(_FORMAT_PATHS))
def test_an_output_of_a_format_script_run_by_mupdf_is_refused_and_said(path):
    code, what = _FORMAT_PATHS[path]
    doc = pymupdf.open("pdf", f.human_scripts_pdf())
    doc.xref_set_key(_xref(doc, "produit_b4_l1"), "AA",
                     f"<< /F << /S /JavaScript /JS {f.pdf_string(code)} >> >>")
    javascript.take_messages()
    javascript.activate(doc)
    messages = _change(doc, "produit_b4_l1", "2")
    assert what in _refused(messages), messages


def test_an_alert_of_a_format_script_run_by_mupdf_is_said():
    doc = pymupdf.open("pdf", f.human_scripts_pdf())
    doc.xref_set_key(_xref(doc, "produit_b4_l1"), "AA",
                     "<< /F << /S /JavaScript /JS (app.alert\\('Bonjour du format'\\);) >> >>")
    javascript.take_messages()
    javascript.activate(doc)
    messages = _change(doc, "produit_b4_l1", "2")
    assert {"kind": "alert", "text": "Bonjour du format"} in messages, messages
