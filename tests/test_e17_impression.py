"""Step 17, static checks of printing (recette point 12): no browser needed.

The button and its shortcut are in the page, the print logic lives in app/static/print.js,
the native API of the window stays "open" and "save" only, and print.js names no address
outside the local server.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"


def test_print_button_in_top_bar_with_icon_and_title():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    bar = re.search(r'<header class="top" id="toolbar".*?</header>', html, re.S)
    assert bar, "top bar not found"
    button = re.search(r'<button[^>]*id="btn-print"[^>]*>([^<]*)</button>', bar.group(0))
    assert button, "no #btn-print in the top bar"
    tag = button.group(0)
    assert 'title="Imprimer (Ctrl+P)"' in tag
    assert 'data-icon="print"' in tag
    assert " disabled" in tag, "the button is disabled until a document is open"
    assert button.group(1).strip() == "Imprimer"
    assert '<symbol id="i-print"' in html, "the icon belongs to the icon set of the page"


def test_ctrl_p_in_global_keyboard_handler():
    core = (STATIC / "core.js").read_text(encoding="utf-8")
    assert re.search(r'printKey\s*=\s*e\.key\.toLowerCase\(\)\s*===\s*"p"', core)
    assert "if (printKey) e.preventDefault();" in core
    assert "Editor.print" in core


def test_print_logic_in_print_js():
    script = (STATIC / "print.js").read_text(encoding="utf-8")
    assert "window.print()" in script
    assert "Editor.imageUrl" in script
    assert "afterprint" in script
    assert "Editor.print = print" in script


def test_native_api_stays_open_and_save():
    tree = ast.parse((ROOT / "app" / "window.py").read_text(encoding="utf-8"))
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_native_functions")
    inner = [n.name for n in fn.body if isinstance(n, ast.FunctionDef)]
    # step 19 adds close_window (the closing question asked by the page), nothing else
    assert inner == ["pick_files", "pick_save_path", "close_window"]
    last = fn.body[-1]
    assert isinstance(last, ast.Return) and isinstance(last.value, ast.Tuple)
    assert [e.id for e in last.value.elts] == ["pick_files", "pick_save_path", "close_window"]
    construction = ast.unparse(tree)
    assert "NativeApi(**{f.__name__: f for f in functions})" in construction
    assert "window.expose(*functions)" in construction


def test_print_js_names_no_outside_address():
    script = (STATIC / "print.js").read_text(encoding="utf-8")
    outside = [a for a in re.findall(r"\b(?:https?|wss?|ftp)://[^\s\"'`)]+", script)
               if not a.split("://", 1)[1].startswith("127.0.0.1")]
    assert outside == []
    assert "fetch(" not in script and "XMLHttpRequest" not in script and "sendBeacon" not in script
