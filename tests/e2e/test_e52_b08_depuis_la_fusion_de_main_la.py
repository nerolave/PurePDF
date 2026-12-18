"""Step 52, defect of the validator (t3 ergonomics): since the merge of main (576637a, the folder of
the preferences of a test lives outside tmp_path, by tmp_path_factory), the guard of ``Served`` in
test_e52_copie_de_secours.py refuses the preferences the conftest gives, so every test of the step
that launches a server in a child process fails before it exercises anything.

``Served.__init__`` asserts ``str(run_dir.parent) in str(prefs)``: the preferences had to lie under
the tmp_path of the test. They now lie in ``<basetemp>/preferences<N>/``. The tests of points 1 to 4
(test_e52_copie_de_secours.py, the control test of the recipe), the tests of B03, B06 and their
neighbours all build ``Served(tmp_path / "run0", _preferences_file)`` and fail on that assertion.
Expected (point 11, the proof of the step): a server launched the way the tests of the step do,
with the preferences of the conftest, starts.
"""

from __future__ import annotations

from test_e52_copie_de_secours import Served


def test_served_accepts_the_preferences_the_conftest_gives(tmp_path, _preferences_file):
    # precondition: the preferences of the conftest are a file of the test, outside tmp_path
    assert _preferences_file.name == "preferences.json"
    assert "preferences" in str(_preferences_file.parent.name)
    assert tmp_path not in _preferences_file.parents
    s = None
    try:
        try:
            s = Served(tmp_path / "run0", _preferences_file)
        except AssertionError as refused:
            raise AssertionError(
                f"the guard of Served refuses the preferences of the conftest ({_preferences_file}) "
                f"for a run folder under tmp_path ({tmp_path}): {refused}") from None
        assert s.http.get("/api/document").json() == {"open": False}
    finally:
        if s is not None:
            s.kill()
