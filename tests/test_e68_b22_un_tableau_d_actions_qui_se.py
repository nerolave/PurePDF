"""Step 68, security pass of turn 10: an array of actions that names itself never ends the reading.

Defect: ``_actions`` (app/engine/javascript.py) never put an indirect array in ``seen``: an
``/OpenAction`` that is an array of 64 references to itself starts up to 64^16 calls (over
2 000 000 in 2.4 s, without end). The run walks the same way (``activate``, ``_script``).

Expected (recette points 2, 4, 6 and 10): the whole walk of the actions, analysis and run, bounds
its total work per document, marks every indirect object it visits (arrays too), and a file that
reaches the bound is « suspect », as one past MAX_SCRIPTS (B21). Each case runs in a child process
bounded by a delay, so a defect fails the test instead of holding the suite.
"""

from __future__ import annotations

import os
import subprocess
import sys
import textwrap

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DELAY = 30  # seconds; a fixed file ends in well under one

_BUILD = textwrap.dedent("""
    import sys, time, pymupdf
    sys.path.insert(0, sys.argv[1])
    from app.engine import javascript as j

    def self_array():
        d = pymupdf.open(); d.new_page()
        x = d.get_new_xref()
        d.update_object(x, "[" + " ".join(f"{x} 0 R" for _ in range(64)) + "]")
        return d, x

    def diamond(levels=30):
        # A holds B twice, B holds C twice ... the last one holds a JavaScript action
        d = pymupdf.open(); d.new_page()
        xs = [d.get_new_xref() for _ in range(levels)]
        leaf = d.get_new_xref()
        d.update_object(leaf, "<</S/JavaScript/JS (event.rc = true;)>>")
        for i, x in enumerate(xs):
            nxt = xs[i + 1] if i + 1 < levels else leaf
            d.update_object(x, f"[{nxt} 0 R {nxt} 0 R]")
        return d, xs[0]
""")

_CASES = {
    "open_action_self_array": """
        d, x = self_array()
        d.xref_set_key(d.pdf_catalog(), "OpenAction", f"{x} 0 R")
        j.analyse(d)
    """,
    "open_action_diamond": """
        d, x = diamond()
        d.xref_set_key(d.pdf_catalog(), "OpenAction", f"{x} 0 R")
        s = j.analyse(d)
        assert any("event.rc" in e["head"] for e in s), s
    """,
    "field_calculation_self_array_run": """
        d, x = self_array()
        w = pymupdf.Widget(); w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT; w.field_name = "t"
        w.rect = pymupdf.Rect(50, 50, 250, 75); d[0].add_widget(w)
        wx = next(d[0].widgets()).xref
        d.xref_set_key(wx, "AA", f"<</C {x} 0 R>>")
        d.xref_set_key(d.pdf_catalog(), "AcroForm/CO", f"[{wx} 0 R]")
        d = pymupdf.open("pdf", d.tobytes())
        j.analyse(d)
        j._script(j._order(d)[0], "C")
        j.builtin_calculate(d)
    """,
    "field_calculation_diamond_run": """
        d, x = diamond()
        w = pymupdf.Widget(); w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT; w.field_name = "t"
        w.rect = pymupdf.Rect(50, 50, 250, 75); d[0].add_widget(w)
        wx = next(d[0].widgets()).xref
        d.xref_set_key(wx, "AA", f"<</C {x} 0 R>>")
        d.xref_set_key(d.pdf_catalog(), "AcroForm/CO", f"[{wx} 0 R]")
        d = pymupdf.open("pdf", d.tobytes())
        j.analyse(d)
        j._script(j._order(d)[0], "C")
    """,
    "names_javascript_self_array_run": """
        d, x = self_array()
        d.xref_set_key(d.pdf_catalog(), "Names", f"<</JavaScript <</Names [(a) {x} 0 R]>>>>")
        d = pymupdf.open("pdf", d.tobytes())
        j.analyse(d)
        j.activate(d)
        j.deactivate(d)
    """,
}


def _run(body: str) -> subprocess.CompletedProcess:
    code = _BUILD + textwrap.dedent(body) + "\nprint('done')\n"
    # The negative control runs pytest with the Python of the machine, which finds PyMuPDF only
    # through the path conftest.py adds: the child gets the same path.
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p))
    return subprocess.run([sys.executable, "-c", code, ROOT], capture_output=True, text=True,
                          timeout=DELAY, cwd=ROOT, env=env)


@pytest.mark.parametrize("case", sorted(_CASES))
def test_a_walk_of_the_actions_ends_quickly(case):
    try:
        got = _run(_CASES[case])
    except subprocess.TimeoutExpired:
        pytest.fail(f"{case}: the walk of the actions did not end within {DELAY} s")
    assert got.returncode == 0 and "done" in got.stdout, got.stderr[-2000:]


def test_a_file_past_the_work_bound_is_suspect_and_details_say_why():
    """1 000 links each name the same array of 64 distinct actions: every chain is read anew
    (B19), the total work passes the bound, and the file is red with one line that says why."""
    body = """
        d = pymupdf.open(); d.new_page()
        acts = []
        for _ in range(64):
            a = d.get_new_xref(); d.update_object(a, "<</S/Named/N/NextPage>>"); acts.append(a)
        arr = d.get_new_xref()
        d.update_object(arr, "[" + " ".join(f"{a} 0 R" for a in acts) + "]")
        links = " ".join(f"<</Type/Annot/Subtype/Link/Rect [0 0 10 10]/A {arr} 0 R>>"
                         for _ in range(1000))
        d.xref_set_key(d[0].xref, "Annots", "[" + links + "]")
        d = pymupdf.open("pdf", d.tobytes())
        s = j.analyse(d)
        capped = [e for e in s if e["key"] == "limit"]
        assert j.dangerous(s) and len(capped) == 1, (len(s), j.counts(s))
        assert capped[0]["class"] == j.SUSPECT and "pas lu" in capped[0]["reason"], capped[0]
    """
    try:
        got = _run(body)
    except subprocess.TimeoutExpired:
        pytest.fail(f"the reading did not end within {DELAY} s")
    assert got.returncode == 0 and "done" in got.stdout, got.stderr[-2000:]
