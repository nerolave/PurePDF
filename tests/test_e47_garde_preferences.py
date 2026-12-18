"""Step 47: a guard that makes a test of the step fail as soon as the folder of the preferences, where
the list of the recent files lives, resolves outside the temporary folders of pytest.

Why: on 2026-11-29 a probe called ``monkeypatch.undo()``, which also dropped the
``EDITEUR_PDF_PREFERENCES`` set by the autouse fixture of the conftest; the test server, which runs in
the process of the test, then wrote ``recents.json`` and ``recents.lock`` into the real folder of
the user. The paths of the list are private: no test may ever read or write that folder.

How: every test module of the step imports ``never_the_real_preferences`` (autouse). It checks, at the
start and at the end of each test, that ``EDITEUR_PDF_PREFERENCES`` names a file under the base
temporary folder of the session (also what a child process inherits), and it replaces
``app.routes.recents.folder``, the one place that resolves the folder for the list, the marker of
« Ne plus garder », the lock and the copies, by a version that refuses (raises, so nothing is read
or written) and records any resolution outside it. A recorded resolution fails the test at its end,
even when the server swallowed the error into an answer 500.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from app.routes import recents


class RealPreferences(RuntimeError):
    """The folder of the preferences resolved outside the temporary folders of the test session."""


def _inside(path: Path, base: Path) -> bool:
    here = os.path.normcase(os.path.abspath(path))
    root = os.path.normcase(os.path.abspath(base))
    return here == root or here.startswith(root.rstrip("\\/") + os.sep)


def _named(base: Path) -> str | None:
    """What is wrong with EDITEUR_PDF_PREFERENCES, None when it names a file under ``base``."""
    named = os.environ.get("EDITEUR_PDF_PREFERENCES")
    if not named:
        return "EDITEUR_PDF_PREFERENCES is not set: the real folder of the user would be used"
    if not _inside(Path(named), base):
        return "EDITEUR_PDF_PREFERENCES names a file outside the temporary folders of the test session"
    return None


@pytest.fixture(autouse=True)
def never_the_real_preferences(tmp_path_factory):
    # autouse fixtures of the conftests (which set EDITEUR_PDF_PREFERENCES) run before this one
    base = Path(tmp_path_factory.getbasetemp())
    wrong = _named(base)
    assert wrong is None, wrong   # no path in the message: the real folder is never named
    seen: list[str] = []
    real = recents.folder

    def guarded() -> Path:
        where = real()
        if not _inside(where, base):
            seen.append("the folder of the list resolved outside the temporary folders of the test session")
            raise RealPreferences(seen[-1])
        return where

    # set by hand, not by monkeypatch: a monkeypatch.undo() in the test must not lift the guard
    recents.folder = guarded
    try:
        yield seen
    finally:
        recents.folder = real
    wrong = _named(base)
    assert wrong is None, f"at the end of the test: {wrong} (monkeypatch.undo() drops it too)"
    assert not seen, f"{len(seen)} time(s): {seen[0]}"


def test_the_guard_refuses_a_folder_outside_the_temporary_folders(never_the_real_preferences, monkeypatch,
                                                                   tmp_path_factory):
    """Negative control of the guard: a preferences file outside the base temporary folder (never
    created: the guard raises before anything is read or written) is refused and recorded."""
    base = Path(tmp_path_factory.getbasetemp())
    outside = Path(base.anchor) / "e47-guard-never-created" / "preferences.json"
    assert not _inside(outside, base) and not outside.parent.exists()  # precondition
    with monkeypatch.context() as held:
        held.setenv("EDITEUR_PDF_PREFERENCES", str(outside))
        with pytest.raises(RealPreferences):
            recents.store_path()
        with pytest.raises(RealPreferences):
            recents.kept()
        held.delenv("EDITEUR_PDF_PREFERENCES")
        with pytest.raises(RealPreferences):
            recents.folder()
    assert len(never_the_real_preferences) == 3
    assert not outside.parent.exists()
    never_the_real_preferences.clear()   # the refusals above were wanted


def test_the_guard_lets_the_folder_of_the_test_through(tmp_path_factory):
    assert recents.folder().is_relative_to(tmp_path_factory.getbasetemp())
