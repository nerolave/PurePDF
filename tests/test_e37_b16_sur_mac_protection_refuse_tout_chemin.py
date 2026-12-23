"""Step 37, recipe point 3, validator t2: on a Mac, « Protection » refuses every path it is given.

Defect: ``app/engine/structure._target`` (POST ``/api/structure/protect``, ``/unprotect`` and
``/write``: a protected copy, a copy without its password, the settings of protection written to a
file) asks the path for a drive letter: ``os.path.splitdrive(path)`` must give one, else the refusal
``structure_relative_path``, which the page shows as « Indiquez le chemin complet du fichier,
lecteur compris. ». A path of macOS never has a drive: ``/Users/ami/Documents/copie.pdf``, or
``/Volumes/NAS/copie.pdf`` on a share, which is what the save dialog of pywebview gives on a Mac.
On the Mac of the friend, every write of « Protection » is refused, whatever the folder chosen;
the recipe (point 3) says a path of a Mac saves as a local path. ``checked_path`` learnt the paths
of macOS in this step; this check of the step 06 did not.

The test makes ``sys.platform`` that of a Mac (as tests/test_e37_portable.py does) and gives the
route a POSIX path of a real folder of this PC without its drive letter, which Windows opens on the
current drive (``_without_drive``, the method of tests/test_e37_portable.py). On a Mac the check
reads ``posixpath.splitdrive``, which gives no drive either. Expected: 200 and the protected copy
written in that folder.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pymupdf
import pytest

from app.engine import document
from app.engine import javascript  # noqa: F401  loads the library of MuPDF under Windows, before any Mac is simulated


@pytest.fixture
def mac(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")


def _without_drive(path: Path) -> str:
    """``C:\\x\\y`` -> ``/x/y``: a POSIX path that Windows opens on the current drive."""
    drive, rest = os.path.splitdrive(str(path.resolve()))
    if drive and drive.upper() != os.path.splitdrive(os.getcwd())[0].upper():
        pytest.skip("the temporary folder is not on the current drive")
    return rest.replace("\\", "/")


def _post(server, path: str, body: dict):
    req = urllib.request.Request(server.url + path, data=json.dumps(body).encode(), method="POST",
                                 headers={**server.headers(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


def test_a_protected_copy_is_written_to_a_path_of_macos(tmp_path, mac, make_server):
    source = tmp_path / "contrat.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Contrat de l'ami")
    doc.save(source)
    doc.close()
    server = make_server()
    status, reply = _post(server, "/api/document/open-path", {"path": _without_drive(source)})
    assert status == 200, reply            # the open by a path of macOS works (point 3)
    target = tmp_path / "contrat protégé.pdf"
    status, reply = _post(server, "/api/structure/protect", {
        "password": "Ami-2026", "confirmation": "Ami-2026", "path": _without_drive(target),
        "overwrite": False, "revision": document.info()["revision"]})
    assert status == 200, f"{status} {reply}: the path of macOS was refused"
    assert target.is_file() and pymupdf.open(target).needs_pass
