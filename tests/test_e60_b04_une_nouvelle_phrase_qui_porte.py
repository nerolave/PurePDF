"""Defect of step 60 (validator, round 1): tools/reecrire_textes.py writes a new sentence that carries the quote of
its literal without escaping it: an apostrophe written into a single-quoted JavaScript or Python literal ends the
string, the script and the test no longer parse, and the run exits 0 ("2 fichiers écrits"). The interface has 46
single-quoted shown literals (markup of app/static/liens.js:507, pages.js:83 and 86, scanedit.js:175 and 179...),
and French new sentences are full of apostrophes. Made-up tree in tmp_path; no browser, no window.
"""
import ast
import json
import re
import subprocess
import sys
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent / "tools" / "reecrire_textes.py"

OLD = "Aucun essai ouvert"
NEW = "Aucun essai n'est ouvert"
JS_LINE = re.compile(r"""^\s*el\.title = ('(?:[^'\\\n]|\\.)*'|"(?:[^"\\\n]|\\.)*");\s*$""")


def js_value(literal):
    body = literal[1:-1]
    return re.sub(r"\\(.)", r"\1", body)


def test_a_new_sentence_never_breaks_the_literal_it_is_written_in(tmp_path):
    root = tmp_path / "depot"
    (root / "app" / "static").mkdir(parents=True)
    (root / "tests").mkdir()
    js_path, py_path = root / "app" / "static" / "a.js", root / "tests" / "test_essai.py"
    js_path.write_bytes(b"(function () {\n  el.title = 'Aucun essai ouvert';\n})();\n")
    py_path.write_bytes(b"def test_title(el):\n    assert el.title == 'Aucun essai ouvert'\n")
    table = tmp_path / "table.json"
    table.write_bytes(json.dumps([{"ancienne": OLD, "nouvelle": NEW}], ensure_ascii=False).encode("utf-8"))
    proc = subprocess.run([sys.executable, str(TOOL), str(table), "--racine", str(root)], capture_output=True,
                          text=True, encoding="utf-8")
    assert proc.returncode in (0, 1), "the tool stopped on an error, exit %d" % proc.returncode
    line = js_path.read_bytes().decode("utf-8").splitlines()[1]
    m = JS_LINE.match(line)
    assert m, "the script no longer parses: " + line.strip()
    assert js_value(m.group(1)) in (OLD, NEW), line.strip()
    source = py_path.read_bytes().decode("utf-8")
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise AssertionError("the test no longer parses: %s" % source.splitlines()[1].strip()) from exc
    cited = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    assert OLD in cited or NEW in cited
