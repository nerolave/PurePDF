"""Step 23, B36 (B40 of step 20): /unprotect after a protection by restrictions only set in the session.

Defect: a plain PDF protected in the session by restrictions only (« Protection », no opening
password, an owner password declared), then ``POST /api/structure/unprotect`` without
``current_owner_password``: the refusal was ``structure_restricted`` (« the owner password of
this PDF is unknown »), false, since the owner password was declared in this session.

Expected: the refusal ``structure_owner_password_required``, as for the other protections
declared in the session; with the right owner password the protection goes, with a wrong one
the refusal ``structure_wrong_owner_password``. A file opened with restrictions whose owner
password is unknown keeps the refusal ``structure_restricted``.
"""

from __future__ import annotations

from pathlib import Path

import httpx
import pymupdf
import pytest

from app.engine import document, structure
from fixtures import e06_pdfs

OWNER = "Droits-B36"
ALL = {"print": True, "copy": True, "modify": True, "annotate": True}


def rev() -> int:
    return document.info()["revision"]


@pytest.fixture
def api(make_server):
    server = make_server()
    return lambda path, body: httpx.post(f"{server.url}{path}", json=body, headers=server.headers(),
                                        timeout=60)


def _restricted_in_session(tmp_path) -> str:
    path = tmp_path / "doc.pdf"
    path.write_bytes(e06_pdfs.CASES["plain"]())
    document.open_path(str(path), discard=True)
    structure.write_settings({"opening": {"mode": "none"}, "permissions": {**ALL, "modify": False},
                              "owner": {"password": OWNER, "confirmation": OWNER},
                              "current_owner_password": None, "watermark": None},
                             str(path), True, rev())
    prot = structure.protection()
    if not (prot["restrictions_only"] and prot["owner_password_known"]):
        raise RuntimeError(f"precondition: restrictions only with a known owner expected: {prot}")
    return str(path)


@pytest.mark.parametrize("given,status,code", [(None, 409, "structure_owner_password_required"),
                                               ("faux-faux", 403, "structure_wrong_owner_password")])
def test_unprotect_after_restrictions_set_in_the_session_says_the_true_reason(
        api, tmp_path, given, status, code):
    path = _restricted_in_session(tmp_path)
    data = Path(path).read_bytes()
    body = {"path": path, "overwrite": True, "revision": rev()}
    if given is not None:
        body["current_owner_password"] = given
    r = api("/api/structure/unprotect", body)
    assert (r.status_code, r.json().get("error")) == (status, code), r.text
    assert Path(path).read_bytes() == data


def test_unprotect_after_restrictions_set_in_the_session_with_its_owner_password(api, tmp_path):
    path = _restricted_in_session(tmp_path)
    r = api("/api/structure/unprotect", {"path": path, "overwrite": True, "revision": rev(),
                                         "current_owner_password": OWNER})
    assert r.status_code == 200 and not r.json()["encrypted"], r.text
    with pymupdf.open(path) as doc:
        assert not doc.is_encrypted and doc.permissions & pymupdf.PDF_PERM_MODIFY


def test_restrictions_of_a_file_with_an_unknown_owner_stay_refused(api, tmp_path):
    path = tmp_path / "restreint.pdf"
    path.write_bytes(e06_pdfs.restricted_pdf())
    document.open_path(str(path), discard=True)
    r = api("/api/structure/unprotect", {"path": str(path), "overwrite": True, "revision": rev()})
    assert (r.status_code, r.json().get("error")) == (409, "structure_restricted"), r.text
