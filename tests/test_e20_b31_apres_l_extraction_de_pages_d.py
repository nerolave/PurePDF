"""Step 20, closing security pass: after an extract of a restrictions-only PDF, « Enregistrer » is refused for good.

Defect: a PDF with restrictions only (no opening password, owner password unknown) is open. The
extract of one of its pages, the question accepted (``confirm_unprotect``, a copy without the
restrictions), runs ``doc.tobytes()`` on the open document itself (``app/engine/pages.py``,
``extract``, branch of a document whose ``_s.encryption`` is None). From then on, every save of the
document, to its own file or to another one, is refused with ``protection_not_kept``: the changes of
the session (here a rotation) can no longer be written anywhere. Without the extract, the same
change is saved with the restrictions kept.
Expected (recipe 20, point 13 and the rule of the restrictions-only extract: a question, then a copy
without restrictions, the original never changed; step 16: a save keeps the protection as it is):
the extract leaves the open document as it was, and « Enregistrer » then writes the change with
the restrictions of the file.
"""

from __future__ import annotations

import pymupdf
import pytest

OWNER = "Droits-R3streint"
RESTRICTED = pymupdf.PDF_PERM_PRINT | pymupdf.PDF_PERM_ACCESSIBILITY


@pytest.fixture
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app.server import create_app
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(tmp_path / "preferences.json"))
    return TestClient(create_app(token="t20r", port=8023), base_url="http://127.0.0.1:8023")


def _restricted(path):
    doc = pymupdf.open()
    for n in range(2):
        doc.new_page().insert_text((72, 100), f"Page {n + 1}", fontsize=20)
    doc.save(path, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="", owner_pw=OWNER,
             permissions=RESTRICTED)
    doc.close()
    return path


def _post(client, path, body):
    return client.post(path, json=body, headers={"X-Editor-Token": "t20r"})


def _open_restricted(client, path):
    r = _post(client, "/api/document/open-path", {"path": str(path), "discard": True})
    if r.status_code != 200 or not r.json().get("unknown_owner"):
        raise RuntimeError(f"precondition: the restrictions-only PDF did not open as such: {r.text[:200]}")
    return r


def test_save_after_an_extract_of_a_restricted_pdf_keeps_working(client, tmp_path):
    # precondition, read apart: without the extract, the same change is saved, restrictions kept
    alone = _restricted(tmp_path / "seul.pdf")
    _open_restricted(client, alone)
    if _post(client, "/api/pages/rotate", {"pages": [1], "delta": 90}).status_code != 200:
        raise RuntimeError("precondition: the rotation was refused")
    r = _post(client, "/api/document/save", {})
    if r.status_code != 200:
        raise RuntimeError(f"precondition: the save without extract was refused: {r.text[:200]}")
    with pymupdf.open(alone) as written:
        if written.permissions & pymupdf.PDF_PERM_MODIFY or written[1].rotation != 90:
            raise RuntimeError("precondition: the save without extract lost the restrictions")

    # the case: the same file, an extract accepted first, then the same change and Enregistrer
    path = _restricted(tmp_path / "restreint.pdf")
    _open_restricted(client, path)
    r = _post(client, "/api/pages/extract", {"pages": [0], "path": str(tmp_path / "extrait.pdf")})
    if r.status_code != 409 or r.json().get("error") != "would_remove_protection":
        raise RuntimeError(f"precondition: the extract did not ask its question: {r.text[:200]}")
    r = _post(client, "/api/pages/extract", {"pages": [0], "path": str(tmp_path / "extrait.pdf"),
                                              "confirm_unprotect": True})
    if r.status_code != 200 or not (tmp_path / "extrait.pdf").exists():
        raise RuntimeError(f"precondition: the accepted extract was not written: {r.text[:200]}")
    assert _post(client, "/api/pages/rotate", {"pages": [1], "delta": 90}).status_code == 200
    saved = _post(client, "/api/document/save", {})
    saved_as = _post(client, "/api/document/save", {"path": str(tmp_path / "sous.pdf")})
    assert saved.status_code == 200 and saved_as.status_code == 200, (
        f"Enregistrer -> {saved.status_code} {saved.text[:160]}; "
        f"Enregistrer sous -> {saved_as.status_code} {saved_as.text[:160]}")
    with pymupdf.open(path) as written:
        assert not written.permissions & pymupdf.PDF_PERM_MODIFY, "the restrictions were lost"
        assert written[1].rotation == 90
