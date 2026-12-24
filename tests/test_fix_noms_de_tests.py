"""Two test files never share a base name.

`tests/` and `tests/e2e/` hold no `__init__.py`: pytest imports both files under
the same module name and the collection of the whole suite stops there, while
each file still passes when it is launched alone.
"""
from collections import defaultdict
from pathlib import Path

TESTS = Path(__file__).resolve().parent


def _shared_names(root: Path) -> dict:
    places = defaultdict(list)
    for path in root.rglob("test_*.py"):
        places[path.name].append(path.relative_to(root).as_posix())
    return {name: sorted(found) for name, found in places.items() if len(found) > 1}


def test_no_two_test_files_share_a_base_name():
    assert _shared_names(TESTS) == {}, "give the end-to-end one the suffix _page"


def test_the_check_sees_a_shared_name(tmp_path):
    (tmp_path / "e2e").mkdir()
    for place in ("test_a.py", "e2e/test_a.py", "e2e/test_b.py"):
        (tmp_path / place).write_text("", encoding="utf-8")
    assert _shared_names(tmp_path) == {"test_a.py": ["e2e/test_a.py", "test_a.py"]}
