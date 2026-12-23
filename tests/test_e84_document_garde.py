"""Step 84: the copy that takes the place of the document after a reading keeps all of it: password,
fields, rotation, bookmarks, metadata; undo and redo give each state back; the routes ask the token."""

from __future__ import annotations

import urllib.error
import urllib.request

import pymupdf
import pytest

from app.engine import document, ocr
from fixtures import e05_pdfs

R = pymupdf.Rect


@pytest.fixture(autouse=True)
def _made_up(monkeypatch):
    monkeypatch.setattr(ocr, "_tessdata", lambda: "fake")
    monkeypatch.setattr(ocr, "_ocr_words", lambda _p, _t: [(R(30, 30, 80, 44), "Total")])
    yield
    document.close()


def rich_pdf(**save) -> bytes:
    doc = pymupdf.open("pdf", e05_pdfs.gray_png_pdf())
    doc.insert_pdf(pymupdf.open("pdf", e05_pdfs.gray_png_pdf()))
    doc[1].set_rotation(90)
    field = pymupdf.Widget()
    field.field_name, field.field_type, field.field_value = "nom", pymupdf.PDF_WIDGET_TYPE_TEXT, "Dupont"
    field.rect = R(20, 150, 120, 170)
    doc[0].add_widget(field)
    doc[0].add_text_annot((200, 100), "note")
    doc.set_toc([[1, "Debut", 1], [1, "Suite", 2]])
    doc.set_metadata({"title": "Mon scan"})
    return doc.tobytes(**save)


def _facts(doc) -> dict:
    return {"rotations": [p.rotation for p in doc], "fields": [(w.field_name, w.field_value) for w in doc[0].widgets()],
            "notes": [a.info["content"] for a in doc[0].annots(types=[pymupdf.PDF_ANNOT_TEXT])], "toc": doc.get_toc(),
            "title": doc.metadata["title"], "pixels": [p.get_pixmap(dpi=60).digest for p in doc]}


@pytest.mark.parametrize("protected", [False, True])
def test_everything_is_kept_through_the_reading_and_the_save(protected, tmp_path):
    save = dict(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="secret", owner_pw="maitre",
                permissions=pymupdf.PDF_PERM_PRINT) if protected else {}
    document.open_bytes(rich_pdf(**save), name="riche.pdf", password="secret" if protected else None)
    with document.locked() as doc:
        before = _facts(doc)
        assert before["fields"] == [("nom", "Dupont")] and before["rotations"] == [0, 90]
    assert ocr.recognise()["recognised"] == [0, 1]
    with document.locked() as doc:
        assert _facts(doc) == before
        assert all("Total" in p.get_text() for p in doc)
        at = doc[1].search_for("Total")[0] * doc[1].rotation_matrix  # as displayed
        assert abs(at.x0 - 30) < 4 and abs(at.y0 - 30) < 8
    document.undo()
    with document.locked() as doc:
        assert _facts(doc) == before and not any("Total" in p.get_text() for p in doc)
    document.redo()
    target = tmp_path / "sortie.pdf"
    document.save(str(target))
    with pymupdf.open(target) as out:
        assert bool(out.needs_pass) is protected
        if protected:
            assert out.authenticate("secret")
        assert _facts(out) == before and all("Total" in p.get_text() for p in out)


@pytest.mark.parametrize("path", ["/api/ocr/opening", "/api/ocr/progress"])
def test_the_routes_ask_the_token(make_server, path):
    server = make_server()
    base = server.page_url.split("/#")[0].split("#")[0].rstrip("/")
    with pytest.raises(urllib.error.HTTPError) as refused:
        urllib.request.urlopen(base + path)
    assert refused.value.code == 403
