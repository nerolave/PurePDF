"""Step 47: « Ne plus garder les fichiers récents » while another program holds ``recents.json``
open (an antivirus, a backup tool, an indexer: they read the file and do not let it be deleted)
writes the marker ``recents.off``, fails to delete ``recents.json`` and answers an error. The marker
stays: from then on the list says it is not kept, nothing tries the deletion again (every change
returns at once while the list is not kept), and every path of the list stays on the disk once the
other program has let the file go. The page says nothing of the failure (only the code
``recents_unreadable`` is told) and shows « Les fichiers récents ne sont pas gardés » at its next
reading.

``set_kept(False)`` of app/routes/recents.py touches the marker first, then deletes the store;
an ``OSError`` of the deletion raises ``recents_write_failed`` with the marker already written.

Expected (recette 47, point 9: the button stops the writing of the list and deletes the file; the
question of the page says « La liste, les fichiers épinglés et la dernière session sont
effacés »): once the list says it is not kept, no file of the folder of the preferences holds a
path of the list. A deletion that cannot be done either leaves the list kept (the gesture refused
as a whole) or is done once the file is free.
"""

from __future__ import annotations

import os

import httpx
import pytest

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

windows_only = pytest.mark.skipif(os.name != "nt", reason="Windows refuses to delete a file another handle holds")


def _holding(prefs, names) -> dict:
    """The files of the folder of the preferences whose bytes hold a path of the list."""
    left = {}
    for stored in prefs.iterdir():
        if stored.is_file():
            data = stored.read_bytes()
            if b"dossier secret" in data or any(name.encode() in data for name in names):
                left[stored.name] = len(data)
    return left


@windows_only
def test_no_longer_keeping_while_another_program_reads_the_list_leaves_no_path(make_server, tmp_path, monkeypatch):
    prefs = tmp_path / "prefs"
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(prefs / "preferences.json"))
    docs = tmp_path / "dossier secret"
    docs.mkdir()
    names = ("alpha.pdf", "beta.pdf")
    files = []
    for name in names:
        (docs / name).write_bytes(b"%PDF-1.4\n")
        files.append(str(docs / name))
    server = make_server()

    def call(route, body=None):
        return httpx.request("GET" if body is None else "POST", server.url + "/api/recents" + route,
                             json=body, headers=server.headers(), timeout=30)

    for path in files:
        assert call("/open", {"path": path}).status_code == 200
    store = prefs / "recents.json"
    # precondition: the list holds the two paths, and its file names them
    assert [e["path"] for e in call("").json()["recents"]] == [files[1], files[0]]
    assert set(_holding(prefs, names)) == {"recents.json"}

    # precondition of the decor: on this system, a file another handle holds open cannot be deleted
    witness = tmp_path / "witness.json"
    witness.write_text("{}", encoding="utf-8")
    with open(witness, "rb"):
        with pytest.raises(PermissionError):
            os.remove(witness)

    held = open(store, "rb")   # another program reads the list, the way an antivirus or a backup does
    try:
        off = call("/keep", {"keep": False})   # « Ne plus garder les fichiers récents »
    finally:
        held.close()           # the other program lets the file go
    answer = f"{off.status_code} {off.json().get('error') if off.status_code >= 400 else ''}".strip()

    # the page reads the list again (a focus of the window, a tab back on the home screen)
    after = call("")
    assert after.status_code == 200, after.text
    kept_now = after.json()["kept"]
    call("/session", {"paths": []})   # one more call: a deletion done later would be done by now
    left = _holding(prefs, names)
    assert kept_now is not False or not left, (
        f"« Ne plus garder » answered {answer}; the list now says it is not kept (kept={kept_now}), "
        f"yet files of the folder of the preferences still hold its paths once the other program "
        f"let the file go: {left}")
