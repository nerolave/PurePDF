"""Step 34, defect: app/window.py compiles with a SyntaxWarning (invalid escape sequence).

The docstring of ``real_path`` (fix of B22) writes the share of the PC as ``\\\\localhost\\C$`` in a
plain string: ``\\C`` is no escape of Python, which says « SyntaxWarning: invalid escape sequence
'\\C' » at each compilation of the module (every pytest run of the window shows it, and the build
of the executable), and which a later Python turns into a SyntaxError.

Expected: app/window.py compiles with no warning (a raw docstring, or the backslash doubled).
"""

from __future__ import annotations

import warnings
from pathlib import Path

WINDOW = Path(__file__).resolve().parents[1] / "app" / "window.py"


class Precondition(Exception):
    pass


def test_window_module_compiles_without_a_syntax_warning():
    if not WINDOW.is_file():
        raise Precondition(f"no {WINDOW}")
    source = WINDOW.read_text(encoding="utf-8")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        compile(source, str(WINDOW), "exec")
    said = [f"line {w.lineno}: {w.message}" for w in caught if issubclass(w.category, SyntaxWarning)]
    assert not said, f"app/window.py compiles with {len(said)} SyntaxWarning: {said}"
