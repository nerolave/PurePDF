"""Step 37 (pilot, 2026-11-26): one rule of paths on a Mac.

``structure._target`` (Protection) and ``selection._target`` (« Enregistrer l'image », « Enregistrer
le tableau ») follow, on a Mac, the rule of ``overlay.checked_path``: a path in ``/dev``, under any
case or through ``..``, and a zero byte are refused there as by the opening of a document. On
Windows their own rule is unchanged (the tests of steps 13, 20 and 33 keep it).
"""

from __future__ import annotations

import sys

import pytest

from app.engine import selection, structure
from app.engine.document import DocumentError


@pytest.fixture
def mac(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")


@pytest.mark.parametrize("given", ["/dev/null.pdf", "/DEV/disk0.pdf", "/Users/../dev/fd/3.pdf",
                                   "/Users/ami/a\x00.pdf"])
def test_protection_refuses_on_a_mac_what_the_opening_refuses(mac, given):
    # the code of overlay.checked_path, not a later refusal (no folder /dev on this PC)
    with pytest.raises(DocumentError) as err:
        structure._target(given, False, None)
    assert err.value.code == "invalid_input"


@pytest.mark.parametrize("given", ["/dev/null.png", "/DEV/x.csv", "/Volumes/../dev/fd/3.png",
                                   "/Users/ami/a\x00.png"])
def test_the_saves_of_selection_refuse_on_a_mac_what_the_opening_refuses(mac, given):
    with pytest.raises(DocumentError) as err:
        selection._target(given, (".png", ".csv"))
    assert err.value.code == "invalid_input"


def test_a_relative_path_keeps_its_refusal_codes_on_a_mac(mac):
    with pytest.raises(DocumentError) as err:
        structure._target("a.pdf", False, None)
    assert err.value.code == "structure_relative_path"
    with pytest.raises(DocumentError) as err:
        selection._target("a.png", (".png",))
    assert err.value.code == "bad_path"
