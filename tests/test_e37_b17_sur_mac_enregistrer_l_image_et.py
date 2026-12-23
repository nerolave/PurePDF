"""Step 37, recipe point 3, validator t2: on a Mac, « Enregistrer l'image » and « Enregistrer le
tableau » of « Sélectionner » refuse every path they are given.

Defect: ``app/engine/selection._target`` (POST ``/api/selection/save-image`` and ``/save-table``,
step 33) accepts « a full path only (a drive letter, or \\\\server\\share) »:
``os.path.splitdrive(path)[0]`` or a start in ``\\\\`` or ``//``, else ``bad_path`` « the path must
be a full path ». A path of macOS has neither: ``/Users/ami/Images/photo.jpg``, or
``/Volumes/NAS/photo.jpg`` on a share, which is what the save dialog of pywebview gives on a Mac.
On the Mac of the friend, no image and no table of a PDF can be saved to a file, whatever the
folder chosen; the recipe (point 3) says a path of a Mac saves as a local path. ``checked_path``
learnt the paths of macOS in this step; this check of the step 33 did not.

The test makes ``sys.platform`` that of a Mac (as tests/test_e37_portable.py does) and gives the
route a POSIX path of a real folder of this PC without its drive letter, which Windows opens on the
current drive (``_without_drive``, the method of tests/test_e37_portable.py). On a Mac the check
reads ``posixpath.splitdrive``, which gives no drive either. Expected: 200 and the file written
in that folder, for the image and for the table.
"""

from __future__ import annotations

import concurrent.futures.process  # noqa: F401  imported under Windows, before any Mac is simulated
import json
import multiprocessing  # noqa: F401  (its context is chosen by sys.platform at import)
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from app.engine import document
from app.engine import javascript  # noqa: F401  loads the library of MuPDF under Windows, before any Mac is simulated
from fixtures import e33_pdfs as F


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


def test_an_image_is_saved_to_a_path_of_macos(tmp_path, mac, make_server):
    server = make_server()
    document.open_bytes(F.images_pdf(), name="photos.pdf")
    target = tmp_path / "photo de l'ami.jpg"
    status, reply = _post(server, "/api/selection/save-image", {
        "page": 0, "index": 1, "path": _without_drive(target), "revision": document.info()["revision"]})
    assert status == 200, f"{status} {reply}: the path of macOS was refused"
    assert target.read_bytes().startswith(b"\xff\xd8")


def test_a_table_is_saved_to_a_path_of_macos(tmp_path, monkeypatch, make_server):
    server = make_server()
    document.open_bytes(F.table_pdf("lined"), name="tableau.pdf")
    rev = document.info()["revision"]
    # the page reads the tables of its page before it offers « Enregistrer le tableau »; they
    # are read here before the platform of a Mac is simulated (the child of the tables, started by
    # multiprocessing, is a process of Windows) and kept for this revision
    req = urllib.request.Request(f"{server.url}/api/selection/tables/0?rev={rev}", headers=server.headers())
    with urllib.request.urlopen(req, timeout=60) as r:
        assert r.status == 200 and json.load(r)["tables"]
    monkeypatch.setattr(sys, "platform", "darwin")
    target = tmp_path / "tableau de l'ami.csv"
    status, reply = _post(server, "/api/selection/save-table", {
        "page": 0, "index": 1, "path": _without_drive(target), "revision": rev})
    assert status == 200, f"{status} {reply}: the path of macOS was refused"
    assert target.read_bytes().startswith(b"\xef\xbb\xbfNom;")
