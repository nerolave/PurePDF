"""Step 13, security pass t4: « Garder l'actuel » is judged on the file at the path.

Defect: a PDF X with two distinct passwords (opening ``OPENING``, owner ``OWNER``) is
opened by its owner password. The application then does not know the opening password
(the panel says so, and ``opening.mode = "keep"`` is refused with
``structure_opening_unknown``). ``_protection`` of ``app/engine/structure.py`` decides it
by ``authenticate`` against the file now at the path of the document, not against the
bytes the document came from (``document.source()``, the reference B10 introduced). When
the file at the path has been replaced on the disk during the session (Explorer, another
program, a second window), the panel offers « Garder l'actuel » and ``POST
/api/structure/write`` with ``keep`` writes X under the owner password as its opening
password: the real opening password of X no longer opens the file written, silently.

Expected (recipe 13, point 4: with « Garder l'actuel », the password of before still opens
the file read back; lesson of the step: a password is judged against the bytes the open
document comes from, never against the file at the path): after the replacement the
opening password stays unknown, ``keep`` is refused with a ``structure_...`` code and
nothing is written; or, if written, ``OPENING`` opens the file read back.
"""

from __future__ import annotations

import os

import httpx
import pymupdf

from app.engine import document

OPENING = "Ouvrir-X-t4"
OWNER = "Droits-X-t4"
ALL = {"print": True, "copy": True, "modify": True, "annotate": True}


def _pdf(text: str, **encryption) -> bytes:
    doc = pymupdf.open()
    doc.new_page(width=595, height=842).insert_text((72, 100), text, fontsize=14)
    data = doc.tobytes(garbage=1, deflate=True, **encryption)
    doc.close()
    return data


X_BYTES = _pdf("Contenu de X", encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=OPENING,
               owner_pw=OWNER, permissions=pymupdf.PDF_PERM_PRINT)
PLAIN_BYTES = _pdf("Fichier sans protection")


def _open_x_by_owner(server, tmp_path):
    x = tmp_path / "rapport.pdf"
    x.write_bytes(X_BYTES)
    document.open_path(str(x), password=OWNER, discard=True)
    prot = _protection(server)
    if not (prot["protected"] and prot["passwords_differ"] and not prot["user_password_known"]):
        raise RuntimeError(f"precondition: X opened by its owner password, opening unknown: {prot}")
    return x


def _protection(server) -> dict:
    r = httpx.get(f"{server.url}/api/structure/protection", headers=server.headers(), timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"precondition: protection read, got {r.status_code}")
    return r.json()


def _write_keep(server, x):
    body = {"opening": {"mode": "keep"}, "permissions": dict(ALL), "owner": None,
            "current_owner_password": OWNER, "watermark": None, "path": str(x),
            "revision": document.info()["revision"]}
    return httpx.post(f"{server.url}/api/structure/write", json=body, headers=server.headers(),
                      timeout=60)


def _gaps_of_keep(r, x, before: bytes) -> list[str]:
    if r.status_code != 200:
        gaps = []
        if not str(r.json().get("error", "")).startswith("structure_"):
            gaps.append(f"refused without a structure_ code: {r.status_code} {r.json()}")
        if x.read_bytes() != before:
            gaps.append("refused but the file at the path was written")
        return gaps
    with pymupdf.open(str(x)) as written:
        if not written.needs_pass:
            return ["« Garder l'actuel » wrote a file without opening password"]
        opening = written.authenticate(OPENING)
    with pymupdf.open(str(x)) as written:
        owner_opens = written.authenticate(OWNER)
    if not opening:
        return [f"written (200): the opening password of X no longer opens the file "
                f"(authenticate={opening}); the owner password opens it ({owner_opens})"]
    return []


def test_control_keep_is_refused_while_the_file_is_unchanged(make_server, tmp_path):
    server = make_server()
    x = _open_x_by_owner(server, tmp_path)
    r = _write_keep(server, x)
    assert r.status_code == 409 and r.json().get("error") == "structure_opening_unknown", r.text
    assert x.read_bytes() == X_BYTES


def test_keep_after_the_file_at_the_path_is_replaced(make_server, tmp_path):
    server = make_server()
    x = _open_x_by_owner(server, tmp_path)
    other = x.with_name("autre.pdf")
    other.write_bytes(PLAIN_BYTES)
    os.replace(other, x)
    if x.read_bytes() != PLAIN_BYTES:
        raise RuntimeError("precondition: the file at the path was replaced")
    gaps = []
    prot = _protection(server)
    if prot["user_password_known"]:
        gaps.append("the panel now says the opening password is known (« Garder l'actuel » offered)")
    gaps += _gaps_of_keep(_write_keep(server, x), x, PLAIN_BYTES)
    assert not gaps, f"the opening password was judged on the file at the path: {gaps}"


