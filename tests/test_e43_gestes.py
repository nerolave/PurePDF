"""Step 43, point 5: after each gesture on a settled document, the image of each page is the one
the same gesture gives on the file as it is. The gestures go through the server, as the page
sends them: fill a text field, a multiline one, a check box, a radio button, a combo box, a list;
undo then redo; turn, move, delete a page; create, move and resize a field in « Préparer ».

« The file as it is »: the same PDF opened by the engine that sees no flag
(``e43_pdfs.world(False)``, over the whole world).
"""

from __future__ import annotations

import pytest

from app.engine import document
from fixtures import e03_pdfs, e08_formulaires_pdfs, e43_pdfs

KINDS = e43_pdfs.flagged(e08_formulaires_pdfs.kinds_pdf())  # one page, every kind of field
TWO_PAGES = e43_pdfs.flagged(e03_pdfs.form_pdf())  # two pages of fields


def _ok(answer):
    status, body = answer
    assert status == 200, (status, body)
    return body


def _fields(server) -> dict:
    return _ok(e43_pdfs.call(server, "/api/overlay/fields"))


def _fill(name: str, value, kind: str | None = None):
    def gesture(server):
        listed = _fields(server)
        field = [f for f in listed["fields"] if f["name"] == name and (kind is None or f["kind"] == kind)][0]
        _ok(e43_pdfs.call(server, "/api/overlay/field", {"page": field["page"], "xref": field["xref"],
                                                          "value": value, "doc_token": listed["doc_token"]}))
    return gesture


def _undo_redo(server):
    _fill("nom", "Dupont")(server)
    _ok(e43_pdfs.call(server, "/api/document/undo", {}))
    _ok(e43_pdfs.call(server, "/api/document/redo", {}))


def _post(path: str, body: dict):
    def gesture(server):
        _ok(e43_pdfs.call(server, path, body))
    return gesture


def _prep(path: str, make):
    def gesture(server):
        listed = _fields(server)
        nom = [f for f in listed["fields"] if f["name"] == "nom"][0]
        _ok(e43_pdfs.call(server, path, {**make(nom), "doc_token": listed["doc_token"]}))
    return gesture


GESTURES = {
    "texte": (KINDS, _fill("nom", "Dupont")),
    "plusieurs_lignes": (KINDS, _fill("remarque", "ligne une\nligne deux")),
    "case": (KINDS, _fill("accord", True)),
    "bouton_radio": (KINDS, _fill("Nature", True, "radio")),
    "liste_deroulante": (KINDS, _fill("ville", "Lyon")),
    "liste": (KINDS, _fill("couleurs", ["Vert", "Bleu"])),
    "annuler_retablir": (KINDS, _undo_redo),
    "tourner": (TWO_PAGES, _post("/api/pages/rotate", {"pages": [0], "delta": 90})),
    "deplacer_page": (TWO_PAGES, _post("/api/pages/move", {"pages": [1], "before": 0})),
    "supprimer_page": (TWO_PAGES, _post("/api/pages/delete", {"pages": [0]})),
    "creer_champ": (KINDS, _prep("/api/formprep/create", lambda nom: {
        "page": 0, "kind": "text", "rect": [300, 400, 500, 420]})),
    "deplacer_champ": (KINDS, _prep("/api/formprep/move", lambda nom: {
        "page": 0, "xrefs": [nom["xref"]], "delta": [20, 30]})),
    "redimensionner_champ": (KINDS, _prep("/api/formprep/rect", lambda nom: {
        "page": 0, "xref": nom["xref"], "rect": [50, 60, 400, 90]})),
}


def _world(server, data: bytes, gesture, settled: bool) -> list:
    document.close()
    # the whole world in its block: undo, redo and « Préparer » reopen the document (B02)
    with e43_pdfs.world(settled):
        document.open_bytes(data, name="formulaire.pdf")
        with document.locked() as doc:
            assert e43_pdfs.flag_of(doc) is (not settled)
        gesture(server)
        assert document.info()["modified"] is True
        return e43_pdfs.images()  # checks the world first


# Gaps of the step, reported to the arbiter (strict: each one fails today; the day it passes, the
# mark goes). « liste » went at tour 4 (B12): every widget an operation touches is redrawn by
# MuPDF after it, so the list box filled shows empty, as on the file as it is.
# « deplacer_page », « supprimer_page »: ``Document.select``
# (pages.py) drops the whole /AcroForm, flag included, so the file as it is shows from then on the
# appearances of origin of its fields, the settled document the ones MuPDF redrew (on the form of
# the human, 11 pages of 27 differ after a move).
GAPS = {
    "deplacer_page": "Document.select drops /AcroForm: the file as it is shows its appearances of origin",
    "supprimer_page": "Document.select drops /AcroForm: the file as it is shows its appearances of origin",
}


@pytest.mark.parametrize("name", [
    pytest.param(n, marks=pytest.mark.xfail(strict=True, raises=AssertionError, reason=GAPS[n])) if n in GAPS else n
    for n in GESTURES])
def test_a_gesture_gives_the_image_of_the_file_as_it_is(make_server, name):
    server = make_server()
    data, gesture = GESTURES[name]
    before = _world(server, data, gesture, False)
    after = _world(server, data, gesture, True)
    differing = [i for i, (a, b) in enumerate(zip(before, after)) if a != b]
    assert len(before) == len(after) and not differing, f"{name}: pages {differing} differ"


@pytest.mark.parametrize("name", ["deplacer_page", "supprimer_page"])
def test_a_settled_page_keeps_its_image_through_a_move_or_a_deletion(make_server, name):
    """What the settled document shows instead: each page that stays keeps its image."""
    server = make_server()
    data, gesture = GESTURES[name]
    document.open_bytes(data, name="formulaire.pdf")
    before = e43_pdfs.images()
    gesture(server)
    after = e43_pdfs.images()
    assert after == ([before[1], before[0]] if name == "deplacer_page" else [before[1]])
