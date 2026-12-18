"""Step 20, B12 (B14 of step 13): the old route /unprotect removes a protection without its password.

Defect: ``POST /api/structure/unprotect`` (engine ``structure.unprotect``) wrote the document
without encryption as soon as it was opened by its owner password, or protected in the same
session by ``/protect``: nobody was asked the owner password (« mot de passe des droits »).
Expected (recipe 20, point 12): no protection is removed without the owner password, even one set
in the same session. Same rule for the old ``/protect`` over a protected document, which replaces
its protection: the current owner password is checked as ``/write`` checks it (step 13), against
the bytes the document was opened from, once. The page calls neither route.
"""

from __future__ import annotations

import os
from pathlib import Path

import httpx
import pymupdf
import pytest

from app.engine import document, structure
from fixtures import e06_pdfs

PW = "Sess1on-B12"


def rev() -> int:
    return document.info()["revision"]


def _plain(tmp_path) -> str:
    path = tmp_path / "doc.pdf"
    path.write_bytes(e06_pdfs.CASES["plain"]())
    document.open_path(str(path), discard=True)
    return str(path)


@pytest.fixture
def api(make_server):
    server = make_server()
    return lambda path, body: httpx.post(f"{server.url}{path}", json=body, headers=server.headers(),
                                        timeout=60)


@pytest.mark.parametrize("given,code", [(None, "structure_owner_password_required"),
                                        ("", "structure_owner_password_required"),
                                        ("faux-faux", "structure_wrong_owner_password")])
def test_unprotect_of_a_protection_of_the_session_asks_its_password(api, tmp_path, given, code):
    path = _plain(tmp_path)
    r = api("/api/structure/protect", {"password": PW, "confirmation": PW, "path": path,
                                       "revision": rev()})
    assert r.status_code == 200 and r.json()["encrypted"], r.text
    data = Path(path).read_bytes()
    body = {"path": path, "overwrite": True, "revision": rev()}
    if given is not None:
        body["current_owner_password"] = given
    r = api("/api/structure/unprotect", body)
    assert r.status_code in (403, 409) and r.json()["error"] == code, r.text
    assert PW not in r.text and "faux-faux" not in r.text
    assert Path(path).read_bytes() == data and pymupdf.open(path).needs_pass
    assert document.info()["encrypted"] and not [f for f in os.listdir(tmp_path) if f.startswith(".~")]
    # with its password, the protection goes
    body["current_owner_password"] = PW
    r = api("/api/structure/unprotect", body)
    assert r.status_code == 200 and not r.json()["encrypted"], r.text
    assert not pymupdf.open(path).needs_pass


def test_protect_over_a_protection_asks_its_password(tmp_path):
    path = _plain(tmp_path)
    structure.protect(PW, PW, path, True, rev())
    data = Path(path).read_bytes()
    with pytest.raises(document.DocumentError) as err:
        structure.protect("autre-1", "autre-1", path, True, rev())
    assert err.value.code == "structure_owner_password_required"
    assert Path(path).read_bytes() == data
    structure.protect("autre-1", "autre-1", path, True, rev(), current_owner_password=PW)
    with pymupdf.open(path) as written:
        assert written.authenticate("autre-1") == 6 and written.authenticate(PW) == 0


def test_unprotect_of_a_file_opened_by_its_owner_password_asks_it(tmp_path):
    path = tmp_path / "same.pdf"
    path.write_bytes(e06_pdfs.CASES["encrypted_same"]())
    document.open_path(str(path), password=e06_pdfs.SAME_PASSWORD, discard=True)
    target = str(tmp_path / "libre.pdf")
    with pytest.raises(document.DocumentError) as err:
        structure.unprotect(target, False, rev())
    assert err.value.code == "structure_owner_password_required"
    assert not os.path.exists(target)
