"""Step 28, B06 of step 27 (recette 28, points 1 to 3): a text of the tool Texte that would
leave the page is refused by a code, never written, never a 500.

Before this step a plain text (Helvetica, no formatting) past the edge was written and cut at
the edge without a word, and a formatted one (bold, several passages) made
``richtext._OffPage`` leave the engine raw: the route answered 500. Decision of the human of
2026-11-20 (fiche 28): the plain text is refused too, by the same code.

Each refusal is checked to leave the document as it was: its bytes (the /ID of the trailer
left out), the list of /api/textlayer/list, the revision, « modifié » and the history; Ctrl+Z
(``document.undo``, what the page calls by /api/document/undo) then undoes the last real action
and Ctrl+Y redoes nothing that was refused. Pages: tests/fixtures/e28_pdfs.py (A4 turned by 0,
90, 180, 270 degrees, and a page whose CropBox is smaller than its MediaBox).
"""

from __future__ import annotations

import re
from pathlib import Path

import httpx
import pymupdf
import pytest

from app.engine import document, textlayer
from app.engine.document import DocumentError
from fixtures import e28_pdfs

ROOT = Path(__file__).resolve().parents[1]
_NO_ID = re.compile(rb"/ID\[<[0-9A-Fa-f]*><[0-9A-Fa-f]*>\]")
LONG = "mot " * 30 + "fin"  # about 480 pt at 20 pt: longer than what is left of any page here
CODE = "textlayer_off_page"  # the code of the refusal (app/engine/textlayer.py)
PAGES = {"droite": 0, "90": 1, "180": 2, "270": 3, "recadree": e28_pdfs.CROPPED}


def _open() -> None:
    document.close()
    document.open_bytes(e28_pdfs.turned_pdf(), name="e28.pdf")


def _at(page_no: int, sx: float, sy: float) -> tuple[float, float]:
    """The point of the unrotated page (what the page sends) of the displayed point (sx, sy)."""
    with document.locked() as doc:
        p = pymupdf.Point(sx, sy) * doc[page_no].derotation_matrix
    return round(p.x, 3), round(p.y, 3)


def _size(page_no: int) -> tuple[float, float]:
    with document.locked() as doc:
        r = doc[page_no].rect
    return r.width, r.height


def _body(page_no: int, sx: float, sy: float, text: str = "Bonjour", **extra) -> dict:
    x, y = _at(page_no, sx, sy)
    return {"page": page_no, "x": x, "y": y, "text": text, "font": "helv", "size": 20,
            "color": "#1e3c8c", **extra}


def _runs(text_a: str, text_b: str, size_b: float = 20) -> dict:
    """Two passages: the first plain, the second bold and red (a text of version 2)."""
    a = {"text": text_a, "font": "helv", "size": 20, "color": "#1e3c8c", "bold": False,
         "italic": False, "underline": False}
    b = {"text": text_b, "font": "helv", "size": size_b, "color": "#c81e1e", "bold": True,
         "italic": False, "underline": False}
    return {"text": text_a + text_b, "runs": [a, b]}


def _state() -> tuple:
    with document.locked() as doc:
        content = _NO_ID.sub(b"", doc.tobytes(no_new_id=True))
        listed = textlayer.list_objects(None)["objects"]
    i = document.info()
    return (content, listed, i["revision"], i["modified"], i["can_undo"], i["undo_label"], i["can_redo"])


def _refused(fn, body) -> None:
    before = _state()
    with pytest.raises(DocumentError) as err:
        fn(body)
    assert (err.value.code, err.value.status) == (CODE, 422), (err.value.code, err.value.detail)
    after = _state()
    assert after[1:] == before[1:], "list, revision, modified or history changed by a refusal"
    assert after[0] == before[0], "the content of the document changed by a refusal"


def _texts() -> list:
    return sorted(o["settings"]["text"] for o in textlayer.list_objects(None)["objects"] if o["editable"])


# ---- point 1: add ---------------------------------------------------------------------------

KINDS = {
    "simple": lambda: {},
    "gras": lambda: {"bold": True},
    "souligne_centre": lambda: {"underline": True, "align": "centre"},
    "passages": lambda: _runs("Début ", LONG),
}


@pytest.mark.parametrize("where", list(PAGES))
@pytest.mark.parametrize("kind", list(KINDS))
def test_add_past_the_right_edge_is_refused(kind, where):
    _open()
    page_no = PAGES[where]
    w, _h = _size(page_no)
    body = _body(page_no, w - 150, 100, **{"text": LONG, **KINDS[kind]()})
    _refused(textlayer.add, body)
    assert _texts() == []


@pytest.mark.parametrize("where", list(PAGES))
def test_add_of_lines_below_the_bottom_is_refused(where):
    _open()
    page_no = PAGES[where]
    _w, h = _size(page_no)
    _refused(textlayer.add, _body(page_no, 40, h - 50, "un\ndeux\ntrois\nquatre"))


