"""Step 37, recipe point 3 (paths of a Mac), validator t2 (security): ``/dev`` reached through
``/Volumes/Macintosh HD`` passes the refusal of the devices.

Defect: on a Mac, ``app/engine/overlay._checked_posix`` refuses a path whose normal form is ``/dev``
or starts with ``/dev/`` (« Only /dev stays refused, the devices of macOS »; B12 added the case).
The comparison is made on the text only (``posixpath.normpath``, no link followed). Every Mac since
macOS 10.15 has the link ``/Volumes/Macintosh HD -> /`` (the startup disk, shown in the Finder
beside the shares of ``/Volumes``), so ``/Volumes/Macintosh HD/dev/null`` or
``/Volumes/Macintosh HD/dev/fd/0`` name the devices of ``/dev``, and they are kept as local paths
by ``checked_path`` and ``checked_source`` (open, insert, merge, images). A link made by anyone
(``ln -s /dev ~/d``, or a link to ``/dev`` held in an unzipped archive) does the same. This is B12
under another spelling.

What still stops a device today: the callers test ``os.path.isfile`` after the check, which follows
the link and refuses a character device; ``/dev/fd/<n>`` of a regular file still passes that test.

The test makes ``sys.platform`` that of a Mac, as tests/test_e37_portable.py does, and models the
link of macOS in ``realpath`` (``os.path.realpath`` and ``posixpath.realpath``, the functions that
follow links on a Mac), since this PC has no such link. Expected: a path that leads into ``/dev``
through the link of the startup disk is refused as ``/dev/null`` is (``DocumentError``
``invalid_input``). Not confirmed on a real Mac (none here): the link
``/Volumes/Macintosh HD -> /`` is that of macOS 10.15 and later, deduced, not run.
"""

from __future__ import annotations

import os
import posixpath
import sys

import pytest

from app.engine import overlay
from app.engine.document import DocumentError

# the links of every Mac to its startup disk, as macOS 10.15 and later lay them out
MAC_LINKS = ("/System/Volumes/Data/Volumes/Macintosh HD", "/Volumes/Macintosh HD")


def _mac_realpath(path, *args, **kwargs):
    path = posixpath.normpath(os.fspath(path))
    for link in MAC_LINKS:
        if path == link or path.startswith(link + "/"):
            return posixpath.join("/", path[len(link):].lstrip("/"))
    return path


@pytest.fixture
def mac(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(posixpath, "realpath", _mac_realpath)
    monkeypatch.setattr(os.path, "realpath", _mac_realpath)


def test_the_reference_path_of_dev_is_refused(mac):
    with pytest.raises(DocumentError):
        overlay.checked_path("/dev/null")


@pytest.mark.parametrize("check", ["checked_path", "checked_source"])
@pytest.mark.parametrize("given", ["/Volumes/Macintosh HD/dev/null",
                                   "/Volumes/Macintosh HD/dev/fd/0",
                                   "/System/Volumes/Data/Volumes/Macintosh HD/dev/zero"])
def test_dev_through_the_link_of_the_startup_disk_is_refused_on_a_mac(mac, given, check):
    try:
        kept = getattr(overlay, check)(given)
    except DocumentError as err:
        assert err.code == "invalid_input"
        return
    pytest.fail(f"{check}({given!r}) kept {kept!r}: on a Mac /Volumes/Macintosh HD is a link to /, "
                "so this is a device of /dev")
