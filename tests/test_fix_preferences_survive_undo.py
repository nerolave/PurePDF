"""The preferences folder of a test stays its own after ``monkeypatch.undo()``.

On 2026-11-29 a probe called ``monkeypatch.undo()`` and a test server then wrote the recent files in the
real folder of the user: the autouse fixture had set the variable through the MonkeyPatch of the test.
"""
import os
from pathlib import Path

from app.routes import preferences


def test_undo_of_the_test_keeps_the_preferences_in_the_temporary_folder(tmp_path_factory, monkeypatch):
    monkeypatch.setenv("SOME_OTHER_VARIABLE_OF_THE_TEST", "1")
    monkeypatch.undo()
    assert "SOME_OTHER_VARIABLE_OF_THE_TEST" not in os.environ
    resolved = Path(preferences.preferences_path()).resolve()
    assert tmp_path_factory.getbasetemp().resolve() in resolved.parents, f"the preferences resolve outside the test folder: {resolved}"
