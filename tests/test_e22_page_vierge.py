"""Step 22, recipe point 8 (and the route, point 9): the blank document, proved without the page.

One blank A4 portrait page (595 x 842 points), without text, image, annotation or field, without
a path, named « Sans titre.pdf », not modified; ``document.apply`` makes it modified, undoing
that change makes it unmodified again; saving it under a path writes a temporary file then
replaces the target (convention 4); replacing a modified document is refused with
``unsaved_changes`` unless a discard was agreed for its state; the creation writes no file.
"""

from __future__ import annotations

import json
import os
import tempfile
import urllib.error
import urllib.request

import pymupdf
import pytest

from app import versions
from app.engine import document
from app.engine.document import DocumentError
from fixtures import e01_pdfs


def vierge():
    from app.engine import vierge as module  # absent before step 22: the test fails there
    return module


def _add_text(doc):
    doc[0].insert_text((72, 100), "Bonjour la page vierge", fontsize=14)


def test_blank_document_is_one_empty_a4_page_unnamed_and_not_modified(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    def no_write(*args, **kwargs):
        raise AssertionError("the creation of the blank document wrote a file")

    monkeypatch.setattr(tempfile, "mkstemp", no_write)
    monkeypatch.setattr(os, "replace", no_write)
    info = vierge().new_blank()
    assert list(tmp_path.iterdir()) == []
    assert info["open"] is True
    assert info["name"] == "Sans titre.pdf"
    assert info["path"] is None
    assert info["page_count"] == 1
    assert info["modified"] is False
    assert info["can_undo"] is False and info["can_redo"] is False
    assert info["signed"] is False and info["encrypted"] is False
    with document.locked() as doc:
        page = doc[0]
        assert (page.rect.width, page.rect.height) == (595, 842)
        assert page.rotation == 0
        assert page.get_text().strip() == ""
        assert page.get_images() == []
        assert list(page.annots()) == []
        assert list(page.widgets()) == []
        assert page.get_drawings() == []
        assert not doc.needs_pass and not (doc.metadata or {}).get("encryption")


def test_a_change_makes_it_modified_and_undoing_it_unmodified():
    vierge().new_blank()
    document.apply("test_text", _add_text, label="Texte")
    assert document.info()["modified"] is True
    info = document.undo()
    assert info["modified"] is False
    assert info["can_undo"] is False
    assert info["can_redo"] is True


def test_save_needs_a_path_then_writes_by_a_temporary_file(tmp_path, monkeypatch):
    vierge().new_blank()
    document.apply("test_text", _add_text, label="Texte")
    with pytest.raises(DocumentError) as refused:
        document.save()
    assert refused.value.code == "needs_path"
    target = tmp_path / "Sans titre.pdf"
    moves = []
    real_replace = os.replace

    def watched(src, dst):
        moves.append((str(src), str(dst), os.path.exists(dst)))
        real_replace(src, dst)

    monkeypatch.setattr(os, "replace", watched)
    info = document.save(str(target))
    assert len(moves) == 1
    src, dst, existed = moves[0]
    assert os.path.dirname(src) == str(tmp_path) and src != dst and not existed
    assert os.path.abspath(dst) == str(target)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["Sans titre.pdf"]
    assert info["path"] == str(target) and info["name"] == "Sans titre.pdf"
    assert info["modified"] is False
    with pymupdf.open(target) as written:
        assert written.page_count == 1
        assert (written[0].rect.width, written[0].rect.height) == (595, 842)
        assert "Bonjour la page vierge" in written[0].get_text()
    # its own file from now on: « Enregistrer » writes it without a path
    document.apply("test_text", _add_text, label="Texte")
    document.save()
    assert len(moves) == 2 and moves[1][2] is True


def test_replacing_a_modified_document_is_refused_unless_agreed_for_its_state(tmp_path):
    original = tmp_path / "origine.pdf"
    original.write_bytes(e01_pdfs.multi_page_pdf())
    before = original.read_bytes()
    document.open_path(str(original))
    document.apply("test_text", _add_text, label="Texte")
    asked = document.info()["revision"]
    with pytest.raises(DocumentError) as refused:
        vierge().new_blank()
    assert refused.value.code == "unsaved_changes" and refused.value.status == 409
    assert document.info()["name"] == "origine.pdf" and document.info()["modified"] is True
    # a change made after the question: the discard given on the older state does not hold
    document.apply("test_text", _add_text, label="Texte")
    with pytest.raises(DocumentError) as again:
        vierge().new_blank(discard=True, revision=asked)
    assert again.value.code == "unsaved_changes"
    assert document.info()["name"] == "origine.pdf"
    info = vierge().new_blank(discard=True, revision=document.info()["revision"])
    assert info["name"] == "Sans titre.pdf" and info["modified"] is False
    assert original.read_bytes() == before


def test_an_unmodified_document_is_replaced_without_question(tmp_path):
    document.open_bytes(e01_pdfs.simple_pdf(), name="simple.pdf")
    info = vierge().new_blank()
    assert info["name"] == "Sans titre.pdf" and info["page_count"] == 1


@pytest.mark.parametrize("make", ["encrypted", "signed"])
def test_protected_or_signed_pdf_replaced_leaves_no_protection(make):
    if make == "encrypted":
        document.open_bytes(e01_pdfs.encrypted_pdf(), name="protege.pdf", password=e01_pdfs.PASSWORD)
        assert document.info()["encrypted"] is True
    else:
        document.open_bytes(e01_pdfs.signed_pdf(), name="signe.pdf")
        assert document.info()["signed"] is True
    info = vierge().new_blank()
    assert info["encrypted"] is False and info["signed"] is False and info["unknown_owner"] is False
    assert document._s.password is None and document._s.encryption is None


def _post(server, path, body):
    request = urllib.request.Request(server.url + path, data=json.dumps(body).encode(), method="POST",
                                     headers={**server.headers(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=10) as reply:
            return reply.status, json.load(reply)
    except urllib.error.HTTPError as exc:
        return exc.code, json.load(exc)


def test_route_opens_the_blank_document_and_refuses_unsaved_changes(make_server):
    server = make_server()
    status, data = _post(server, "/api/blank", {})
    assert status == 200 and data["name"] == "Sans titre.pdf" and data["modified"] is False
    document.apply("test_text", _add_text, label="Texte")
    status, data = _post(server, "/api/blank", {"discard": False})
    assert status == 409 and data["error"] == "unsaved_changes"
    revision = document.info()["revision"]
    status, data = _post(server, "/api/blank", {"discard": True, "revision": revision})
    assert status == 200 and data["modified"] is False and data["can_undo"] is False


def test_about_lists_ctrl_n():
    assert {"keys": "Ctrl+N", "action": "Nouvelle page vierge"} in versions.SHORTCUTS
