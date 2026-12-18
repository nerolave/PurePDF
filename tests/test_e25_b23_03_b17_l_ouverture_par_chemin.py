"""Opening a PDF by a network path: refused by step 25 (B23, 03/B17), allowed since 2026-11-21.

History: step 25 refused every path that was not proved local (UNC, device namespace,
network drive), before any access, with the code ``network_path``. On 2026-11-21 the
human asked to open a PDF that lives on a NAS: « Il faut pouvoir ouvrir un fichier sur le
réseau, enlève cette règle ». Convention 3 of CLAUDE.md now carries that exception.

Expected now: a UNC path (``\\\\serveur\\partage\\x.pdf``, its long form ``\\\\?\\UNC\\``) and a
drive mapped to a share open like a local path; the same goes for the sources chosen by
path (« Insérer », « Fusionner », « Images vers PDF »). Only the device namespace stays
refused, before any access. The real chain is shown on the administrative share of this
PC (``\\\\localhost\\C$``): SMB to the machine itself, nothing leaves it.
"""

from __future__ import annotations

import os
from pathlib import Path

import httpx
import pytest

from app.engine import document, overlay
from app.engine.document import DocumentError
from fixtures import e25_m3_pdfs as f

ROOT = Path(__file__).resolve().parents[1]

DEVICES = [
    r"\\.\UNC\hote\partage\x.pdf",
    r"\\.\pipe\x",
    r"\\?\GLOBALROOT\Device\HarddiskVolume1\x.pdf",
    r"\\hote",
    r"\\hote\partage",
]


class Precondition(Exception):
    """The decor of the test is not the one it needs."""


def _by_share(path: Path) -> str:
    """``path`` spelled through the administrative share of this PC, or Precondition."""
    text = str(path)
    if not text[1:3] == ":\\":
        raise Precondition(f"not on a drive letter: {text}")
    unc = "\\\\localhost\\" + text[0] + "$" + text[2:]
    if not os.path.isfile(unc):
        raise Precondition(f"the share \\\\localhost\\{text[0]}$ does not read {text}")
    return unc


@pytest.fixture
def shared_pdf(tmp_path):
    target = tmp_path / "partage.pdf"
    target.write_bytes(f.words_pdf())
    try:
        return target, _by_share(target)
    except Precondition as exc:
        pytest.skip(str(exc))


def test_a_pdf_on_a_share_opens(shared_pdf):
    _, unc = shared_pdf
    info = document.open_path(unc)
    assert info["open"] and info["page_count"] == 3
    assert info["path"] == unc


def test_the_long_form_of_a_share_opens(shared_pdf):
    _, unc = shared_pdf
    info = document.open_path("\\\\?\\UNC\\" + unc[2:])
    assert info["open"] and info["page_count"] == 3


def test_a_pdf_opened_on_a_share_is_saved_there(shared_pdf):
    local, unc = shared_pdf
    document.open_path(unc)
    copy = unc[:-len("partage.pdf")] + "copie.pdf"
    document.save(copy)
    assert (local.parent / "copie.pdf").read_bytes()[:5] == b"%PDF-"


def test_a_local_path_still_opens(tmp_path):
    target = tmp_path / "local.pdf"
    target.write_bytes(f.words_pdf())
    info = document.open_path(str(target))
    assert info["open"] and info["page_count"] == 3
    assert info["path"] == str(target)


@pytest.mark.parametrize("path", [r"\\hote\partage\x.pdf", "//hote/partage/x.pdf",
                                  r"\\?\UNC\hote\partage\x.pdf", r"Z:\partage\x.pdf"])
def test_a_network_path_passes_the_check(path):
    # the check alone: it reads the text, the share is never reached here
    checked = overlay.checked_source(path)
    assert checked.lower().endswith(r"partage\x.pdf"), checked


@pytest.mark.parametrize("path", DEVICES)
def test_a_device_path_is_refused_before_any_access(path, monkeypatch):
    touched = []
    monkeypatch.setattr(os.path, "isfile", lambda p: touched.append(p) or False)
    with pytest.raises(DocumentError) as err:
        document.open_path(path)
    assert err.value.code == "invalid_input" and 400 <= err.value.status < 500
    assert touched == []
    assert document.info()["open"] is False


def test_the_route_opens_a_pdf_on_a_share(make_server, shared_pdf):
    _, unc = shared_pdf
    server = make_server()
    reply = httpx.post(server.url + "/api/document/open-path", headers=server.headers(),
                       json={"path": unc}, timeout=30)
    assert reply.status_code == 200, reply.text
    assert reply.json()["page_count"] == 3


@pytest.mark.parametrize("route", ["/api/pages/insert", "/api/pages/merge"])
def test_a_source_on_a_share_is_read(make_server, shared_pdf, route):
    """« Insérer » and « Fusionner » read their files by path (``pages.read_file``)."""
    _, unc = shared_pdf
    server = make_server()
    document.open_bytes(f.words_pdf(), name="doc.pdf")
    reply = httpx.post(server.url + route, headers=server.headers(),
                       json={"paths": [unc], "after": 0}, timeout=30)
    assert reply.status_code == 200, reply.text
    assert document.info()["page_count"] == 6


def test_the_page_has_no_message_of_the_old_refusal():
    for name in ("core.js", "overlay.js", "pages.js"):
        text = (ROOT / "app" / "static" / name).read_text(encoding="utf-8")
        assert "network_path" not in text and "autre poste" not in text, name
