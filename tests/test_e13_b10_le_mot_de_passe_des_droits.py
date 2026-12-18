"""Step 13, B10: the owner password is checked against the file the open document comes
from, never against whatever file sits at its path at the time of the write.

Defect (security pass): a PDF X whose opening password the user knows but whose owner
password (« mot de passe des droits ») he does not is opened by its opening password. The
file at X is then replaced on the disk (Explorer, or a second window of the editor saving
another PDF there) by a PDF whose owner password the user knows. ``POST
/api/structure/write`` given that other password checked it against the replacing file,
accepted it, and wrote the content of X without any protection: the restrictions of X were
lifted without its owner password.

Expected (recipe 13, point 1, and convention 7): the password is checked once against the
bytes the open document was read from (kept at the opening, renewed by every write that
makes the written file the open document, point 10). Another file at the path, protected or
not, never vouches for it: the write is refused with a ``structure_...`` code and nothing
is written. The case of today (file unchanged) keeps its effect: the right password writes,
a wrong one is refused.
"""

from __future__ import annotations

import os

import httpx
import pymupdf
import pytest

from app.engine import document, structure

OPENING = "Ouvrir-X-13"
OWNER_OF_X = "Droits-X-inconnu"
OWNER_KNOWN = "Droits-Z-connu"
NEW_OWNER = "Droits-neufs-13"
ALL = {"print": True, "copy": True, "modify": True, "annotate": True}


def _pdf(text: str, **encryption) -> bytes:
    doc = pymupdf.open()
    for n in range(2):
        doc.new_page(width=595, height=842).insert_text((72, 100), f"{text} {n + 1}", fontsize=14)
    if encryption:
        data = doc.tobytes(garbage=1, deflate=True, encryption=pymupdf.PDF_ENCRYPT_AES_256,
                           permissions=pymupdf.PDF_PERM_PRINT, **encryption)
    else:
        data = doc.tobytes(garbage=1, deflate=True)
    doc.close()
    return data


X_BYTES = _pdf("Contenu confidentiel de X", user_pw=OPENING, owner_pw=OWNER_OF_X)
Z_BYTES = _pdf("Autre fichier Z", user_pw="", owner_pw=OWNER_KNOWN)
PLAIN_BYTES = _pdf("Fichier sans protection")


def _open_x(tmp_path):
    x = tmp_path / "rapport.pdf"
    x.write_bytes(X_BYTES)
    document.open_path(str(x), password=OPENING, discard=True)
    prot = structure.protection()
    if not (prot["protected"] and prot["owner_password_needed"] and not prot["owner_password_known"]):
        raise RuntimeError(f"precondition: X opened by its opening password only, got {prot}")
    return x


def _replace(x, data: bytes) -> None:
    other = x.with_name("autre.pdf")
    other.write_bytes(data)
    os.replace(other, x)
    if x.read_bytes() != data:
        raise RuntimeError("precondition: the file at the path was replaced")


def _write(server, x, password, permissions=None, owner=None):
    body = {"opening": {"mode": "none"}, "permissions": dict(permissions or ALL),
            "owner": owner, "current_owner_password": password, "watermark": None,
            "path": str(x), "revision": document.info()["revision"]}
    return httpx.post(f"{server.url}/api/structure/write", json=body, headers=server.headers(),
                      timeout=60)


def _refused(r, x, data: bytes) -> list[str]:
    gaps = []
    if r.status_code < 400 or not str(r.json().get("error", "")).startswith("structure_"):
        gaps.append(f"not refused by a structure_ code: {r.status_code} {r.json().get('error')}")
    if x.read_bytes() != data:
        with pymupdf.open(str(x)) as written:
            gaps.append(f"the file was written (needs_pass={written.needs_pass}, "
                        f"text={'' if written.needs_pass else written[0].get_text().strip()!r})")
    return gaps