# The whole category (B13, after B10): no state of protection is read from the file at the
# path. _protection (passwords differ), _file_permissions (boxes shown) and _read_permissions
# (permissions declared after a write) read the bytes the open document comes from
# (document.source()) or the bytes _emit has just written.

SINGLE = "Unique-Z-t4"
PRINT_ONLY = {"print": True, "copy": False, "modify": False, "annotate": False}
Y_BYTES = _pdf("Autre fichier restreint", encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="",
               owner_pw="Droits-Y-t4", permissions=pymupdf.PDF_PERM_COPY)
Z_BYTES = _pdf("Contenu de Z", encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=SINGLE,
               owner_pw=SINGLE, permissions=pymupdf.PDF_PERM_PRINT)


def test_boxes_after_the_file_at_the_path_is_replaced(make_server, tmp_path):
    """_file_permissions: the boxes shown stay those of X, not of the file now at the path."""
    server = make_server()
    x = _open_x_by_owner(server, tmp_path)
    if _protection(server)["permissions"] != PRINT_ONLY:
        raise RuntimeError("precondition: X allows printing only")
    other = x.with_name("autre.pdf")
    other.write_bytes(Y_BYTES)
    os.replace(other, x)
    assert _protection(server)["permissions"] == PRINT_ONLY


def test_declared_permissions_are_those_of_the_bytes_written(make_server, tmp_path, monkeypatch):
    """_read_permissions: the file at the target replaced right after os.replace (another
    program) does not change the permissions declared for the document written."""
    server = make_server()
    plain = tmp_path / "clair.pdf"
    plain.write_bytes(PLAIN_BYTES)
    document.open_path(str(plain), discard=True)
    target = tmp_path / "restreint.pdf"
    real_replace = os.replace

    def replace_then_clobber(src, dst, *args, **kwargs):
        real_replace(src, dst, *args, **kwargs)
        if os.path.abspath(dst) == os.path.abspath(target):
            target.write_bytes(Y_BYTES)

    monkeypatch.setattr(os, "replace", replace_then_clobber)
    body = {"opening": {"mode": "none"}, "permissions": dict(PRINT_ONLY),
            "owner": {"password": "Droits-W-t4", "confirmation": "Droits-W-t4"},
            "current_owner_password": None, "watermark": None, "path": str(target),
            "revision": document.info()["revision"]}
    r = httpx.post(f"{server.url}/api/structure/write", json=body, headers=server.headers(),
                   timeout=60)
    monkeypatch.undo()
    assert r.status_code == 200, r.text
    if target.read_bytes() != Y_BYTES:
        raise RuntimeError("precondition: the target was replaced after the write")
    perm = document._s.encryption["permissions"]
    assert perm & pymupdf.PDF_PERM_PRINT and not perm & pymupdf.PDF_PERM_COPY, perm
    assert _protection(server)["permissions"] == PRINT_ONLY


def test_no_protection_state_is_read_from_the_path(make_server, tmp_path, monkeypatch):
    """The file at the path deleted after the opening, and no pymupdf.open of a path during
    the reading of the state and the write: the state and the file written stay right."""
    server = make_server()
    z = tmp_path / "unique.pdf"
    z.write_bytes(Z_BYTES)
    document.open_path(str(z), password=SINGLE, discard=True)
    z.unlink()
    opened_paths = []
    real_open = pymupdf.open

    def spy(*args, **kwargs):
        if args and isinstance(args[0], (str, os.PathLike)):
            opened_paths.append(os.fspath(args[0]))
        return real_open(*args, **kwargs)

    monkeypatch.setattr(pymupdf, "open", spy)
    prot = _protection(server)
    target = tmp_path / "copie.pdf"
    body = {"opening": {"mode": "keep"}, "permissions": dict(PRINT_ONLY),
            "owner": {"password": "Droits-Z-t4", "confirmation": "Droits-Z-t4"},
            "current_owner_password": SINGLE, "watermark": None, "path": str(target),
            "revision": document.info()["revision"]}
    r = httpx.post(f"{server.url}/api/structure/write", json=body, headers=server.headers(),
                   timeout=60)
    after = _protection(server)
    monkeypatch.undo()
    gaps = []
    if opened_paths:
        gaps.append(f"a protection state was read from a path: {opened_paths}")
    if not (prot["user_password_known"] and not prot["passwords_differ"]):
        gaps.append(f"single password judged unknown or different: {prot}")
    if prot["permissions"] != PRINT_ONLY:
        gaps.append(f"boxes before the write: {prot['permissions']}")
    if r.status_code != 200:
        gaps.append(f"write refused: {r.status_code} {r.text}")
    else:
        if after["permissions"] != PRINT_ONLY:
            gaps.append(f"boxes after the write: {after['permissions']}")
        with real_open(str(target)) as written:
            if not (written.needs_pass and written.authenticate(SINGLE)):
                gaps.append("the single password does not open the file written")
    assert not gaps, gaps
