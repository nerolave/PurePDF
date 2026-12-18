"""Step 68, defect: a long name after ``function`` freezes the analysis, JavaScript blocked.

``_PARAMS`` (``\\bfunction\\s*[A-Za-z_$]*[\\w$]*\\s*\\(``) backtracks in a time that grows as the
square of the name: a script ``function aaaa...`` (40 000 letters, 40 kB) takes about 13 s to
analyse, 160 kB about 3 min, a few hundred kB hours. The analysis runs at the opening, under the
lock of the document (GET /api/javascript of app/routes/javascript.py), while the JavaScript is
still blocked: a PDF made for it freezes its document before the user chose anything. Recette 68,
point 1 (analysis without running anything) and the property « nothing of a script blocks the
document ».

Expected: the analysis of such a script ends in well under 2 s, as for a script of the same length
without that shape. Observed: about 13 s for 40 000 letters, a square growth.
"""

from __future__ import annotations

import time

import pymupdf

from app.engine import javascript
from fixtures import e68_pdfs as f

N = 40_000


def _analyse_seconds(code: str) -> float:
    doc = pymupdf.open("pdf", f._form({"produit_b4_l4": code}))
    start = time.perf_counter()
    scripts = javascript.analyse(doc)
    took = time.perf_counter() - start
    assert len(scripts) == 1, scripts
    return took


def test_precondition_a_script_of_the_same_length_is_analysed_at_once():
    assert _analyse_seconds("var " + "a" * N + "=1;") < 2


def test_a_long_name_after_function_is_analysed_at_once():
    took = _analyse_seconds("function " + "a" * N)
    assert took < 2, f"the analysis took {took:.1f} s"
