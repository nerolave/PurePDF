"""Step 65, B18 (54/B06, point 21 of the recipe): the lot of the pipe of the gathering is bounded.

``window.gather`` (app/window.py) extended its lot with every message of 100 paths at most,
without bound, and ``main`` (app/__main__.py) did not count it again: three messages of 100 paths
made a lot past ``ASSEMBLE_MAX_FILES``, which the window refused, and a second window opened on
« Erreur inattendue ». Expected: the bound of one message, ``ASSEMBLE_MAX_FILES`` (100 files, as
app/engine/assembler.py takes them), holds for the lot gathered: the gathering keeps no more than
one path past it, and ``main`` refuses a lot past it with the refusal of a command line too long.
"""

from __future__ import annotations

import os
import sys
import threading
import time

import pytest

import app.__main__ as entry
from app import window as appwin

MAX = appwin.ASSEMBLE_MAX_FILES


@pytest.fixture
def own_pipes(monkeypatch, tmp_path):
    """The pipes of this test apart from any window of the PC (instance_address reads it)."""
    monkeypatch.setenv("EDITOR_CDP_USER_DATA", str(tmp_path / "wv2"))


@pytest.mark.skipif(os.name != "nt", reason="the pipe of the gathering is Windows only")
def test_the_gathering_keeps_no_more_than_one_path_past_the_bound(own_pipes, tmp_path):
    answer = {}
    thread = threading.Thread(target=lambda: answer.setdefault(
        "lot", appwin.gather([str(tmp_path / "first.pdf")], quiet=1.5, longest=8.0)))
    thread.start()
    time.sleep(0.3)
    for batch in range(3):
        sent = appwin.hand_over_message(appwin.gather_address(), {"assemble": [
            str(tmp_path / f"b{batch}-{i}.pdf") for i in range(MAX)]}, wait=5.0)
        assert sent, "precondition: the gathering takes the message"
    thread.join(15)
    assert len(answer["lot"]) == MAX + 1, len(answer["lot"])


def test_main_refuses_a_lot_past_the_bound(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(appwin, "run", lambda path=None, action=None: seen.append(("run", path, action)))
    monkeypatch.setattr(appwin, "say_refusal", lambda text: seen.append(("refusal", text)))
    monkeypatch.setattr(appwin, "gather", lambda paths: [str(tmp_path / f"f{i}.pdf") for i in range(3 * MAX)])
    first = tmp_path / "f0.pdf"
    first.write_bytes(b"%PDF-1.4\n")
    monkeypatch.setattr(sys, "argv", ["EditeurPDF.exe", "--assembler", str(first)])
    with pytest.raises(SystemExit) as ended:
        entry.main()
    assert ended.value.code == entry.REFUSED
    assert seen == [("refusal", f"Plus de {MAX} fichiers ont été choisis : assemblez-les en plusieurs fois.")]
