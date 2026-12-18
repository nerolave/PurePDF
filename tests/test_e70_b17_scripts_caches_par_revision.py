"""Step 70, B17 (reported by step 69): ``has_stray`` read every object of the file at every call
(every write of a field, every ``GET /api/javascript`` of an allowed file). Expected: kept for the
revision of the document (key ``_content_key``; key None: searched in full at every call). The
cache never weakens B14 nor the refusal ``javascript_stray``: any new revision of the document
searches again, so pages inserted that bring a /JS in an action not of type JavaScript are still
found (refused, the JavaScript off).
"""
from __future__ import annotations

import pymupdf

from app.engine import document, pages
from app.engine import javascript as js
from fixtures import e68_pdfs as f
from test_e68_javascript_moteur import _call, _fields, _fill

FORGE = 'this.getField("produit_b4_l1").value = "FORGE";'


def _stray_pdf() -> bytes:
    """One page with a field whose format is a /JS in an action of type /Foo (as e69_b14)."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    w = pymupdf.Widget()
    w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    w.field_name = "piege"
    w.rect = pymupdf.Rect(230, 60, 430, 78)
    w.field_value = "x"
    page.add_widget(w)
    code = FORGE.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    doc.xref_set_key(w.xref, "AA", "<</F <</S/Foo/JS (%s)>> >>" % code)
    return doc.tobytes()


def _counted(monkeypatch) -> list[int]:
    calls = [0]
    real = js._mu.pdf_load_object

    def counting(*args):
        calls[0] += 1
        return real(*args)

    monkeypatch.setattr(js._mu, "pdf_load_object", counting)
    return calls


def test_a_second_request_without_change_reads_no_object_again(make_server, monkeypatch):
    server = make_server()
    document.open_bytes(f.human_scripts_pdf(), name="recueil.pdf")
    calls = _counted(monkeypatch)
    status, state = _call(server, "/api/javascript", {"allowed": True})
    assert status == 200 and state["allowed"] is True and state["stray"] is False
    searched = calls[0]
    assert searched > 0  # the first search of this revision reads the objects
    with document.locked() as doc:
        assert js.has_stray(doc) is False
        assert js.allowed(next(iter(js._choice)), doc) is True  # as a write of a field asks
    assert calls[0] == searched, "the objects were read again without any change of the document"
    status, state = _call(server, "/api/javascript")
    assert status == 200 and state["allowed"] is True and state["stray"] is False
    assert calls[0] == searched, "GET /api/javascript read the objects again without any change"


def test_a_document_object_out_of_the_open_one_is_searched_at_every_call(monkeypatch):
    doc = pymupdf.open("pdf", f.human_scripts_pdf())
    calls = _counted(monkeypatch)
    assert js.has_stray(doc) is False
    searched = calls[0]
    assert js.has_stray(doc) is False
    assert calls[0] == 2 * searched


def test_pages_inserted_with_a_stray_script_are_still_found_and_refused(make_server):
    server = make_server()
    document.open_bytes(f.human_scripts_pdf(), name="recueil.pdf")
    status, state = _call(server, "/api/javascript", {"allowed": True})
    assert status == 200 and state["allowed"] is True and state["stray"] is False
    _fill(server, {"produit_b4_l1": "2"})  # kept for this revision: has_stray False is cached
    pages.insert([(_stray_pdf(), "piege.pdf")], None, 0)
    status, state = _call(server, "/api/javascript")
    assert status == 200 and state["stray"] is True and state["allowed"] is False
    status, reply = _call(server, "/api/javascript", {"allowed": True, "confirm": True})
    assert status == 409 and reply["error"] == "javascript_stray"
    with document.locked() as doc:
        assert js.active(doc) is False
    by = _fields(server)[1]
    assert by["produit_b4_l1"]["value"] != "FORGE"