def _written_plain(r, x, text: str) -> list[str]:
    if r.status_code != 200:
        return [f"refused: {r.status_code} {r.json().get('error')}"]
    with pymupdf.open(str(x)) as written:
        if written.needs_pass or (written.metadata or {}).get("encryption"):
            return ["the file written still carries a protection"]
        if text not in written[0].get_text():
            return [f"the file written is not the open document: {written[0].get_text()!r}"]
    return []


@pytest.mark.parametrize("replacing", ["protected_known", "plain"])
def test_owner_password_of_a_replaced_file_does_not_lift_the_restrictions(make_server, tmp_path,
                                                                          replacing):
    server = make_server()
    x = _open_x(tmp_path)
    with pymupdf.open(stream=X_BYTES, filetype="pdf") as original:
        if original.authenticate(OWNER_KNOWN) & 4:
            raise RuntimeError("precondition: the known password must not own X")
    data = Z_BYTES if replacing == "protected_known" else PLAIN_BYTES
    _replace(x, data)
    gaps = []
    for given in ([OWNER_KNOWN] if replacing == "protected_known" else [OWNER_KNOWN, "x"]):
        gaps += [f"{given!r}: {g}" for g in _refused(_write(server, x, given), x, data)]
    # The true owner password of X still lifts its restrictions: the document is X.
    gaps += _written_plain(_write(server, x, OWNER_OF_X), x, "Contenu confidentiel de X")
    assert not gaps, f"the owner password was not checked against X: {gaps}"


def test_file_replaced_then_put_back(make_server, tmp_path):
    server = make_server()
    x = _open_x(tmp_path)
    _replace(x, Z_BYTES)
    _replace(x, X_BYTES)
    gaps = _refused(_write(server, x, OWNER_KNOWN), x, X_BYTES)
    gaps += _written_plain(_write(server, x, OWNER_OF_X), x, "Contenu confidentiel de X")
    assert not gaps, gaps


def test_file_unchanged_keeps_the_effect_of_today(make_server, tmp_path):
    server = make_server()
    x = _open_x(tmp_path)
    r = _write(server, x, "Droits-faux")
    gaps = _refused(r, x, X_BYTES)
    if r.json().get("error") != "structure_wrong_owner_password":
        gaps.append(f"a wrong password gives {r.json().get('error')}")
    gaps += _written_plain(_write(server, x, OWNER_OF_X), x, "Contenu confidentiel de X")
    assert not gaps, gaps


def test_the_file_written_becomes_the_reference(make_server, tmp_path):
    """Point 10: after a write, the reference is the file written (its new owner password)."""
    server = make_server()
    x = _open_x(tmp_path)
    r = _write(server, x, OWNER_OF_X, permissions={**ALL, "copy": False},
               owner={"password": NEW_OWNER, "confirmation": NEW_OWNER})
    assert r.status_code == 200, r.text
    written = x.read_bytes()
    gaps = _refused(_write(server, x, OWNER_OF_X), x, written)
    _replace(x, Z_BYTES)
    gaps += _refused(_write(server, x, OWNER_KNOWN), x, Z_BYTES)
    gaps += _written_plain(_write(server, x, NEW_OWNER), x, "Contenu confidentiel de X")
    assert not gaps, gaps


def test_a_save_renews_the_reference(make_server, tmp_path):
    """« Enregistrer » makes the saved file the one the open document comes from."""
    server = make_server()
    x = _open_x(tmp_path)
    r = _write(server, x, OWNER_OF_X, permissions={**ALL, "copy": False},
               owner={"password": NEW_OWNER, "confirmation": NEW_OWNER})
    assert r.status_code == 200, r.text
    document.apply("touch", lambda d: d[0].set_rotation(90), label="Rotation")
    saved = tmp_path / "copie.pdf"
    document.save(str(saved))
    _replace(saved, Z_BYTES)
    gaps = _refused(_write(server, saved, OWNER_KNOWN), saved, Z_BYTES)
    gaps += _written_plain(_write(server, saved, NEW_OWNER), saved, "Contenu confidentiel de X")
    assert not gaps, gaps
