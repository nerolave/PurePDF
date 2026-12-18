"""Step 22, B03: the Ctrl+N guard of the global keyboard handler of core.js.

Ctrl+P keeps the exact guard line that step 17 holds, and Ctrl+N has its own guard,
always reached before the test of the open dialogs (never a second window of the
browser or of WebView2, even under a dialog). No browser needed.
"""

from __future__ import annotations

import re
from pathlib import Path

CORE = Path(__file__).resolve().parents[1] / "app" / "static" / "core.js"


def _handler() -> str:
    core = CORE.read_text(encoding="utf-8")
    start = core.index('const printKey = e.key.toLowerCase() === "p"')
    end = core.index("if (action)", start)
    return core[start:end]


def test_ctrl_p_guard_line_of_step_17_unchanged():
    handler = _handler()
    assert "if (printKey) e.preventDefault();" in handler
    assert not re.search(r"if \(printKey\s*\|\|", handler), "the Ctrl+P guard is shared"


def test_ctrl_n_has_its_own_guard_before_the_dialog_test():
    handler = _handler()
    key = re.search(r'const newKey\s*=\s*e\.key\.toLowerCase\(\)\s*===\s*"n"\s*&&\s*!e\.shiftKey;', handler)
    assert key, "no newKey for Ctrl+N"
    guard = handler.find("if (newKey) e.preventDefault();")
    assert guard != -1, "Ctrl+N has no guard of its own"
    dialog = handler.find('if (document.querySelector("dialog[open]")) return;')
    assert dialog != -1, "dialog test not found"
    assert key.end() <= guard < dialog, "the Ctrl+N guard must come before the dialog test"
    assert handler.find("if (printKey) e.preventDefault();") < dialog
