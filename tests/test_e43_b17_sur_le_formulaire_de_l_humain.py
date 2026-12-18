"""Step 43, point 10 (cost after an operation), on the form of the human: the engine keeps the gain
the human accepted after an operation.

Defect: after a filling, the engine handles what the page asks (the write ``POST /api/overlay/field``,
then the one ``GET /api/overlay/fields`` of the revision and the image of the page shown). On the
settled form the list of fields is cheaper (no page redrawn at each load), but ``document.apply``
costs more: its undo snapshot (``_snapshot``, ``tobytes``) now writes the 1 790 appearances redrawn
by MuPDF, 2.42 MB against 1.61 MB, 171 to 219 ms against 104 to 109 ms on main (probe
sonde_snapshot.py of the validator); the rule of B10 itself (``_after``) costs about 9 ms. With the
route handlers of the page, one operation costs 821 and 839 ms settled against 1 000 and 1 036 ms on
main (probe sonde_cout_routes.py, alternated, medians of 7): about 18 % less, not a quarter.

Expected (recipe 43, point 10, amended on 2026-11-27): the gain accepted holds, the engine busy at
least 5 % less long than with the code of main (a quarter asked first). Measured here as test_e43_parcours does: no absolute duration, only the
ratio of the medians of the two worlds, taken alternated in this very test, the world of reference
(the file as it is, the code path of main) and the settled one. Skipped when the form of the human (ignored
by git) is absent.
"""

from __future__ import annotations

import statistics
import time

import pytest

from app.engine import document, overlay
from app.routes import document as document_routes
from app.routes import overlay as overlay_routes
from fixtures import e43_pdfs

OPERATIONS = 7
ROUNDS = 3


def _session(settled: bool, data: bytes) -> tuple[bool | None, float]:
    """(flag of the open document, median of the engine time of one filling and what follows)."""
    document.close()
    with e43_pdfs.world(settled):
        document.open_bytes(data, name="recueil.pdf")
        document_routes.page_png(0, 1.5)
        with document.locked() as doc:
            flag = e43_pdfs.flag_of(doc)
            target = [f for f in overlay.list_fields(doc)["fields"]
                      if f["kind"] == "text" and f["page"] == 0 and not f["readonly"]][0]
        spent = []
        for i in range(OPERATIONS):
            t = time.perf_counter()
            token = overlay_routes.fields()["doc_token"] if i == 0 else token  # noqa: F821
            overlay_routes.set_field({"page": 0, "xref": target["xref"], "value": f"Valeur {i}",
                                      "doc_token": token})
            token = overlay_routes.fields()["doc_token"]
            document_routes.page_png(0, 1.5)
            spent.append((time.perf_counter() - t) * 1000)
        e43_pdfs.check_world()
    document.close()
    return flag, statistics.median(spent)


# Point 10 amended on 2026-11-27 at 14:45 by the human (« Accepter le gain »): the step keeps the gain
# measured, about 18 % less on a filling, instead of a quarter; the lighter undo snapshot goes to step 40.
# The bound asks for 5 % less: on the shared PC the ratio ran from 0.72 to 0.91 over eleven runs of
# 2026-11-27 (tmp/boucle/editeur-pdf-43/ratio_b17.txt), so 0.95 does not fail on that noise, and a
# loss of the gain (the redraw back at each load, a refreeze at each operation) still fails it.
ACCEPTED = 0.95


def test_after_an_operation_the_engine_keeps_the_gain_accepted():
    path = e43_pdfs.human_form()
    if path is None:
        pytest.skip("the form of the human is absent (ignored by git)")
    data = path.read_bytes()

    def measure():
        flags, as_it_is, settled = _alternated(data)
        # preconditions, read apart: the file as it is carries the flag, the settled one not
        assert all(f is True for f in flags[False]) and all(f is not True for f in flags[True])
        return settled <= ACCEPTED * as_it_is, (
            f"one operation {settled:.0f} ms settled against {as_it_is:.0f} ms on the file as it is")

    e43_pdfs.holds_once_in_three(measure)


def _alternated(data: bytes):
    """(flags of each world, median as it is, median settled) over ``ROUNDS`` alternated rounds."""
    # Three rounds, the two worlds alternated, the median of each world kept: a load that grows or
    # falls along the test (another suite on the shared PC) weighs on both alike. One round after
    # the other failed once at 0.97 while a full suite ran in a real window (2026-11-28, 00:10).
    flags, times = {False: [], True: []}, {False: [], True: []}
    for _ in range(ROUNDS):
        for world in (False, True):
            flag, median = _session(world, data)
            flags[world].append(flag)
            times[world].append(median)
    return flags, statistics.median(times[False]), statistics.median(times[True])
