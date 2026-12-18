"""Step 73: a share that comes back between the two questions of ``recents.probe``.

``probe`` asks isfile, then isdir of the share. When the share came back in between, the file was
said « missing », a state the home screen never tries again. No address of the network is asked:
the answers of the system are replaced.
"""

from __future__ import annotations

import os

import pytest

from app.routes import recents

PATH = "\\\\serveur\\partage\\rapport.pdf"


@pytest.mark.parametrize("later, said", [(True, "ok"), (False, "missing")])
def test_a_share_back_between_the_two_questions(monkeypatch, later, said):
    answers = [False, later]   # the share is down, then back with the file there or not
    monkeypatch.setattr(os.path, "isfile", lambda path: answers.pop(0))
    monkeypatch.setattr(os.path, "isdir", lambda path: True)
    assert recents.probe(PATH) == said


def test_a_share_down_is_asked_only_once(monkeypatch):
    answers = [False]
    monkeypatch.setattr(os.path, "isfile", lambda path: answers.pop(0))
    monkeypatch.setattr(os.path, "isdir", lambda path: False)
    assert recents.probe(PATH) == "unreachable"