def test_add_just_outside_the_cropbox_but_inside_the_mediabox_is_refused():
    _open()
    page_no = e28_pdfs.CROPPED
    w, _h = _size(page_no)
    # the visible area is the CropBox: 60 pt of MediaBox are left on the right, hidden
    _refused(textlayer.add, _body(page_no, w - 30, 200, "Bordure"))


# ---- point 2: edit and move ---------------------------------------------------------------

def _first(page_no: int, **extra) -> str:
    w, _h = _size(page_no)
    return textlayer.add(_body(page_no, w - 200, 120, "Court", **extra))["id"]


EDITS = {
    "allonge": lambda: {"text": LONG},
    "taille": lambda: {"size": 120},
    "agrandi_passage": lambda: _runs("Court", " et grand", size_b=110),
    "allonge_gras": lambda: {"text": LONG, "bold": True},
}


@pytest.mark.parametrize("where", ["droite", "90", "270"])
@pytest.mark.parametrize("change", list(EDITS))
def test_edit_that_makes_the_text_leave_the_page_is_refused(change, where):
    _open()
    page_no = PAGES[where]
    ident = _first(page_no)
    _refused(textlayer.edit, {"page": page_no, "id": ident, **EDITS[change]()})
    assert _texts() == ["Court"]


@pytest.mark.parametrize("where", ["droite", "90", "270"])
@pytest.mark.parametrize("bold", [False, True], ids=["simple", "gras"])
@pytest.mark.parametrize("side", ["droite", "bas"])
def test_move_partly_off_the_page_is_refused(side, bold, where):
    _open()
    page_no = PAGES[where]
    ident = _first(page_no, bold=bold)
    w, h = _size(page_no)
    sx, sy = (w - 20, 120) if side == "droite" else (w - 200, h - 8)
    x, y = _at(page_no, sx, sy)
    _refused(textlayer.move, {"page": page_no, "id": ident, "x": x, "y": y})


# ---- point 3: the history after a refusal --------------------------------------------------

def test_undo_after_a_refusal_undoes_the_last_real_action_and_redo_nothing_refused():
    _open()
    first = _first(0)
    second = textlayer.edit({"page": 0, "id": first, "text": "Modifié"})["id"]
    assert document.info()["undo_label"] == "Modification du texte"
    _refused(textlayer.move, {"page": 0, "id": second, "x": 580, "y": 120})
    _refused(textlayer.edit, {"page": 0, "id": second, "text": LONG, "bold": True})
    _refused(textlayer.add, _body(0, 450, 300, LONG, underline=True))
    document.undo()  # Ctrl+Z: the edit, the last action really made
    assert _texts() == ["Court"]
    assert document.info()["undo_label"] == "Ajout de texte"
    document.redo()  # Ctrl+Y: the edit again, nothing refused comes back
    assert _texts() == ["Modifié"]
    info = document.info()
    assert not info["can_redo"] and info["undo_label"] == "Modification du texte"
    with pytest.raises(DocumentError) as err:
        document.redo()
    assert err.value.code == "nothing_to_redo"


# ---- the routes: 422 with the code, never 500 -------------------------------------------------

def test_routes_answer_422_with_the_code_and_change_nothing(make_server):
    server = make_server()
    with httpx.Client(base_url=server.url, headers=server.headers(), timeout=60) as client:
        r = client.post("/api/document/open-file",
                        files={"file": ("e28.pdf", e28_pdfs.turned_pdf(), "application/pdf")})
        assert r.status_code == 200, r.text
        r = client.post("/api/textlayer/add", json=_body(0, 400, 120, "Court", bold=True))
        assert r.status_code == 200, r.text
        ident = r.json()["id"]
        listed = client.post("/api/textlayer/list", json={}).json()
        info = client.get("/api/document").json()
        bodies = [("/api/textlayer/add", _body(0, 450, 300, LONG)),
                  ("/api/textlayer/add", _body(1, 700, 300, LONG, bold=True)),
                  ("/api/textlayer/add", _body(3, 300, 300, **_runs("Début ", LONG))),
                  ("/api/textlayer/edit", {"page": 0, "id": ident, "text": LONG}),
                  ("/api/textlayer/move", {"page": 0, "id": ident, "x": 585, "y": 120})]
        for path, body in bodies:
            r = client.post(path, json=body)
            assert r.status_code == 422 and r.json().get("error") == CODE, (path, r.status_code, r.text)
        assert client.post("/api/textlayer/list", json={}).json() == listed
        after = client.get("/api/document").json()
        keys = ("revision", "modified", "can_undo", "undo_label", "can_redo")
        assert {k: after[k] for k in keys} == {k: info[k] for k in keys}


# ---- the message of the page ---------------------------------------------------------------------

def test_the_page_says_what_to_do_in_french():
    source = (ROOT / "app" / "static" / "overlay.js").read_text(encoding="utf-8")
    start = source.index("const MESSAGES = {")
    block = source[start:source.index("};", start)]
    line = next((ln for ln in block.splitlines() if ln.strip().startswith(CODE + ":")), None)
    assert line is not None, "no French message for the code of a text that would leave the page"
    phrase = line.split(":", 1)[1]
    assert "page" in phrase and "réduisez" in phrase and "déplacez" in phrase, phrase
