"""77/B05 and 77/B13: an installer left behind by a newer version goes; one changed on the disk since its
download is refused when its installation is asked, the window still open."""

from __future__ import annotations

import hashlib
import os
import time
from types import SimpleNamespace

from app import mise_a_jour as m


def _place(tmp_path, monkeypatch):
    monkeypatch.setattr(m, "folder", lambda: tmp_path)
    m.download_folder().mkdir()


def _put(name, data=b"x", age=0.0):
    path = m.download_folder() / name
    path.write_bytes(data)
    os.utime(path, (time.time() - age,) * 2)
    return path


def test_the_installer_of_a_version_replaced_goes(tmp_path, monkeypatch):
    _place(tmp_path, monkeypatch)
    old = _put("PurePDF-Setup_v98.0.exe", age=7200)
    ready = _put("PurePDF-Setup_v99.0.exe", age=7200)
    fresh = _put("PurePDF-Setup_v99.1.exe", age=10)      # just finished by another window
    part = _put("PurePDF-Setup_v99.2.exe.part", age=7200)
    other = _put("notes.txt", age=7200)
    state = m.tidy({"ready": {"version": "99.0", "file": ready.name}})
    assert state["ready"]["file"] == ready.name
    assert not old.exists()
    assert all(p.exists() for p in (ready, fresh, part, other))


def test_a_damaged_installer_is_refused_before_the_window_closes(tmp_path, monkeypatch):
    _place(tmp_path, monkeypatch)
    good = b"installer" * 50
    path = _put("PurePDF-Setup_v99.0.exe", good)
    release = SimpleNamespace(version="99.0", size=len(good), sha256=hashlib.sha256(good).hexdigest())
    state = {"ready": {"version": "99.0", "file": path.name, "sha256": release.sha256, "size": release.size}}
    monkeypatch.setattr(m, "update_available", lambda source: True)
    monkeypatch.setattr(m, "read_state", lambda: state)
    monkeypatch.setattr(m, "stored_release", lambda s, source: release)
    monkeypatch.setattr(m, "change_state", lambda change: change(state))
    assert m.ask_install("maintenant") is True and state["install"] == "maintenant"
    state.update(install="fermeture", documents=["C:/a.pdf"])
    path.write_bytes(good[:-1] + b"!")
    assert m.ask_install("maintenant") is False
    assert not {"install", "ready", "documents"} & set(state) and not path.exists()
