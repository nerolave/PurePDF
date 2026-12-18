"""Step 37, recipe point 3 (paths of a Mac), validator t2: ``/DEV/...`` passes the refusal of the devices.

Defect: on a Mac, ``app/engine/overlay._checked_posix`` refuses a path whose normal form is ``/dev`` or
starts with ``/dev/`` (« Only /dev stays refused, the devices of macOS »). The comparison is by case.
The startup disk of a Mac is APFS without case sensitivity by default: ``/DEV/null``, ``/Dev/zero``
or ``/dev/../DEV/fd/0`` name the same folder ``/dev``, whose devices are opened on the mount of
devfs below it. Those paths are kept as local paths, so an open or a save by path reaches a
device (``/DEV/zero``, ``/DEV/random``, ``/DEV/stdin`` never end a read).

The test makes ``sys.platform`` that of a Mac, as tests/test_e37_portable.py does. Expected: a path
of ``/dev`` in any case is refused as ``/dev/null`` is (DocumentError ``invalid_input``).
Not confirmed on a real Mac (none here): the default APFS of macOS is case insensitive, and the
lookup of ``/DEV`` there is deduced, not run.
"""

from __future__ import annotations

import sys

import pytest

from app.engine import overlay
from app.engine.document import DocumentError


@pytest.fixture
def mac(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")


def test_the_reference_path_of_dev_is_refused(mac):
    with pytest.raises(DocumentError):
        overlay.checked_path("/dev/null")


@pytest.mark.parametrize("given", ["/DEV/null", "/Dev/zero", "/dev/../DEV/fd/0", "/DEV"])
def test_a_path_of_dev_in_another_case_is_refused_on_a_mac(mac, given):
    try:
        kept = overlay.checked_path(given)
    except DocumentError as err:
        assert err.code == "invalid_input"
        return
    pytest.fail(f"{given!r} kept as {kept!r}: on the case-insensitive disk of a Mac it is a device of /dev")
