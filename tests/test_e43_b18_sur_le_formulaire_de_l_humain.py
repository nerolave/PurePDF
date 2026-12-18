"""Step 43, point 10 (at the opening), on the form of the human: the first page arrives later.

Defect: ``document.open_bytes`` now settles the whole form before it returns (``_settling``:
``_freeze`` redraws the 1 790 widgets of the 27 pages, then one update per page), and only then can
the page ask for the image of its first page. On the file as it is the opening reads the file and
the first image redraws the widgets of that page only. Probe sonde_cout.py of the validator, main
against the branch alternated: opening then image of page 1 at zoom 1.5 in 100 and 101 ms on main,
210 and 214 ms on the branch.

Expected (recipe 43, point 10): « à l'ouverture, la première page n'arrive pas plus tard ».
Measured as test_e43_parcours does: no absolute duration, the ratio of two medians of 3 taken one
after the other in this test, the world of reference (the file as it is, the code path of main) then
the settled one, with a tenth of margin for the noise of a shared computer. Skipped when the form of
the human (ignored by git) is absent.
"""

from __future__ import annotations

import statistics
import time

import pytest

from app.engine import document
from app.routes import document as document_routes
from fixtures import e43_pdfs


def _first_page(settled: bool, data: bytes) -> tuple[bool | None, float]:
    """(flag of the open document, median of 3 openings until the image of the first page)."""
    spent, flag = [], None
    for _ in range(3):
        document.close()
        with e43_pdfs.world(settled):
            t = time.perf_counter()
            document.open_bytes(data, name="recueil.pdf")
            document_routes.page_png(0, 1.5)
            spent.append((time.perf_counter() - t) * 1000)
            with document.locked() as doc:
                flag = e43_pdfs.flag_of(doc)
            e43_pdfs.check_world()
        document.close()
    return flag, statistics.median(spent)


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="B18 refusé par le pilote le 2026-11-27 : la page montrée arrive plus tôt (734 ms contre 1 318), les 90 ms du figeage sont un coût interne payé une fois par ouverture, étape 43")
def test_the_first_page_does_not_arrive_later_at_the_opening():
    path = e43_pdfs.human_form()
    if path is None:
        pytest.skip("the form of the human is absent (ignored by git)")
    data = path.read_bytes()
    as_it_is_flag, as_it_is = _first_page(False, data)
    settled_flag, settled = _first_page(True, data)
    # preconditions, read apart: the file as it is carries the flag, the settled one not
    assert as_it_is_flag is True and settled_flag is not True
    assert settled <= 1.1 * as_it_is, (
        f"first page after {settled:.0f} ms settled against {as_it_is:.0f} ms on the file as it is")
