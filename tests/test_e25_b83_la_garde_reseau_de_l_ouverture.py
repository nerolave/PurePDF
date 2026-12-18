"""Step 25, security pass: the network guard of the opening misses the NT prefix ``\\??\\``.

Defect: ``document.open_path`` and ``pages.read_file`` (« Ouvrir », « Insérer »,
« Fusionner », « Images vers PDF » by path) check ``local_path(os.path.abspath(path))``
but then open the path as given. ``os.path.abspath`` spells ``\\??\\UNC\\hote\\partage\\x.pdf``
as the local, harmless ``C:\\??\\UNC\\hote\\...``, while Windows passes a path that starts
with ``\\??\\`` to the system unchanged, as an NT path: ``\\??\\UNC\\hote\\...`` is the share
``\\\\hote\\partage`` (name resolution, SMB on port 445, NTLM). Measured on this PC:
``os.stat(r"\\??\\UNC\\127.0.0.1\\nosuchshare\\x.pdf")`` fails with winerror 67 (« Nom de
réseau introuvable », the network redirector answered), and ``open_path(r"\\??\\C:\\...\\doc.pdf")``
opens the local file while the guard read ``C:\\??\\C:\\...``. The image guard of step 03
(``overlay.load_image_path``) refuses the same path.

Expected (rule 2 of recipe 25, convention 3): every form the guard of the images refuses is
refused by the opening and by the sources chosen by path, before any access to the file,
in 4xx; nothing is opened.

Since 2026-11-21 (decision of the human) a plain share ``\\\\serveur\\partage\\...`` opens, but
the NT prefix ``\\??\\`` is still a device namespace form, refused by ``checked_path``: the
opening must still read the path it opens, so these tests keep their meaning.
"""

from __future__ import annotations

import builtins
import os

import httpx
import pymupdf
import pytest

from app.engine import document, overlay
from app.engine.document import DocumentError

NT_UNC = r"\??\UNC\hote\partage\x.pdf"


class PreconditionError(Exception):
    """The decor of the test is not the one it needs."""


@pytest.fixture
def no_access(monkeypatch):
    """Record every access the open could make to the share; a path of this test never
    reaches the system (no name resolution nor connection while the defect is there)."""
    touched = []

    def spy(name, real):
        def call(path, *args, **kwargs):
            text = str(path)
            if "hote" in text:
                touched.append((name, text))
                if name in ("isfile", "exists"):
                    return False
                raise FileNotFoundError(text)
            return real(path, *args, **kwargs)
        return call

    for name in ("isfile", "exists", "getsize"):
        monkeypatch.setattr(os.path, name, spy(name, getattr(os.path, name)))
    monkeypatch.setattr(os, "stat", spy("stat", os.stat))
    monkeypatch.setattr(builtins, "open", spy("open", builtins.open))
    return touched


def _image_guard_refuses(path: str) -> None:
    try:
        overlay.checked_path(path)
    except DocumentError:
        return
    raise PreconditionError(f"the guard of the images accepts {path!r}")


def _pdf() -> bytes:
    doc = pymupdf.open()
    for _ in range(3):
        doc.new_page()
    data = doc.tobytes()
    doc.close()
    return data


def test_the_opening_refuses_the_nt_form_of_a_share(no_access):
    _image_guard_refuses(NT_UNC)
    refused = None
    try:
        document.open_path(NT_UNC)
    except DocumentError as err:
        refused = err
    assert no_access == [], f"the share was accessed before any refusal: {no_access}"
    assert refused is not None and 400 <= refused.status < 500 \
        and refused.code != "file_not_found", \
        f"not refused by the guard: {refused and (refused.code, refused.status)}"
    assert document.info()["open"] is False


def test_the_opening_checks_the_path_it_opens(tmp_path):
    """The same gap shown on the local disk alone: the guard reads ``C:\\??\\C:\\...``, the
    system opens ``C:\\...``."""
    target = tmp_path / "local.pdf"
    target.write_bytes(_pdf())
    nt = "\\??\\" + str(target)
    _image_guard_refuses(nt)
    if not os.path.isfile(nt):
        raise PreconditionError("this system does not read the NT prefix here")
    try:
        info = document.open_path(nt)
    except DocumentError as err:
        assert 400 <= err.status < 500
        return
    raise AssertionError(f"opened past the guard, recorded path {info['path']!r}")


def test_a_source_chosen_by_path_refuses_it_the_same(make_server, no_access):
    server = make_server()
    document.open_bytes(_pdf(), name="doc.pdf")
    _image_guard_refuses(NT_UNC)
    reply = httpx.post(server.url + "/api/pages/insert", headers=server.headers(),
                       json={"paths": [NT_UNC], "after": 0}, timeout=30)
    assert no_access == [], f"the share was accessed before any refusal: {no_access}"
    assert 400 <= reply.status_code < 500 and reply.json().get("error") != "file_not_found", \
        reply.text
    assert document.info()["page_count"] == 3
